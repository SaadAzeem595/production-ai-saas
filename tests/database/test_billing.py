import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from credits_manager import Credits
from database.billing_ops import adjust, migrate, recover, reconcile, snapshot
from database.session import DatabaseUnavailable, pool
from server_auth import Principal

ISSUER = "https://clerk.example.test"


@pytest.fixture
def stores(billing_target, monkeypatch):
    monkeypatch.setenv("CREDIT_DIGEST_SECRET", "x" * 32)
    user = pool(billing_target.runtime)
    ops = pool(billing_target.role("nutrition_operator"))
    hook = pool(billing_target.role("nutrition_fulfillment"))
    app = SimpleNamespace(state=SimpleNamespace(database=user))

    def account(subject):
        return Credits(app, Principal(ISSUER, subject, "synthetic", 9999999999))

    try:
        yield account("user_a"), account("user_b"), ops, hook
    finally:
        for store in (user, ops, hook):
            store.close()


def parallel(fn, count=8):
    with ThreadPoolExecutor(count) as executor:
        return list(executor.map(fn, range(count)))


def test_parallel_final_credit_and_duplicate_capture(stores):
    a, b, ops, _ = stores
    assert parallel(lambda _: a.initialize()) == [1] * 8

    def reserve(_):
        key = uuid4()
        try:
            return key, a.reserve(key, "analysis", b"fixture", "")
        except HTTPException as exc:
            assert exc.status_code == 409

    wins = [r for r in parallel(reserve) if r]
    assert len(wins) == 1 and a.balance() == 0
    key, fence = wins[0]
    assert sum(parallel(lambda _: a.capture(key, fence))) == 1
    assert a.release(key, fence) == "captured"
    assert [r["delta"] for r in a.history()] == [-1, 1]
    assert b.history() == [] and reconcile(ops)["drift"] == 0


def test_duplicate_intent_release_and_recovery(
    stores, postgres_cluster, billing_target
):
    a, _, ops, _ = stores
    ref = uuid4()

    def submit(_):
        try:
            return a.reserve(ref, "recipe", b"fixture", "")
        except HTTPException as exc:
            assert exc.status_code == 409

    wins = [r for r in parallel(submit) if r]
    assert len(wins) == 1
    assert a.release(ref, wins[0]) == a.release(ref, wins[0]) == "released"
    assert a.balance() == 1
    ref = uuid4()
    fence = a.reserve(ref, "analysis", b"fixture", "")
    with postgres_cluster.admin(billing_target.name) as admin:
        admin.execute(
            "UPDATE nutrition_billing.reservations SET expires=now()-interval '1 second'"
        )
    assert recover(ops) == {"released": 1}
    assert not a.capture(ref, fence) and recover(ops) == {"released": 0}
    assert a.balance() == 1 and reconcile(ops)["drift"] == 0


def test_operator_roles_replay_and_rollback(stores):
    a, _, ops, _ = stores
    a.initialize()
    owner = a.identity.lookup()
    ref = uuid4()
    for bad in (0, True, 1.5, 2**63):
        with pytest.raises(ValueError):
            adjust(ops, owner, ref, bad, "ticket")
    with pytest.raises(DatabaseUnavailable):
        adjust(a.identity.database, owner, ref, 3, "ticket")
    for sql in (
        "DELETE FROM nutrition_billing.ledger",
        "TRUNCATE nutrition_billing.ledger",
        "UPDATE nutrition_billing.credit_accounts SET posted=100",
    ):
        with pytest.raises(DatabaseUnavailable), a.transaction() as s:
            s.execute(text(sql))
    assert adjust(ops, owner, ref, 3, "ticket") == adjust(ops, owner, ref, 3, "ticket")
    with pytest.raises(DatabaseUnavailable):
        adjust(ops, owner, uuid4(), -5, "ticket")
    assert a.balance() == 4 and len(a.history()) == 2 and reconcile(ops)["drift"] == 0


@pytest.mark.parametrize(
    "bad", [b"{", b"{}", b'{"users":[]}', b'{"users":{},"users":{}}']
)
def test_invalid_source(bad):
    with pytest.raises(ValueError):
        snapshot(bad)


def test_opening_restart_and_reconciliation(stores, monkeypatch):
    a, b, ops, _ = stores
    raw = json.dumps(
        {
            "users": {"user_a": {"credits": 0}, "user_b": {"credits": 7}},
            "processed_sessions": ["cs_test_Synthetic"],
        }
    ).encode()
    assert migrate(ops, raw, ISSUER)["unmatched"] == [1, 2]
    a.identity.provision()
    b.identity.provision()
    assert migrate(ops, b'{"user_a":{"credits":true}}', ISSUER)["invalid"] == [1]
    report = migrate(ops, raw, ISSUER)
    assert report["total"] == 7 and report["status"] == "dry-run"
    assert not a.history() and not b.history()
    digest = report["digest"]
    with monkeypatch.context() as m:
        original = ops.transaction
        calls = iter([original] * 4)
        m.setattr(ops, "transaction", lambda: next(calls)())
        with pytest.raises(StopIteration):
            migrate(ops, raw, ISSUER, digest)
    assert len(a.history()) == 1 and not b.history()
    result = migrate(ops, raw, ISSUER, digest)
    assert result["applied"] == result["replay"] == 1 and result["drift"] == 0
    assert migrate(ops, raw, ISSUER, digest)["replay"] == 2
    assert a.initialize() == 0 and b.initialize() == 7
    changed = b'{"user_b":{"credits":8}}'
    assert migrate(ops, changed, ISSUER)["conflicts"] == [1]
    assert b.balance() == 7


def test_payment_race_rollback_and_event_replay(stores):
    a, _, ops, hook = stores
    a.identity.provision()
    with a.transaction() as s:
        order = s.scalar(
            text("""SELECT id FROM nutrition_billing.start_order(
            gen_random_uuid(),'pro','test','price','product',500,5,'origin')""")
        )
        assert s.scalar(
            text("SELECT nutrition_billing.bind_order(:i,'cs_test_Race')"),
            dict(i=order),
        )

    def settle(event, fail=False):
        with hook.transaction() as s:
            result = s.scalar(
                text("""SELECT nutrition_billing.settle(
                'test',:e,'cs_test_Race',:i,'pi_test','paid')"""),
                dict(i=order, e=event),
            )
            if fail:
                s.execute(text("SELECT 1/0"))
            return result

    with pytest.raises(DatabaseUnavailable):
        settle("e0", True)
    assert a.balance() == 0
    outcomes = parallel(lambda n: settle(f"e{n % 2}"))
    assert outcomes.count("fulfilled") == 1 and outcomes.count("duplicate_event") == 6
    assert outcomes.count("duplicate_purchase") == 1 and a.balance() == 6
    assert reconcile(ops)["inconsistent"] == reconcile(ops)["drift"] == 0


def test_legacy_suppression_blocks_webhook(stores):
    a, _, ops, hook = stores
    a.identity.provision()
    raw = b'{"users":{"user_a":{"credits":5}},"processed_sessions":["cs_test_Prior"]}'
    report = migrate(ops, raw, ISSUER)
    assert migrate(ops, raw, ISSUER, report["digest"])["suppressed"] == 1
    with a.transaction() as s:
        order = s.scalar(
            text(
                "SELECT id FROM nutrition_billing.start_order(gen_random_uuid(),'pro','test','price','product',500,5,'origin')"
            )
        )
        assert s.scalar(
            text("SELECT nutrition_billing.bind_order(:i,'cs_test_Prior')"),
            dict(i=order),
        )
    with hook.transaction() as s:
        assert (
            s.scalar(
                text(
                    "SELECT nutrition_billing.settle('test','evt_prior','cs_test_Prior',:i,'pi_prior','paid')"
                ),
                dict(i=order),
            )
            == "suppressed"
        )
    assert a.balance() == 5 and reconcile(ops)["review"] == 1


def worker_spend(url, ready, start):
    import os

    os.environ["CREDIT_DIGEST_SECRET"] = "z" * 32
    db = pool(url)
    try:
        account = Credits(
            SimpleNamespace(state=SimpleNamespace(database=db)),
            Principal(ISSUER, "user_a", "synthetic", 9999999999),
        )
        assert account.balance() == 1
        ready.put(1)
        assert start.wait(30)
        ref = uuid4()
        try:
            fence = account.reserve(ref, "analysis", b"fixture", "")
        except HTTPException as error:
            assert error.status_code == 409
            return False
        return account.capture(ref, fence)
    finally:
        db.close()


def test_independent_processes_last_credit(stores, billing_target):
    from multiprocessing import get_context
    from concurrent.futures import ProcessPoolExecutor

    a, _, ops, _ = stores
    a.initialize()
    ctx = get_context("spawn")
    with ctx.Manager() as manager, ProcessPoolExecutor(2, mp_context=ctx) as workers:
        ready, start = manager.Queue(), manager.Event()
        jobs = [
            workers.submit(worker_spend, billing_target.runtime, ready, start)
            for _ in range(2)
        ]
        for _ in jobs:
            ready.get(timeout=45)
        start.set()
        assert sum(job.result(timeout=30) for job in jobs) == 1
    assert a.balance() == 0 and reconcile(ops)["drift"] == 0


def test_supervised_sweep(stores, monkeypatch, billing_target):
    from database import billing_ops
    import sys

    delays = []

    def stop(seconds):
        delays.append(seconds)
        raise KeyboardInterrupt()

    monkeypatch.setattr(sys, "argv", ["billing_ops", "recover", "--watch"])
    monkeypatch.setenv(
        "BILLING_OPERATOR_URL",
        billing_target.role("nutrition_operator").render_as_string(hide_password=False),
    )
    monkeypatch.setattr(billing_ops.time, "sleep", stop)
    with pytest.raises(KeyboardInterrupt):
        billing_ops.main()
    assert delays == [60]

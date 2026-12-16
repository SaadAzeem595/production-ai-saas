"""Single-process JSON credit store for the legacy bridge."""

import json
import os
import tempfile
from pathlib import Path
from threading import Lock

DB_FILE = os.getenv("CREDIT_STATE_FILE") or "user_credits.json"
db_lock = Lock()


def _load_db():
    try:
        with open(DB_FILE, encoding="utf-8") as stream:
            data = json.load(stream)
    except FileNotFoundError:
        return {"users": {}, "processed_sessions": []}
    if not isinstance(data, dict):
        raise ValueError("Invalid credit state")
    if "users" not in data:
        data = {"users": data, "processed_sessions": []}
    if not isinstance(data["users"], dict) or not isinstance(data.get("processed_sessions", []), list):
        raise ValueError("Invalid credit state")
    return data


def _save_db(data):
    target = Path(DB_FILE).absolute()
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent, prefix=".credits-", delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, indent=4)
            stream.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def _balance(users, user_id):
    record = users.get(user_id)
    if record is None:
        return 0
    amount = record["credits"]
    if type(amount) is not int or amount < 0:
        raise ValueError("Invalid credit balance")
    return amount


def get_user_credits(user_id):
    with db_lock:
        return _balance(_load_db()["users"], user_id)


def initialize_credits(user_id):
    with db_lock:
        data = _load_db()
        users = data["users"]
        if user_id not in users:
            users[user_id] = {"credits": 1, "email": ""}
            _save_db(data)
        return _balance(users, user_id)


def deduct_credit(user_id):
    with db_lock:
        data = _load_db()
        users = data["users"]
        if user_id not in users:
            users[user_id] = {"credits": 1, "email": ""}
        amount = _balance(users, user_id)
        if amount == 0:
            return False
        users[user_id]["credits"] = amount - 1
        _save_db(data)
        return True


def add_credits_for_session(user_id, session_id, count):
    with db_lock:
        data = _load_db()
        processed = data.setdefault("processed_sessions", [])
        if session_id in processed:
            return False
        users = data["users"]
        if user_id not in users:
            users[user_id] = {"credits": 1, "email": ""}
        users[user_id]["credits"] = _balance(users, user_id) + count
        processed.append(session_id)
        _save_db(data)
        return True

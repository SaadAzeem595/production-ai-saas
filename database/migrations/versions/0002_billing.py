"""Private transactional credit store. Roles are provisioned outside Alembic."""
from alembic import op

revision = "0002_billing"
down_revision = "0001_identity"


def upgrade():
    op.execute("""
    DO $$
    BEGIN
        IF (SELECT count(*) FROM pg_catalog.pg_roles r
            WHERE rolname IN ('nutrition_fulfillment','nutrition_operator')
              AND rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb)
              AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members WHERE member=r.oid)
              AND NOT has_database_privilege(r.oid,current_database(),'CREATE')
              AND NOT has_schema_privilege(r.oid,'public','CREATE')) <> 2
        THEN RAISE EXCEPTION 'restricted billing roles required'; END IF;
    END $$;
    """)
    op.execute("CREATE SCHEMA nutrition_billing")
    op.execute("SET LOCAL search_path = nutrition_billing, pg_catalog")
    op.execute("""
    REVOKE ALL ON SCHEMA nutrition_billing FROM PUBLIC;
    CREATE TABLE credit_accounts (
        owner uuid PRIMARY KEY REFERENCES nutrition_identity.users,
        posted bigint NOT NULL DEFAULT 0,
        held bigint NOT NULL DEFAULT 0 CHECK (held BETWEEN 0 AND posted)
    );
    CREATE TABLE ledger (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        owner uuid NOT NULL REFERENCES credit_accounts,
        kind text NOT NULL,
        ref uuid NOT NULL,
        delta bigint NOT NULL,
        reason text NOT NULL CHECK (length(reason) BETWEEN 1 AND 200),
        actor text NOT NULL DEFAULT session_user,
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(owner,kind,ref),
        UNIQUE(owner,id,ref),
        CHECK ((kind='starter' AND delta=1) OR (kind='opening' AND delta>=0)
            OR (kind='purchase' AND delta IN (5,25)) OR (kind='use' AND delta=-1)
            OR (kind='adjustment' AND delta<>0))
    );
    CREATE UNIQUE INDEX initialized_once ON ledger(owner) WHERE kind IN ('starter','opening');
    CREATE INDEX ledger_history ON ledger(owner,created DESC,id DESC);
    CREATE TABLE reservations (
        owner uuid REFERENCES credit_accounts, ref uuid,
        workflow text NOT NULL CHECK(workflow IN ('recipe','analysis')),
        digest text NOT NULL CHECK(length(digest)=64),
        state text NOT NULL CHECK(state IN ('reserved','declined','captured','released')),
        fence uuid NOT NULL DEFAULT gen_random_uuid(),
        expires timestamptz NOT NULL DEFAULT clock_timestamp()+interval '60 seconds',
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        resolved timestamptz,
        outcome text CHECK(outcome IN ('success','timeout','invalid','failed','cancelled','unknown')),
        entry uuid UNIQUE,
        PRIMARY KEY(owner,ref),
        CHECK ((state='captured')=(entry IS NOT NULL)),
        FOREIGN KEY(owner,entry,ref) REFERENCES ledger(owner,id,ref)
    );
    CREATE INDEX expired_holds ON reservations(expires) WHERE state='reserved';
    CREATE TABLE orders (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        owner uuid NOT NULL REFERENCES nutrition_identity.users,
        intent uuid NOT NULL, plan text NOT NULL, account text NOT NULL,
        price text NOT NULL, product text NOT NULL, cents int NOT NULL, credits int NOT NULL,
        currency text NOT NULL DEFAULT 'usd' CHECK(currency='usd'),
        quantity int NOT NULL DEFAULT 1 CHECK(quantity=1),
        live boolean NOT NULL DEFAULT false CHECK(NOT live),
        origin text NOT NULL, sid text UNIQUE,
        created timestamptz NOT NULL DEFAULT clock_timestamp(),
        state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','fulfilled','review','failed')),
        UNIQUE(owner,intent), UNIQUE(owner,id,sid),
        CHECK ((plan='pro' AND cents=500 AND credits=5) OR
               (plan='team' AND cents=2000 AND credits=25))
    );
    CREATE INDEX pending_orders ON orders(created) WHERE state='pending';
    CREATE TABLE payment_events (
        account text, event text, sid text NOT NULL, outcome text NOT NULL,
        created timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(account,event)
    );
    CREATE TABLE import_runs (
        digest text PRIMARY KEY, issuer text NOT NULL, actor text NOT NULL DEFAULT session_user,
        created timestamptz NOT NULL DEFAULT clock_timestamp()
    );
    CREATE TABLE openings (
        owner uuid PRIMARY KEY REFERENCES credit_accounts, digest text NOT NULL REFERENCES import_runs,
        entry uuid NOT NULL UNIQUE REFERENCES ledger
    );
    CREATE TABLE session_claims (
        sid text PRIMARY KEY, legacy_digest text REFERENCES import_runs, purchase uuid UNIQUE REFERENCES orders,
        CHECK(num_nonnulls(legacy_digest,purchase)=1)
    );
    CREATE TABLE fulfillments (
        purchase uuid PRIMARY KEY, owner uuid NOT NULL, sid text NOT NULL UNIQUE REFERENCES session_claims,
        payment_intent text NOT NULL UNIQUE, entry uuid NOT NULL UNIQUE,
        FOREIGN KEY(owner,purchase,sid) REFERENCES orders(owner,id,sid),
        FOREIGN KEY(owner,entry,purchase) REFERENCES ledger(owner,id,ref)
    );
    CREATE FUNCTION immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'immutable credit history'; END $$;
    CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE OR TRUNCATE ON ledger
        FOR EACH STATEMENT EXECUTE FUNCTION immutable();
    CREATE FUNCTION principal() RETURNS uuid LANGUAGE sql STABLE AS $$
        SELECT id FROM nutrition_identity.users WHERE
          clerk_issuer=current_setting('nutrition.clerk_issuer',true)
          AND clerk_subject=current_setting('nutrition.clerk_subject',true)
    $$;
    CREATE FUNCTION post(u uuid,k text,r uuid,d bigint,why text) RETURNS uuid LANGUAGE plpgsql AS $$
    DECLARE result uuid;
    BEGIN
        INSERT INTO ledger(owner,kind,ref,delta,reason) VALUES(u,k,r,d,why) RETURNING id INTO result;
        UPDATE credit_accounts SET posted=posted+d WHERE owner=u;
        RETURN result;
    END $$;
    CREATE FUNCTION initialize(u uuid) RETURNS void LANGUAGE plpgsql AS $$
    BEGIN
        INSERT INTO credit_accounts(owner) VALUES(u) ON CONFLICT DO NOTHING;
        IF FOUND THEN PERFORM post(u,'starter',u,1,'first use'); END IF;
        PERFORM 1 FROM credit_accounts WHERE owner=u FOR UPDATE;
    END $$;
    """)
    op.execute("""
    CREATE FUNCTION operate(action text,r uuid,w text,h text,f uuid) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    DECLARE u uuid:=principal(); a credit_accounts; b reservations; e uuid;
    BEGIN
        IF u IS NULL THEN RAISE EXCEPTION 'identity required'; END IF;
        IF action IN ('init','reserve') THEN PERFORM initialize(u); END IF;
        SELECT * INTO STRICT a FROM credit_accounts WHERE owner=u FOR UPDATE;
        IF action='init' THEN RETURN (a.posted-a.held)::text; END IF;
        SELECT * INTO b FROM reservations WHERE owner=u AND ref=r FOR UPDATE;
        IF action='reserve' THEN
            IF FOUND THEN
                IF b.workflow<>w OR b.digest<>h THEN RETURN 'conflict'; END IF;
                RETURN coalesce(b.outcome,b.state);
            END IF;
            INSERT INTO reservations(owner,ref,workflow,digest,state)
            VALUES(u,r,w,h,CASE WHEN a.held=a.posted THEN 'declined' ELSE 'reserved' END)
            RETURNING * INTO b;
            IF b.state='declined' THEN RETURN 'declined'; END IF;
            UPDATE credit_accounts SET held=held+1 WHERE owner=u;
            RETURN b.fence::text;
        END IF;
        IF NOT FOUND OR b.fence IS DISTINCT FROM f THEN RETURN 'conflict'; END IF;
        IF b.state='captured' AND action IN ('success','invalid','failed','cancelled','timeout') THEN
            UPDATE reservations SET outcome=coalesce(outcome,action),resolved=coalesce(resolved,clock_timestamp()) WHERE owner=u AND ref=r;
            RETURN coalesce(b.outcome,action);
        END IF;
        IF b.state<>'reserved' THEN RETURN b.state; END IF;
        IF action NOT IN ('capture','release') THEN RETURN 'conflict'; END IF;
        UPDATE credit_accounts SET held=held-1 WHERE owner=u;
        IF action='capture' AND b.expires>clock_timestamp() THEN
            e:=post(u,'use',r,-1,b.workflow);
            UPDATE reservations SET state='captured',entry=e WHERE owner=u AND ref=r;
            RETURN 'execute';
        END IF;
        UPDATE reservations SET state='released',resolved=clock_timestamp() WHERE owner=u AND ref=r;
        RETURN 'released';
    END $$;
    CREATE FUNCTION start_order(i uuid,p text,a text,x text,y text,c int,n int,o text)
    RETURNS orders LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    DECLARE result orders; u uuid:=principal();
    BEGIN
        INSERT INTO orders(owner,intent,plan,account,price,product,cents,credits,origin)
        VALUES(u,i,p,a,x,y,c,n,o) ON CONFLICT(owner,intent) DO NOTHING;
        SELECT * INTO STRICT result FROM orders WHERE owner=u AND intent=i;
        RETURN result;
    END $$;
    CREATE FUNCTION bind_order(i uuid,s text) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    BEGIN
        UPDATE orders SET sid=s WHERE id=i AND owner=principal() AND (sid IS NULL OR sid=s);
        RETURN FOUND;
    END $$;
    CREATE FUNCTION settle(a text,event_id text,s text,i uuid,pi text,result text) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    DECLARE o orders; e uuid;
    BEGIN
        INSERT INTO payment_events VALUES(a,event_id,s,result) ON CONFLICT DO NOTHING;
        IF NOT FOUND THEN RETURN 'duplicate_event'; END IF;
        SELECT * INTO o FROM orders WHERE id=i AND account=a AND sid=s FOR UPDATE;
        IF NOT FOUND THEN result:='unmatched';
        ELSIF o.state='fulfilled' THEN result:='duplicate_purchase';
        ELSIF result='paid' THEN
            INSERT INTO session_claims(sid,purchase) VALUES(s,i) ON CONFLICT DO NOTHING;
            IF FOUND THEN
                PERFORM initialize(o.owner);
                e:=post(o.owner,'purchase',i,o.credits,o.plan);
                INSERT INTO fulfillments VALUES(i,o.owner,s,pi,e);
                result:='fulfilled';
            ELSE result:='suppressed'; END IF;
        END IF;
        IF o.id IS NOT NULL AND o.state<>'fulfilled' THEN
            UPDATE orders SET state=CASE WHEN result='fulfilled' THEN 'fulfilled'
                WHEN result='unpaid' THEN o.state WHEN result='expired' THEN 'failed' ELSE 'review' END WHERE id=i;
        END IF;
        UPDATE payment_events SET outcome=result WHERE account=a AND event=event_id;
        RETURN result;
    END $$;
    """)
    for table in ("credit_accounts", "ledger", "orders", "reservations"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY own ON {table} FOR SELECT TO nutrition_identity USING(owner=principal())")
    op.execute("""
    REVOKE ALL ON ALL FUNCTIONS IN SCHEMA nutrition_billing FROM PUBLIC;
    REVOKE ALL ON ALL TABLES IN SCHEMA nutrition_billing FROM PUBLIC;
    DO $$
    DECLARE exposed text;
    BEGIN
      FOR exposed IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role') LOOP
        EXECUTE format('REVOKE ALL ON SCHEMA nutrition_billing FROM %I',exposed);
        EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA nutrition_billing FROM %I',exposed);
        EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA nutrition_billing FROM %I',exposed);
      END LOOP;
    END $$;
    GRANT USAGE ON SCHEMA nutrition_billing TO nutrition_identity,nutrition_fulfillment,nutrition_operator;
    GRANT SELECT ON credit_accounts,ledger,orders TO nutrition_identity;
    GRANT EXECUTE ON FUNCTION principal,operate,start_order,bind_order TO nutrition_identity;
    CREATE POLICY verify_order ON orders FOR SELECT TO nutrition_fulfillment USING(true);
    GRANT SELECT ON orders TO nutrition_fulfillment;
    CREATE FUNCTION processed(a text,e text) RETURNS boolean LANGUAGE sql SECURITY DEFINER
    SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
      SELECT EXISTS(SELECT 1 FROM payment_events WHERE account=a AND event=e)
    $$;
    GRANT EXECUTE ON FUNCTION settle,processed TO nutrition_fulfillment;
    """)
    from pathlib import Path
    op.execute(Path(__file__).with_name("billing_ops.sql").read_text(encoding="utf-8"))
    op.execute("SET LOCAL search_path = pg_catalog")


def downgrade():
    raise RuntimeError("Financial history requires forward recovery.")

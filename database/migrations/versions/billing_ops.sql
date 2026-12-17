CREATE FUNCTION recover() RETURNS int LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
DECLARE b reservations; n int:=0;
BEGIN
    FOR b IN SELECT * FROM reservations WHERE state='reserved' AND expires<=clock_timestamp()
             ORDER BY owner,ref LIMIT 100 LOOP
        PERFORM 1 FROM credit_accounts WHERE owner=b.owner FOR UPDATE;
        UPDATE reservations SET state='released',resolved=clock_timestamp() WHERE owner=b.owner AND ref=b.ref
            AND fence=b.fence AND state='reserved' AND expires<=clock_timestamp();
        IF FOUND THEN
            UPDATE credit_accounts SET held=held-1 WHERE owner=b.owner;
            n:=n+1;
        END IF;
    END LOOP;
    RETURN n;
END $$;

CREATE FUNCTION adjust(u uuid,r uuid,d bigint,why text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
DECLARE prior ledger;
BEGIN
    PERFORM 1 FROM credit_accounts WHERE owner=u FOR UPDATE;
    IF NOT FOUND OR d=0 OR length(trim(why))=0 THEN RAISE EXCEPTION 'invalid adjustment'; END IF;
    SELECT * INTO prior FROM ledger WHERE owner=u AND kind='adjustment' AND ref=r;
    IF FOUND THEN
        IF prior.delta<>d OR prior.reason<>why THEN RAISE EXCEPTION 'conflicting adjustment'; END IF;
        RETURN prior.id;
    END IF;
    RETURN post(u,'adjustment',r,d,why);
END $$;

CREATE FUNCTION mapped(issuer text,subject text) RETURNS uuid LANGUAGE sql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    SELECT id FROM nutrition_identity.users WHERE clerk_issuer=issuer AND clerk_subject=subject
$$;
CREATE FUNCTION import_opening(u uuid,d bigint,h text,iss text) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
DECLARE e uuid;
BEGIN
    IF NOT EXISTS(SELECT 1 FROM nutrition_identity.users WHERE id=u AND clerk_issuer=iss)
        THEN RAISE EXCEPTION 'unknown owner'; END IF;
    INSERT INTO import_runs(digest,issuer) VALUES(h,iss) ON CONFLICT DO NOTHING;
    INSERT INTO credit_accounts(owner) VALUES(u) ON CONFLICT DO NOTHING;
    IF NOT FOUND THEN
        IF EXISTS(SELECT 1 FROM openings o JOIN ledger l ON l.id=o.entry
                  WHERE o.owner=u AND o.digest=h AND l.delta=d) THEN RETURN false; END IF;
        RAISE EXCEPTION 'existing account';
    END IF;
    e:=post(u,'opening',u,d,'legacy opening');
    INSERT INTO openings VALUES(u,h,e);
    RETURN true;
END $$;
CREATE FUNCTION suppress(s text,h text,iss text) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
BEGIN
    INSERT INTO import_runs(digest,issuer) VALUES(h,iss) ON CONFLICT DO NOTHING;
    INSERT INTO session_claims(sid,legacy_digest) VALUES(s,h) ON CONFLICT DO NOTHING;
    IF FOUND THEN RETURN true; END IF;
    IF NOT EXISTS(SELECT 1 FROM session_claims WHERE sid=s AND legacy_digest=h)
        THEN RAISE EXCEPTION 'session overlap'; END IF;
    RETURN false;
END $$;
CREATE FUNCTION import_status(u uuid,d bigint,h text) RETURNS text LANGUAGE sql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    SELECT CASE WHEN NOT EXISTS(SELECT FROM credit_accounts WHERE owner=u) THEN 'new'
        WHEN EXISTS(SELECT FROM openings o JOIN ledger l ON l.id=o.entry
                    WHERE o.owner=u AND o.digest=h AND l.delta=d) THEN 'replay' ELSE 'conflict' END
$$;
CREATE FUNCTION session_status(s text,h text) RETURNS text LANGUAGE sql SECURITY DEFINER
SET search_path=pg_catalog,nutrition_billing,pg_temp AS $$
    SELECT coalesce((SELECT CASE WHEN legacy_digest=h THEN 'replay' ELSE 'conflict' END
                    FROM session_claims WHERE sid=s),'new')
$$;
CREATE VIEW reconciliation AS
 SELECT
 (SELECT count(*) FROM credit_accounts a
 WHERE posted<>(SELECT coalesce(sum(delta),0) FROM ledger WHERE owner=a.owner)
 OR held<>(SELECT count(*) FROM reservations WHERE owner=a.owner AND state='reserved')) AS drift,
 (SELECT count(*) FROM orders WHERE state='pending') AS pending,
 (SELECT count(*) FROM orders WHERE state='review') AS review,
 (SELECT count(*) FROM payment_events WHERE outcome IN ('unmatched','suppressed','invalid')) AS exceptions,
 (SELECT count(*) FROM orders o LEFT JOIN fulfillments f ON f.purchase=o.id
 WHERE (state='fulfilled')<>(f.entry IS NOT NULL)) AS inconsistent,
 (SELECT count(*) FROM reservations WHERE state='captured' AND outcome IS NULL) AS unfinished;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA nutrition_billing FROM PUBLIC;
GRANT EXECUTE ON FUNCTION import_status,session_status,adjust,mapped,import_opening,suppress,recover TO nutrition_operator;
GRANT SELECT ON reconciliation TO nutrition_operator;

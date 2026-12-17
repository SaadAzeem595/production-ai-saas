"""Private Clerk identity mapping."""

from alembic import op

revision = "0001_identity"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA nutrition_identity")
    op.execute("REVOKE ALL ON SCHEMA nutrition_identity FROM PUBLIC")
    op.execute("""
        CREATE TABLE nutrition_identity.users (
            id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
            clerk_issuer text NOT NULL CHECK (length(clerk_issuer) BETWEEN 1 AND 2048),
            clerk_subject text NOT NULL CHECK (clerk_subject ~ '^[A-Za-z0-9_-]{1,128}$'),
            created_at timestamptz NOT NULL DEFAULT pg_catalog.now(),
            CONSTRAINT users_clerk_identity_key UNIQUE (clerk_issuer, clerk_subject)
        )
    """)
    op.execute("REVOKE ALL ON nutrition_identity.users FROM PUBLIC")
    op.execute("""
        DO $$
        DECLARE exposed_role text;
        BEGIN
            FOR exposed_role IN
                SELECT rolname FROM pg_catalog.pg_roles
                WHERE rolname IN ('anon', 'authenticated', 'service_role')
            LOOP
                EXECUTE format('REVOKE ALL ON SCHEMA nutrition_identity FROM %I', exposed_role);
                EXECUTE format('REVOKE ALL ON SCHEMA nutrition_migrations FROM %I', exposed_role);
                EXECUTE format('REVOKE ALL ON nutrition_identity.users FROM %I', exposed_role);
                EXECUTE format('REVOKE ALL ON nutrition_migrations.alembic_version FROM %I', exposed_role);
            END LOOP;
        END $$;
    """)
    op.execute("REVOKE ALL ON nutrition_migrations.alembic_version FROM PUBLIC")
    op.execute("REVOKE ALL ON SCHEMA nutrition_migrations FROM nutrition_identity")
    op.execute("REVOKE ALL ON nutrition_migrations.alembic_version FROM nutrition_identity")
    op.execute("GRANT USAGE ON SCHEMA nutrition_identity TO nutrition_identity")
    op.execute("""
        GRANT SELECT (id, clerk_issuer, clerk_subject, created_at),
              INSERT (clerk_issuer, clerk_subject)
        ON nutrition_identity.users TO nutrition_identity
    """)
    op.execute("ALTER TABLE nutrition_identity.users ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY identity_select ON nutrition_identity.users
        FOR SELECT TO nutrition_identity
        USING (
            clerk_issuer = current_setting('nutrition.clerk_issuer', true)
            AND clerk_subject = current_setting('nutrition.clerk_subject', true)
        )
    """)
    op.execute("""
        CREATE POLICY identity_insert ON nutrition_identity.users
        FOR INSERT TO nutrition_identity
        WITH CHECK (
            clerk_issuer = current_setting('nutrition.clerk_issuer', true)
            AND clerk_subject = current_setting('nutrition.clerk_subject', true)
        )
    """)


def downgrade() -> None:
    raise RuntimeError("Use a compatible revision or a reviewed forward recovery.")

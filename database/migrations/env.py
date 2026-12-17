"""Run revision scripts only on the connection validated by the migration runner."""

from alembic import context

connection = context.config.attributes.get("connection")
if connection is None:
    raise RuntimeError("Use the approved database.migrate runner.")

context.configure(
    connection=connection,
    version_table_schema="nutrition_migrations",
    transactional_ddl=True,
)
with context.begin_transaction():
    context.run_migrations()

from alembic import context
from app.database import db, sql

with db.begin() as c:
    sql(c, "select pg_advisory_xact_lock(963100)")
    context.configure(connection=c)
    with context.begin_transaction():
        context.run_migrations()

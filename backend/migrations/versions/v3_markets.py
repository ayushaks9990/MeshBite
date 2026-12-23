"""Track sample expansions separately from user-managed zones."""

from alembic import op

revision = "v3_markets"
down_revision = "v2_featured"


def upgrade():
    op.execute("create table seed_sets(name text primary key, created timestamptz default now())")


def downgrade():
    op.execute("drop table seed_sets")

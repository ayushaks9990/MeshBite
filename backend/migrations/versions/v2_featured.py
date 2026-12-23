"""Stable editorial slots allow changing a dish without reseeding it."""

from alembic import op

revision = "v2_featured"
down_revision = "v1"


def upgrade():
    op.execute("alter table menu_items add column featured_rank integer unique")


def downgrade():
    op.execute("alter table menu_items drop column featured_rank")

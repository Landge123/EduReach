"""Freeze delivery audiences and opt new schedules into automatic dispatch."""
from alembic import op
import sqlalchemy as sa

revision = "e831f2aa301b"
down_revision = "d7f4a9c2b681"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("audience_frozen", "auto_dispatch"):
        op.add_column("campaigns", sa.Column(
            name, sa.Boolean(), nullable=False, server_default=sa.false()
        ))
    op.execute("""
        UPDATE campaigns SET audience_frozen = true
        WHERE EXISTS (SELECT 1 FROM deliveries WHERE campaign_id = campaigns.id)
    """)
    op.create_index("ix_campaigns_auto_due", "campaigns", ["scheduled_at"],
                    postgresql_where=sa.text("status = 'scheduled' AND auto_dispatch"))


def downgrade():
    op.drop_index("ix_campaigns_auto_due", table_name="campaigns")
    op.drop_column("campaigns", "auto_dispatch")
    op.drop_column("campaigns", "audience_frozen")

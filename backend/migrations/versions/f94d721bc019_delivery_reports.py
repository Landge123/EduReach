"""Keep provider receipts independent of dispatch outcomes."""
from alembic import op
import sqlalchemy as sa

revision = "f94d721bc019"
down_revision = "e831f2aa301b"
branch_labels = None
depends_on = None


def campaign_states(paused):
    states = "'draft', 'scheduled', 'running', 'completed', 'failed', 'cancelled'"
    if paused:
        states += ", 'paused'"
    op.drop_constraint("ck_campaigns_valid_status", "campaigns", type_="check")
    op.create_check_constraint("ck_campaigns_valid_status", "campaigns",
                               f"status IN ({states})")


def upgrade():
    campaign_states(True)
    op.add_column("deliveries", sa.Column("report_status", sa.String(40)))
    op.add_column("deliveries", sa.Column("report_reason", sa.String(300)))
    op.add_column("deliveries", sa.Column("report_due_at", sa.DateTime(timezone=True)))
    op.create_index("ix_delivery_report_due", "deliveries", ["report_due_at"],
                    postgresql_where=sa.text("report_due_at IS NOT NULL"))
    op.create_index("ix_delivery_request", "deliveries", ["provider_message_id"])
    op.execute("UPDATE deliveries SET report_due_at = now() WHERE status='sent' "
               "AND sent_at >= now() - interval '48 hours' AND provider_message_id IS NOT NULL")


def downgrade():
    # Refuse to silently resume or discard paused campaigns on downgrade.
    campaign_states(False)
    op.drop_index("ix_delivery_request", table_name="deliveries")
    op.drop_index("ix_delivery_report_due", table_name="deliveries")
    for name in ("report_due_at", "report_reason", "report_status"):
        op.drop_column("deliveries", name)

"""Campaign alert and ordered workspace lookups."""
import sqlalchemy as sa
from alembic import op

revision = "fa34190bce10"
down_revision = "f94d721bc019"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("campaigns", sa.Column("pause_reason", sa.String(255)))
    op.create_index("ix_contacts_owner_created", "contacts", ["user_id", "created_at"])
    op.create_index("ix_campaigns_owner_created", "campaigns", ["created_by", "created_at"])
    op.create_index("ix_deliveries_recent", "deliveries", ["campaign_id", "updated_at"],
                    postgresql_where=sa.text("status IN ('sent','failed','unknown')"))


def downgrade():
    op.drop_index("ix_deliveries_recent", table_name="deliveries")
    op.drop_index("ix_campaigns_owner_created", table_name="campaigns")
    op.drop_index("ix_contacts_owner_created", table_name="contacts")
    op.drop_column("campaigns", "pause_reason")

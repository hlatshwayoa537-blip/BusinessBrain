"""Add VEXION Network commission assessments and dispute handling."""

from alembic import op
import sqlalchemy as sa

revision = "0038_network_commercial_controls"
down_revision = "0037_network_transactions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_commission_rules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("listing_type", sa.String(16), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("rate_bps", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ZAR"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rate_bps >= 0 AND rate_bps <= 10000", name="ck_network_commission_rate_bps"),
    )
    op.create_index("ix_network_commission_rules_lookup", "network_commission_rules", ["listing_type", "category", "currency", "active"])

    op.create_table(
        "network_commission_assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("network_orders.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("booking_id", sa.String(36), sa.ForeignKey("network_bookings.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("commission_rule_id", sa.String(36), sa.ForeignKey("network_commission_rules.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("gross_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("commission_rate_bps", sa.Integer(), nullable=True),
        sa.Column("commission_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("supplier_net_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="awaiting_payment_integration"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("order_id", name="uq_network_commission_assessments_order"),
        sa.UniqueConstraint("booking_id", name="uq_network_commission_assessments_booking"),
        sa.CheckConstraint("(order_id IS NOT NULL AND booking_id IS NULL) OR (order_id IS NULL AND booking_id IS NOT NULL)", name="ck_network_commission_assessment_one_transaction"),
    )
    op.create_index("ix_network_commission_assessments_buyer_business_id", "network_commission_assessments", ["buyer_business_id"])
    op.create_index("ix_network_commission_assessments_supplier_business_id", "network_commission_assessments", ["supplier_business_id"])
    op.create_index("ix_network_commission_assessments_status", "network_commission_assessments", ["status"])

    op.create_table(
        "network_disputes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("network_orders.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("booking_id", sa.String(36), sa.ForeignKey("network_bookings.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("raised_by_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.String(40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("order_id", name="uq_network_disputes_order"),
        sa.UniqueConstraint("booking_id", name="uq_network_disputes_booking"),
        sa.CheckConstraint("(order_id IS NOT NULL AND booking_id IS NULL) OR (order_id IS NULL AND booking_id IS NOT NULL)", name="ck_network_dispute_one_transaction"),
    )
    for col in ("buyer_business_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_disputes_{col}", "network_disputes", [col])

    op.create_table(
        "network_dispute_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dispute_id", sa.String(36), sa.ForeignKey("network_disputes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_network_dispute_messages_dispute_id", "network_dispute_messages", ["dispute_id"])


def downgrade() -> None:
    op.drop_table("network_dispute_messages")
    op.drop_table("network_disputes")
    op.drop_table("network_commission_assessments")
    op.drop_table("network_commission_rules")

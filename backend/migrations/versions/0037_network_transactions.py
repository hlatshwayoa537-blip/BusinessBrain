"""Add marketplace RFQs, supplier quotations, product orders and service bookings."""
from alembic import op
import sqlalchemy as sa

revision = "0037_network_transactions"
down_revision = "0036_network_supplier_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("listing_id", sa.String(36), sa.ForeignKey("network_listings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("request_type", sa.String(16), nullable=False),
        sa.Column("reference", sa.String(32), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("required_by", sa.Date(), nullable=True),
        sa.Column("fulfilment_location", sa.String(500), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("reference", name="uq_network_requests_reference"),
    )
    for col in ("listing_id", "buyer_business_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_requests_{col}", "network_requests", [col])

    op.create_table(
        "network_quotes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("request_id", sa.String(36), sa.ForeignKey("network_requests.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reference", sa.String(32), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ZAR"),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("proposed_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="sent"),
        sa.Column("response_note", sa.Text(), nullable=True),
        sa.Column("responded_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("reference", name="uq_network_quotes_reference"),
    )
    for col in ("request_id", "buyer_business_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_quotes_{col}", "network_quotes", [col])

    op.create_table(
        "network_orders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("request_id", sa.String(36), sa.ForeignKey("network_requests.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quote_id", sa.String(36), sa.ForeignKey("network_quotes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reference", sa.String(32), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="placed"),
        sa.Column("dispatch_reference", sa.String(120), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("quote_id", name="uq_network_orders_quote"),
        sa.UniqueConstraint("reference", name="uq_network_orders_reference"),
    )
    for col in ("request_id", "buyer_business_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_orders_{col}", "network_orders", [col])

    op.create_table(
        "network_bookings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("request_id", sa.String(36), sa.ForeignKey("network_requests.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("quote_id", sa.String(36), sa.ForeignKey("network_quotes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reference", sa.String(32), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("scheduled_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending_confirmation"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_supplier_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("quote_id", name="uq_network_bookings_quote"),
        sa.UniqueConstraint("reference", name="uq_network_bookings_reference"),
    )
    for col in ("request_id", "buyer_business_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_bookings_{col}", "network_bookings", [col])


def downgrade() -> None:
    op.drop_table("network_bookings")
    op.drop_table("network_orders")
    op.drop_table("network_quotes")
    op.drop_table("network_requests")

"""Create VEXION Network supplier profiles and moderated listings."""
from alembic import op
import sqlalchemy as sa

revision = "0036_network_supplier_catalog"
down_revision = "0035_platform_eft_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_supplier_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supplier_type", sa.String(24), nullable=False, server_default="both"),
        sa.Column("legal_name", sa.String(200), nullable=False),
        sa.Column("registration_number", sa.String(100), nullable=True),
        sa.Column("tax_number", sa.String(100), nullable=True),
        sa.Column("contact_name", sa.String(160), nullable=False),
        sa.Column("contact_email", sa.String(320), nullable=False),
        sa.Column("contact_phone", sa.String(40), nullable=False),
        sa.Column("service_regions_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("verification_status", sa.String(24), nullable=False, server_default="not_submitted"),
        sa.Column("verification_note", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("business_id", name="uq_network_supplier_profiles_business"),
    )
    op.create_index("ix_network_supplier_profiles_business_id", "network_supplier_profiles", ["business_id"])
    op.create_index("ix_network_supplier_profiles_verification_status", "network_supplier_profiles", ["verification_status"])

    op.create_table(
        "network_listings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("listing_type", sa.String(16), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("industry_tags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ZAR"),
        sa.Column("pricing_model", sa.String(24), nullable=False),
        sa.Column("unit_label", sa.String(40), nullable=True),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("minimum_quantity", sa.Numeric(14, 3), nullable=True),
        sa.Column("availability_status", sa.String(24), nullable=False, server_default="available"),
        sa.Column("availability_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("service_area", sa.String(240), nullable=True),
        sa.Column("lead_time", sa.String(120), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("moderation_note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reviewed_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_network_listings_business_id", "network_listings", ["business_id"])
    op.create_index("ix_network_listings_category", "network_listings", ["category"])
    op.create_index("ix_network_listings_status", "network_listings", ["status"])
    op.create_index("ix_network_listings_public_search", "network_listings", ["listing_type", "status", "category"])


def downgrade() -> None:
    op.drop_index("ix_network_listings_public_search", table_name="network_listings")
    op.drop_table("network_listings")
    op.drop_table("network_supplier_profiles")

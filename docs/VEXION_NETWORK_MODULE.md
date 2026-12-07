# VEXION Network — Supplier and Listing Module

This module is the first marketplace release slice. It supports supplier onboarding, internal supplier review, product/service catalogue drafts, listing moderation and discovery.

## Supplier endpoints

All endpoints require a VEXION bearer token and use the user's selected business workspace.

- `GET /api/v1/network/supplier-profile` — current workspace supplier profile.
- `PUT /api/v1/network/supplier-profile` — create or update supplier details. Editing a previously reviewed profile invalidates the prior review and pauses published listings until the supplier is reviewed again.
- `POST /api/v1/network/supplier-profile/submit` — submit the profile for internal review.
- `GET /api/v1/network/admin/suppliers/pending` — reviewer queue.
- `POST /api/v1/network/admin/suppliers/{profile_id}/decision` — approve or reject a pending profile.

Reviewer endpoints require the private Render environment variable `NETWORK_REVIEWER_USER_IDS`, a comma-separated allowlist of VEXION user IDs. Do not put email addresses or secrets in this setting. Keep it empty until authorised reviewer IDs are selected and approved.

## Listing endpoints

- `POST /api/v1/network/listings` — create a draft product or service listing.
- `GET /api/v1/network/listings/mine` — list current workspace catalogue entries.
- `PATCH /api/v1/network/listings/{listing_id}` — update a draft, rejected or paused listing.
- `POST /api/v1/network/listings/{listing_id}/submit` — submit for moderation.
- `GET /api/v1/network/admin/listings/pending` — moderation queue.
- `POST /api/v1/network/admin/listings/{listing_id}/decision` — publish or reject a pending listing.
- `GET /api/v1/network/listings` — authenticated discovery of published listings from currently reviewed suppliers. Supports `q`, `listing_type`, `category`, `country` and `limit`.

## Product and service differences

Product listings support unit pricing, minimum quantity, unit label, declared availability and lead time. Service listings support fixed, hourly, daily, per-unit or quotation-required pricing, service area and lead time. Monetary amounts are stored as decimal values with currency codes.

Availability is supplier-declared and timestamped. This module does not claim live stock synchronisation. Creating a listing does not create an inventory item, purchase order, order, booking or payment.

## Review meaning and launch limits

Supplier approval is an internal VEXION review workflow. It does not mean CIPC, SARS, a regulator or government has certified the supplier. This first release does not yet collect verification documents or perform external registry checks. Reviewers must not grant a verified status unless they have independently completed the business's review process and recorded an appropriate note.

Listings are moderated separately from supplier profiles. Only published listings from currently reviewed suppliers appear in discovery. If a reviewed supplier edits their details, previously published listings are paused and must be resubmitted after the supplier review is renewed.

## Migration

Alembic migration `0036_network_supplier_catalog` creates `network_supplier_profiles` and `network_listings`. It follows `0035_platform_eft_ledger` on the EFT billing development branch.

## Not included yet

- RFQs and quotation negotiation for marketplace listings.
- Orders, service bookings, fulfilment evidence and buyer acceptance.
- Payment-provider checkout, split settlement, refunds or commission ledger.
- Supplier verification document uploads or automated CIPC/SARS checks.
- Live marketplace integration with inventory or procurement.
- Production deployment or production database migration.

These are later milestones and must be tested before commercial launch.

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


## RFQ, quotation and transaction lifecycle

All transaction routes require an authenticated business owner, admin or manager. Requests are addressed to a specific published listing and its currently verified supplier.

- `POST /api/v1/network/requests` — buyer creates a request for a product or service listing.
- `GET /api/v1/network/requests/mine` — buyer's requests.
- `GET /api/v1/network/requests/inbox` — supplier's incoming requests.
- `POST /api/v1/network/requests/{request_id}/cancel` — buyer cancels an open request.
- `POST /api/v1/network/requests/{request_id}/quotes` — supplier sends a quotation.
- `GET /api/v1/network/requests/{request_id}/quotes` — either party views quotations for that request.
- `POST /api/v1/network/quotes/{quote_id}/decision` — buyer accepts or declines a quotation.
- `GET /api/v1/network/orders/mine` — product orders for either party.
- `POST /api/v1/network/orders/{order_id}/dispatch` — supplier records dispatch and tracking reference.
- `POST /api/v1/network/orders/{order_id}/confirm-delivery` — buyer records delivery.
- `POST /api/v1/network/orders/{order_id}/accept` — buyer accepts the delivered goods and completes the order.
- `GET /api/v1/network/bookings/mine` — service bookings for either party.
- `POST /api/v1/network/bookings/{booking_id}/confirm` — supplier confirms the appointment.
- `POST /api/v1/network/bookings/{booking_id}/complete` — supplier records service completion.
- `POST /api/v1/network/bookings/{booking_id}/accept` — buyer accepts the completed service.

Product request lifecycle: open request → supplier quotation → buyer accepts → order placed → supplier dispatches → buyer confirms delivery → buyer accepts → completed.

Service request lifecycle: open request → supplier quotation with a proposed appointment → buyer accepts → booking awaits supplier confirmation → appointment confirmed → supplier marks work complete → buyer accepts → completed.

The accepted quote is locked to the request, and accepting one quote closes the request and declines its other outstanding quotes. The requested quantity must match the supplier quote quantity. Product orders and service bookings are separate transaction records with unique quote references.

## Commercial and operational limits of this milestone

This is a transaction workflow and fulfilment record, not yet a payment marketplace. No buyer funds are collected or held, no supplier payout is initiated, and no commission is invoiced or settled by these routes. A completed order or booking is based on the parties' recorded confirmations; VEXION does not independently verify physical delivery or service quality.

The next commercial milestone must add a payment-provider-approved checkout/settlement design, a commission ledger with auditable rates and refunds, dispute handling, supplier payout reconciliation, and transaction terms. Do not represent the current status workflow as proof that money has changed hands.

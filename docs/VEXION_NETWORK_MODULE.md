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


## Commission and dispute controls (development milestone)

Commission rules are configured by an authorised finance administrator. A rule applies to product or service transactions, an optional exact listing category, and a currency. Rates are stored as basis points (100 bps = 1%). A category-specific rule takes precedence over the category-wide rule. Rates are snapshotted onto a commission assessment when the buyer accepts fulfilment.

- `POST /api/v1/network/admin/commission-rules` — create an effective-dated commission rule.
- `GET /api/v1/network/admin/commission-rules` — list rules.
- `POST /api/v1/network/admin/commission-rules/{rule_id}/deactivate` — deactivate a rule without deleting its history.
- `GET /api/v1/network/finance/assessments/mine` — buyer/supplier assessment visibility.
- `GET /api/v1/network/admin/finance/assessments` — finance administrator assessment queue.

Configure `NETWORK_FINANCE_ADMIN_USER_IDS` in the API environment with a comma-separated allowlist of immutable user IDs. Do not use email addresses as admin identity. No default rate is assumed: if a matching rate is absent, the assessment is marked `rate_not_configured` and no commission or supplier-net amount is fabricated.

An assessment is a calculation record only. It is not a captured payment, payable supplier balance, commission receivable, settlement, tax invoice or proof that money changed hands. Its state remains `awaiting_payment_integration` until a future payment and ledger milestone is implemented.

## Dispute workflow

- `POST /api/v1/network/disputes` — either party opens one dispute per product order or service booking.
- `GET /api/v1/network/disputes/mine` — view disputes involving the authenticated business.
- `POST /api/v1/network/disputes/{dispute_id}/messages` — buyer and supplier exchange case messages.
- `GET /api/v1/network/admin/disputes` — finance-admin case queue.
- `POST /api/v1/network/admin/disputes/{dispute_id}/resolve` — record an administrator's written resolution.

An open dispute flags any existing commission assessment as `disputed`. Resolving a dispute restores its assessment to the appropriate pre-payment state. Resolution is a case-management record only: no refund, chargeback, payout, payment reversal or supplier deduction is executed. Evidence file upload and independent delivery verification are not included in this milestone.

## Payment and settlement gate (not enabled)

No payment provider has been selected or integrated for VEXION Network. The next implementation must be based on a provider that has explicitly approved the marketplace business model and supports the required merchant onboarding, buyer checkout, payment confirmation, refunds, supplier split/payout settlement, reconciliation and webhook security. Provider callbacks must be signature-verified and idempotent; payment state must not be set from a buyer-uploaded screenshot or a browser redirect.

Before live payment activation, obtain the provider's written approval for marketplace/split settlement, define who is merchant of record, document KYC/KYB and payout requirements, confirm refund/chargeback responsibilities, and complete legal/accounting review of commission invoicing and tax treatment. Keep checkout and payouts disabled until those conditions and end-to-end sandbox tests pass.


## Stitch marketplace payment preparation (disabled by default)

The payment architecture is prepared for Stitch, but no live payment flow is enabled and no provider credentials are present in this repository.

### Why Stitch is the preferred provider to evaluate

Stitch publicly documents marketplace collections, vendor/supplier payouts, Pay By Bank hosted checkout, refunds, disbursements, multi-merchant configuration and signed webhook notifications. Its Pay By Bank API supports an optional `externalMerchantId` for a supplier merchant that Stitch has already provisioned against the VEXION client. Stitch states that this merchant identifier is agreed during onboarding and that payment settlement is directed to the beneficiary configured for that merchant. It does not mean VEXION can create merchant IDs itself.

Official references:
- Marketplace collections and vendor payouts: https://stitch.money/e-hailing-and-marketplaces
- Pay By Bank integration and multi-merchant routing: https://docs.stitch.money/payment-products/payins/paybybank/integration-process
- OAuth client credentials and API scopes: https://docs.stitch.money/authentication/client-tokens
- Svix signed webhooks: https://docs.stitch.money/webhooks/using_webhooks
- Disbursements and float requirement: https://docs.stitch.money/payment-products/payouts/disbursements
- Refunds: https://docs.stitch.money/payment-products/payins/paybybank/refunds

### Implementation added in this branch

- Database models and migration `0039_network_stitch_payments` for supplier merchant mappings, payment intents, provider events, immutable double-entry ledger postings, supplier payout records and refund records.
- Supplier merchant mapping stores only Stitch-issued identifiers and onboarding state. VEXION does not store supplier bank account numbers or payout credentials.
- Stitch GraphQL helper uses OAuth 2.0 client credentials, the documented GraphQL endpoint, hosted payment request creation and optional pre-provisioned `externalMerchantId`.
- Svix webhook signature verification uses the raw request body, `svix-id`, `svix-timestamp`, `svix-signature`, HMAC-SHA256 and timestamp tolerance. Repeated event IDs are constrained by the payment-event table.
- Environment template includes disabled-by-default approval switches and private secret placeholders.
- Unit tests cover approval fail-closed behaviour and Svix signature verification.

### Mandatory provider decision before checkout/payout activation

Stitch's published documentation confirms that an `externalMerchantId` routes a payment to a pre-provisioned supplier merchant beneficiary. The documentation also describes disbursements as requiring a float account. It does not, by itself, establish that VEXION is approved to hold buyer funds, split every transaction between platform and supplier, or deduct VEXION's commission at checkout.

Before enabling any payment endpoint, obtain Stitch's written answer to these points:
1. Will Stitch onboard VEXION as a multi-supplier marketplace/aggregator and provision each supplier as a sub-merchant?
2. Can Stitch split one buyer payment automatically between the supplier and VEXION's commission, or must the supplier receive the gross payment and settle VEXION's commission separately?
3. If VEXION collects gross funds and pays suppliers net, is this flow approved for VEXION, what float/settlement account is required, and what merchant-of-record and regulatory responsibilities apply?
4. What supplier KYC/KYB evidence, onboarding steps, reserves, chargeback liability and payout restrictions apply?
5. Which payment methods are enabled for this client, what are the transaction/refund/payout fees, and what are the sandbox/live activation criteria?

The two configuration gates `STITCH_MARKETPLACE_ENABLED` and `STITCH_MARKETPLACE_APPROVED` must both remain `false` until this is confirmed. `STITCH_SETTLEMENT_MODEL` must not be selected by assumption. No API checkout, payment confirmation, commission collection or supplier payout may be activated while these conditions are unresolved.

### Payment state and accounting safety

- Browser redirect query parameters are never treated as proof of payment. A payment can be marked paid only after a valid signed Stitch webhook has been verified and matched to the persisted payment intent, reference, currency and exact amount.
- Webhook events are persisted with provider event ID and processing status; duplicate events must not create duplicate ledger postings.
- Ledger entries are append-only. Corrections/refunds/reversals create new compensating entries rather than editing posted history.
- Supplier payouts use stable idempotency keys/nonces. Stitch documents nonce-based payout deduplication; completed payouts can rarely be reversed, so payout state must include reversals.
- Refunds and chargebacks must be recorded separately from supplier payouts and dispute case outcomes.
- Commission assessment values remain provisional until the approved settlement model is confirmed. A percentage calculation is not proof of commission collected or payable.
- No customer-facing payment controls, production provider credentials, live webhook subscription or payout action are enabled by this milestone.

### Release gates

1. Written Stitch approval and settlement model.
2. Sandbox client and required scopes: `client_paymentrequest`, `client_webhook_manage`, `client_refund`, and `client_disbursement` only where approved/needed.
3. Supplier onboarding/KYB and merchant provisioning workflow.
4. Exact payment method configuration and allowlisted HTTPS redirect/webhook domains.
5. Signed webhook subscription, duplicate/replay tests, amount/currency/reference matching and reconciliation.
6. Balanced ledger tests, partial/full refund tests, payout retry/reversal tests and dispute holds.
7. Legal/accounting review, privacy notices and customer/supplier terms.
8. Explicit production approval and staged release.

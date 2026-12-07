# VEXION Platform Expansion — Product and Technical Specification

**Status:** Development specification  
**Branch:** feature/vexion-platform-expansion-network-commerce  
**Target:** Extend the existing VEXION business operating platform without disrupting current production behaviour.

## 1. Product definition

VEXION is a connected business operating and commerce platform. It helps organisations run operations, understand verified performance, procure goods and services, and connect with other businesses.

Five connected capabilities:
1. **VEXION Business** — financial and operational control.
2. **VEXION Intelligence** — evidence-based insights and decision support.
3. **VEXION Network** — B2B discovery, quotations, orders and service bookings.
4. **VEXION Procurement** — purchasing workflows connected to suppliers, orders and inventory.
5. **VEXION Enterprise** — multi-company, multi-branch and organisation-wide administration.

These are capabilities within one platform, not five disconnected applications. The current repository already contains business operations, supplier purchasing, inventory, a private Business Network, conversations, Deal Rooms and quotations. This specification extends those foundations; it does not claim every capability is production validated.

## 2. Product principles

- **Evidence before intelligence:** actuals come from authorised source records. Forecasts and recommendations are labelled as estimates and explain their evidence.
- **Tenant isolation:** every business-owned record is scoped and authorised server-side.
- **Human approval:** payment settlement, supplier approval, refunds, disputes and consequential actions require authorised human decisions.
- **Auditability:** important state changes record actor, timestamp, reason and related object.
- **No double counting:** POS sales, invoices, procurement spend, inventory movements and Network orders remain distinct financial events. A Network purchase is not a POS sale.
- **Open industry model:** support multiple industries through configurable categories and attributes, while launching with a manageable set of categories.
- **No custody of funds by default:** use a compliant payment provider and approved marketplace/split-settlement capability if available. Do not represent VEXION as holding customer funds until legal, provider and operational approval exists.

## 3. VEXION Business

Core capabilities:
- POS connection registry and normalized transaction ingestion.
- Sales, refunds, voids and net-sales reporting.
- Income and expense records with source/provenance.
- Cash control, daily close and reconciliation.
- Inventory items, stock movements and cost tracking.
- Suppliers, purchase orders, payables and receivables.
- Financial reports and branch comparisons.
- Multi-terminal and multi-branch workspaces.

A provider is not advertised as natively integrated until its adapter has been tested against that provider's real sandbox or authorised production environment. CSV import is labelled as an import, not a live integration.

## 4. VEXION Intelligence

Intelligence consumes authorised business records and returns:
- sales and margin trends where cost data is available;
- unusual movements and data-quality warnings;
- stock depletion and replenishment signals;
- branch and terminal comparisons;
- cash-flow estimates with assumptions and date ranges;
- supplier fulfilment and price comparisons once sufficient transaction history exists.

Every insight carries a period, source coverage, confidence/limitations and a link to underlying records. If data is missing, stale or incomplete, show that limitation rather than inventing a value. AI must not silently create accounting entries, orders, payments or supplier commitments.

## 5. VEXION Network

### 5.1 Marketplace participants

A business workspace may act as buyer, supplier, service provider, or more than one role. Individual users act only through authorised business memberships.

- Buyer registration: free.
- Basic supplier registration and listing: free initially.
- Supplier verification: evidence-based and status-labelled.
- Premium placement and advertising: deferred; not part of initial monetisation.
- Product and service listings share common ownership, moderation and search foundations, but use different fulfilment workflows.

### 5.2 Product listings

Required fields:
- supplier business and listing owner;
- title, description, category and optional industry tags;
- SKU or supplier reference where applicable;
- unit of measure, minimum order quantity and quantity increments;
- currency and unit price or quote-required flag;
- stock/availability status and last-updated timestamp;
- delivery regions, lead time and fulfilment notes;
- listing status: draft, pending_review, published, paused, rejected, archived.

Do not display an exact stock quantity as current unless backed by a recent verified supplier update or inventory integration. Show an availability timestamp.

### 5.3 Service listings

Required fields:
- service provider business;
- title, scope, category and service area;
- pricing model: fixed, hourly, daily, per-unit or quote_required;
- scope assumptions, exclusions and deliverables;
- provider availability or request-to-schedule status;
- expected lead time;
- qualifications/certifications where relevant;
- listing moderation status.

Service fulfilment uses a booking/work-completion workflow, not a product dispatch workflow.

### 5.4 Transaction lifecycle

**Products:** draft → submitted → quoted/price-confirmed → ordered → accepted_by_supplier → payment_pending/paid (depending on provider flow) → processing → dispatched → delivered → buyer_confirmed → completed.

**Services:** request_created → quotation_submitted → quotation_accepted → scheduled → in_progress → provider_marked_complete → buyer_accepted → completed.

Exception states: declined, cancelled, expired, disputed, refunded. Valid transitions are enforced server-side. A client cannot arbitrarily set a transaction to completed.

Completion evidence can include buyer confirmation, delivery proof, service report or other agreed evidence. Required evidence varies by category and is configurable.

### 5.5 RFQ and quotation

- Buyers can request quotes from one or more suppliers.
- Each supplier sees only the RFQ addressed to them and the buyer details needed to respond.
- Quotations have line items, currency, quantities, taxes where applicable, delivery/service terms, validity period and notes.
- Totals are calculated server-side using decimal arithmetic.
- A quotation acceptance creates an order or service booking draft; it does not prove payment or completion.
- Version quotation changes rather than silently overwriting an offer already accepted.

### 5.6 Payments and commission

- Commission is calculated only on qualifying completed transactions under applicable supplier/buyer terms.
- Commission rules are versioned and recorded against the transaction when it becomes eligible.
- Initial planning assumption: configurable 1–3% commission, with 2% as an example only. This is not an approved final rate.
- The ledger distinguishes gross order value, discounts, tax, refunds, provider fees, commission, supplier net settlement and unsettled amounts.
- Refunds and partial refunds create reversing ledger entries; never delete historical commission entries.
- If the chosen payment provider cannot support marketplace settlement, do not simulate split settlement. Use a separately approved, legally reviewed invoicing/collection process.
- VEXION must not claim funds are paid out until provider or bank settlement evidence confirms it.

### 5.7 Disputes and reviews

- Either party may raise a dispute within the configured policy window.
- Dispute records include reason, evidence references, timeline, assigned reviewer and outcome.
- Disputed transactions are excluded from final commission settlement until resolved, according to agreed terms.
- Reviews are allowed only after a transaction is completed and accepted; apply moderation and anti-abuse controls.
- Supplier verification, reviews and ratings are separate signals. A review is not proof of certification.

## 6. VEXION Procurement integration

1. VEXION Business identifies a replenishment need from recorded stock and sales.
2. An authorised user opens supplier discovery or creates an RFQ in VEXION Network.
3. Suppliers respond with quotations.
4. An authorised buyer selects an offer and issues a purchase order.
5. The supplier accepts and fulfils the order.
6. The buyer records goods received, including partial receipts or discrepancies.
7. Inventory is updated only from the accepted goods-received record.
8. Payables/finance records are created or linked without double-counting.
9. The order and supplier performance record become available for reporting.

A marketplace order alone must not increase inventory. Inventory increases only after a verified goods-received event. A purchase order is a workflow commitment, not proof of payment or delivery.

## 7. VEXION Enterprise

Enterprise capabilities build on the existing business/tenant model:
- organisation grouping and explicitly linked business workspaces;
- organisation owner, finance administrator, branch manager, procurement officer, auditor and read-only roles;
- branch-level access boundaries;
- consolidated reports that preserve source business and currency;
- approval policies for purchase orders and high-value actions;
- organisation-wide supplier directory and procurement controls;
- audit export and retention policies.

Cross-business visibility is never granted merely because workspaces share a display name or supplier relationship. Organisation membership and permissions must be explicit.

## 8. Pricing architecture

### Existing confirmed billing rule — preserve

- Standard: **R800 per active POS terminal per month**.
- Qualifying referral rate: **R500 per active POS terminal per month** after five successful, payment-verified referrals.
- The referral discount is not triggered by invitations or unverified sign-ups.
- Do not change these existing billing rules as part of this expansion.

### Proposed package stages — commercial decision pending

| Stage | Indicative price | Intended customer |
|---|---:|---|
| Starter | R800/month | Small business |
| Growth | R1,200/month | Growing business |
| Professional | R2,000/month | Established/multi-branch business |
| Enterprise | Custom | Large organisations |

These package figures were discussed as proposals only. It is not yet decided whether Growth and Professional are flat business subscriptions, per-terminal prices, or a base fee plus included terminals. They must not be applied to live billing until the owner approves the exact billing unit, included terminal allowance, overage price, feature entitlements, referral treatment and upgrade/downgrade rules.

VEXION Network's primary proposed monetisation is commission on qualifying completed transactions. Buyer accounts and basic supplier registration/listings are free initially. Do not add supplier subscriptions as a core revenue stream without a new product decision.

## 9. Suggested domain model for commerce expansion

Reuse existing business, membership, invitation, conversation, Deal Room and quotation entities where they fit. Avoid duplicating the current private messaging system.

Proposed new entities (conceptual names pending inspection of existing models):
- network_listings — common listing identity, owner, category, status and listing type.
- network_product_details — product-specific SKU, unit, MOQ and availability.
- network_service_details — scope, pricing model, service area and scheduling rules.
- network_rfqs — buyer request, scope, deadline and visibility.
- network_rfq_recipients — suppliers invited to quote.
- network_orders — accepted product purchase or service booking.
- network_order_lines — itemised product/service scope and agreed price.
- network_fulfilment_events — dispatch, delivery, work started/completed and evidence.
- network_payment_events — provider references and payment status, never raw card credentials.
- network_commission_rules — versioned category/contract rates and effective dates.
- network_commission_ledger — append-only commission, reversal and settlement entries.
- network_disputes — case, parties, reason, evidence and resolution.
- network_supplier_verifications — evidence metadata, reviewer and verification status.
- network_reviews — transaction-linked buyer feedback and moderation status.
- network_audit_events — security-sensitive and commercial state changes.

All new entities require tenant-aware foreign keys, database constraints, indexes, retention rules and explicit permission tests. Store money as decimal/numeric with ISO currency codes, never binary floating point.

## 10. API surface proposal

Use the existing /api/v1/network namespace and maintain compatibility with current invitations, conversations and Deal Rooms.

Potential route groups:
- Listings: create/list, detail/update, submit and moderation.
- Discovery: search and categories.
- RFQs: create/list and supplier recipients.
- Quotes: extend existing Deal Room quotation patterns or introduce RFQ-scoped quotations with clear ownership and versioning.
- Orders: create/list/detail and explicit accept/cancel/complete actions.
- Fulfilment: append-only dispatch, delivery, work-started and work-completed events.
- Payments: provider-specific webhook endpoints with signature verification and idempotency.
- Disputes: create, evidence reference, response and admin resolution.
- Supplier verification: submit evidence, reviewer queue and decision.
- Commission: read-only supplier ledger and restricted platform administration.
- Procurement bridge: authorised conversion of accepted Network orders into purchase orders and goods-received records.

Before implementation, inspect existing route names and models to avoid collisions. Every write route needs tenant isolation, role checks, state-transition validation, idempotency where appropriate and audit coverage.

## 11. Security, privacy and compliance gates

- Enforce object-level authorisation on every request; never rely on hidden UI controls.
- Keep uploaded identity, compliance and transaction evidence in private storage with short-lived access.
- Malware-scan files and fail closed if scanning is unavailable.
- Verify payment-provider webhook signatures and reject replayed events.
- Do not store card details, bank login credentials, passwords or OTPs.
- Record terms versions accepted by buyer and supplier.
- Apply POPIA principles: purpose limitation, data minimisation, access control, retention and data-subject request handling.
- Have supplier terms, buyer terms, cancellation/refund policy, commission disclosure, liability allocation and dispute policy reviewed before live commerce.
- Confirm payment-provider permission for marketplace activity and split settlement before enabling payment collection.
- Restrict regulated/prohibited categories and apply category-specific verification requirements.
- Supplier verification is not a government endorsement or blanket guarantee of quality.

## 12. Delivery plan and acceptance gates

### Phase A — foundation and product definition
Map existing network models, endpoints, Deal Room quotations and permission patterns. Confirm pricing billing unit and package entitlements. Define category taxonomy, listing schemas and transaction state machines. Write migration and API design before implementing tables.

### Phase B — supplier and listing workflow
Build supplier onboarding and verification queue, product/service listing creation, moderation and search. Acceptance: cross-tenant listing access tests, moderation tests, stale availability labels and private media controls.

### Phase C — RFQ, quotations and order workflow
Build buyer RFQs, supplier responses, quote comparison and acceptance, product orders and service bookings. Acceptance: state-transition tests, quote versioning, idempotency and audit tests.

### Phase D — fulfilment, disputes and commission ledger
Build delivery/service evidence, buyer acceptance, disputes and append-only commission ledger with refund reversals. Acceptance: no commission before eligible completion; no inventory increase before goods receipt; no false settlement claims.

### Phase E — VEXION Business integration
Connect RFQ and purchase order bridge, goods receipt to inventory movement, payables and supplier performance analytics. Acceptance: no duplicate financial entries and traceability from replenishment request to stock receipt.

### Phase F — payments and commercial launch
Select a payment provider only after checking current marketplace terms, South African availability and split-settlement support. Complete legal and tax review. Run a controlled pilot with real suppliers and buyers. Enable commissions only after provider, legal, operational and reconciliation gates pass.

### Phase G — Enterprise
Build organisation groups, roles, approval policies and consolidated reporting. Pilot with a multi-branch business before broad release.

## 13. Non-goals for the first marketplace release

- Holding customer funds in a VEXION-controlled wallet.
- Claiming instant or guaranteed supplier verification.
- Automated legal contract execution.
- Automatic inventory updates merely because an order was placed.
- AI-generated supplier credentials, stock quantities, quotations or payment confirmations.
- Launching every industry category at once.
- Replacing existing POS, accounting or ERP systems without validated integrations.

## 14. Definition of done

A feature is not complete because a page or endpoint exists. It is complete only when backend validation and authorisation are implemented; migrations upgrade and downgrade safely; tests cover success, failure, tenant isolation and state transitions; frontend loading/empty/error/success states exist; consequential actions are audited; source data and commercial status are accurately represented; staging validation passes with realistic test businesses; external dependencies are documented; and no production change occurs without release approval.

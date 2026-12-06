# VEXION Release Candidate Gate

This checklist defines the evidence required before VEXION can be called a release candidate. A polished dashboard is not release evidence.

## Release rules

- Work on a feature branch and review through a pull request.
- Do not merge or deploy until the required checks pass and the release owner approves.
- Do not use fabricated transactions, balances, customer activity, POS connections, payment receipts, or performance metrics.
- A successful automated test suite is necessary but does not prove a live third-party integration works.
- Preserve historical payment records during payment-provider changes.

## Gate 1 — Build, tests, and migrations

- [ ] Backend unit and API tests pass on the exact release commit.
- [ ] Frontend production build and lint/type checks pass on the exact release commit.
- [x] Full Alembic migration chain upgrades a clean PostgreSQL 16 database in CI; the latest migration also passes downgrade and re-upgrade.
- [ ] Upgrade a representative production-like existing database and validate backup/restore and recovery.
- [x] The latest EFT migration has a tested downgrade path in CI.
- [ ] Document and test full production rollback/recovery for data-bearing environments.
- [ ] No secrets, credentials, private bank details, or customer data are committed to source control.
- [ ] Dependency and static security checks have no unresolved release-blocking findings.

## Gate 2 — Authentication, authorisation, and tenant isolation

- [ ] Registration, login, logout/token revocation, password reset, and workspace switching are tested.
- [ ] Every business-owned read and write is scoped to the active business.
- [ ] Owner, admin, manager, staff, and employee permissions are tested against allowed and denied actions.
- [ ] Platform-operator permissions are separate from business membership roles and use an explicit user-ID allowlist (not a self-claimable business role or unverified email address).
- [ ] No business user can grant themselves platform-operator privileges.
- [ ] Sensitive files and download links are private, short-lived, and tenant-scoped.
- [ ] Security-sensitive actions create auditable events without logging secrets.

## Gate 3 — POS data integrity

- [ ] Each supported POS adapter has a named provider, documented contract, and provider-specific tests.
- [ ] Webhook/API authentication, signature verification, replay protection, and idempotency are tested.
- [ ] Duplicate, delayed, out-of-order, malformed, and partial transaction feeds are handled safely.
- [ ] Amounts use decimal arithmetic and currency is explicit.
- [ ] Terminal discovery only uses real, tenant-owned transaction data.
- [ ] Manual terminal registration is clearly distinguished from a verified live POS connection.
- [ ] A real provider sandbox or customer-authorised test feed has passed end-to-end validation.
- [ ] Unsupported providers are not marketed as integrated.

## Gate 4 — Finance, reporting, and reconciliation

- [ ] Income, expenses, cash flow, profit/loss, tax-related reports, and inventory figures reconcile to their source records.
- [ ] Date ranges, timezone boundaries, refunds, reversals, discounts, tax, and multiple currencies are tested where supported.
- [ ] Empty or incomplete datasets are shown as unavailable/zero only when semantically correct, never filled with sample figures.
- [ ] Reports identify their data source, currency, period, and any limitations.
- [ ] Import/export and reconciliation paths are tested against representative files and edge cases.

## Gate 5 — Subscription billing and EFT (release blocker)

- [x] New customer payment journeys no longer expose PayFast checkout, recurring updates, cancellation or ITN routes; historical PayFast records and tables are retained.
- [x] EFT backend invoice, bank-instruction, proof-upload, proof-completion, operator review and settlement endpoints are implemented on the development branch.
- [x] Proof upload is quarantined, content-validated and malware-scanned before it becomes reviewable; upload alone never activates service.
- [x] Platform billing-operator user-ID allowlist is separate from business membership roles and fails closed when unset.
- [ ] Configure `BILLING_ADMIN_USER_IDS` and bank instructions in Render private environment variables and validate them in a non-production environment.
- [x] Wire the repository React frontend to customer EFT invoices, instructions, proof uploads, invoice proof status and the operator review/settlement endpoints.
- [ ] Prove the published Base44 app is synchronised with this repository or migrate the published app to the tested React frontend.
- [x] Historical PayFast payment and charge records remain preserved for audit.
- [x] Subscription invoices are calculated per active POS terminal using the approved ZAR prices: R800 standard and R500 only after five payment-verified referrals.
- [x] Invoice references are unique and linked to the correct business, amount, and billing period.
- [x] Bank instructions are served only to authenticated customers with an unpaid invoice.
- [x] Invoice issuance and EFT instructions fail closed until bank details, private object storage and malware scanning are all configured.
- [x] Proof upload uses private quarantine, tenant-scoped records, file type/size validation and malware scanning; proof is never treated as proof of cleared funds.
- [ ] Validate private object storage and malware scanning with the configured non-production services using an actual staging S3 upload/download/delete and a live EICAR INSTREAM test against the deployed ClamAV daemon.
- [x] Add automated ClamAV INSTREAM protocol tests for clean verdict, EICAR FOUND verdict, truncated response and unreachable scanner; add EFT route tests proving infected proofs are rejected/deleted and scanner outages remain quarantined.
- [x] Only a separately authorised NexusAI platform billing operator can review and approve/reject a submission.
- [x] A business owner or administrator cannot approve their own payment.
- [x] Approval requires an exact cleared bank deposit amount and a unique bank-deposit reference; repeat approval is rejected.
- [x] Initial subscription activation happens only after verified settlement, never on proof upload.
- [ ] Validate recurring monthly invoice issuance, overdue handling, renewal and suspension policy.
- [x] Invoice issue, proof upload, proof rejection, settlement verification and subscription activation write billing audit events.
- [ ] Underpayment, overpayment, duplicate reference, reversed payment, late payment, and disputed payment paths are defined and tested.
- [ ] Customer billing history and admin review queues are tenant-safe and permission-tested.

## Gate 6 — Frontend/API contract

- [ ] Every visible action is connected to a documented backend operation or is explicitly disabled with an explanation.
- [ ] Loading, empty, error, retry, and permission-denied states are implemented.
- [ ] No UI implies that an action succeeded before the API confirms it.
- [ ] The deployed frontend points to the intended API environment and uses the supported authentication flow.
- [ ] Base44 preview/published UI and GitHub source are compared; sync is proven rather than assumed.

## Gate 7 — Operations and live validation

- [ ] Health/readiness checks distinguish process health from database and dependency readiness.
- [ ] Logs contain request correlation and safe diagnostics, not credentials or sensitive financial data.
- [ ] Backups, restore procedure, retention, alerting, and incident ownership are documented and tested.
- [ ] Production environment variables and external storage/scanning dependencies are verified without exposing their values.
- [ ] A real business pilot is run with written authorisation, real POS data, and an agreed support/rollback plan.
- [ ] POPIA/privacy notices, data-processing roles, retention, access controls, and customer support process are reviewed before onboarding live customer data.

## Current known blockers (6 December 2026)

- EFT API, ledger and repository React customer/admin UI are implemented on the development branch. Invoice issuance is fail-closed until all EFT dependencies are configured. Production EFT configuration is not set; the production Render API has no `BILLING_ADMIN_USER_IDS`, `EFT_*`, `S3_*` or `CLAMAV_HOST` keys. A private Neon Object Storage bucket and scoped storage credential have been created for the separate VEXION staging branch. Its S3 settings are configured on the staging Render API. A private Render ClamAV service is deployed in Frankfurt on TCP 3310, with updated signatures; the staging API has `CLAMAV_HOST` and `CLAMAV_PORT` configured and its latest deploy is live. The ClamAV daemon log confirms startup and a fresh `daily.cld` database update (version 28203; 355,834 signatures). The actual EICAR INSTREAM request against that deployed daemon and real S3 presigned upload/download/delete flow remain unverified.
- Historical PayFast models remain for audit. EFT invoices, submissions, settlements and audit events now have separate models and a migration; production migration validation remains outstanding.
- EFT proof uploads reuse the existing private quarantine and malware-scanning service; live S3-compatible storage and ClamAV configuration still need validation.
- The repository supports generic POS ingestion/import paths, but no named POS provider has been confirmed as production-certified for VEXION.
- Render deployment path is confirmed: `businessbrain-web` (static site) and `businessbrain-api` both build from this repository's `main` branch and auto-deploy on new commits. The live deploys still point to commit `760a002`; this feature branch has not been deployed.
- The published Base44 app (`vexion-next-core.base44.app`) is a separate surface and is not proven to be synchronised with the GitHub/Render frontend.
- Latest CI evidence (commit `ddc667f4625c757205d976d4c332341e62f9ae4f`): 181 backend tests pass; frontend production build and npm audit pass; PostgreSQL 16 full migration upgrade plus latest migration downgrade/re-upgrade pass. The ClamAV client now correctly reads the NUL-terminated response required by its `zINSTREAM` command framing. The protocol tests use a mocked scanner socket; they verify framing and fail-closed handling, not the deployed scanner itself.
- Passing CI does not establish live POS, bank settlement, private storage, email, or production migration readiness.

## Release decision

A release candidate may be declared only when all release-blocking items above have evidence attached to the exact candidate commit. External integrations that cannot yet be validated must be explicitly marked as pilot-only or unavailable, not represented as production-ready.


Staging infrastructure update (6 Dec 2026): private ClamAV service `vexion-staging-clamav-n22g` uses `clamav/clamav:1.4`, plan `1c-2g`, Frankfurt region, and TCP port 3310. The Render private service is not internet-facing. Staging API deployment `dep-dcaqq9gm7kps7397tdig` is live with the scanner host/port and private Neon S3 configuration. No production resources were changed.


Automated validation update (6 Dec 2026): commit `04be2f1e7e8d5e627333f66b791d0ef5c602404b` passed 181 backend tests, the full CI backend job, PostgreSQL migration smoke job, and frontend build/npm audit job. The initial ClamAV test run exposed two incorrect test terminators; those assertions were corrected and the rerun passed. No production services or databases were changed.


ClamAV protocol correction (6 Dec 2026): review of the official ClamAV protocol specification identified that `zINSTREAM` replies are NUL-terminated, not newline-terminated. The client parser and tests now use the matching NUL terminator. Latest CI on `ddc667f4625c757205d976d4c332341e62f9ae4f`: 181 backend tests pass, all three full-CI jobs pass (backend, PostgreSQL migration smoke, frontend build/npm audit). The live daemon EICAR test and live S3 upload/download/delete test are still release blockers.

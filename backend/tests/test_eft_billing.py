from test_auth import registration_payload


def register_owner(client, email):
    response = client.post("/api/v1/auth/register", json=registration_payload(email))
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def add_terminal(client, headers, terminal_id="EFT-POS-01"):
    response = client.post("/api/v1/billing/terminals", headers=headers, json={
        "external_terminal_id": terminal_id,
        "display_name": "Front till",
        "branch_name": "Bergville",
    })
    assert response.status_code == 201
    return response.json()




def configure_eft_settings(monkeypatch, settings):
    monkeypatch.setattr(settings, "eft_bank_name", "Test Bank")
    monkeypatch.setattr(settings, "eft_account_holder", "NexusAI Test")
    monkeypatch.setattr(settings, "eft_account_number", "0000000000")
    monkeypatch.setattr(settings, "eft_account_type", "Business")
    monkeypatch.setattr(settings, "eft_branch_code", "000000")
    monkeypatch.setattr(settings, "s3_bucket", "private-test-bucket")
    monkeypatch.setattr(settings, "s3_access_key_id", "test-access-key")
    monkeypatch.setattr(settings, "s3_secret_access_key", "test-secret-key")
    monkeypatch.setattr(settings, "clamav_host", "clamav.test.internal")


def test_eft_invoice_is_per_active_terminal_and_idempotent_for_period(client, monkeypatch):
    from app.core.config import settings
    configure_eft_settings(monkeypatch, settings)
    headers = register_owner(client, "eft-invoice-owner@example.com")
    add_terminal(client, headers, "EFT-POS-01")
    add_terminal(client, headers, "EFT-POS-02")

    issued = client.post("/api/v1/billing/eft/invoices", headers=headers)
    assert issued.status_code == 201
    body = issued.json()
    assert body["currency"] == "ZAR"
    assert body["terminal_count"] == 2
    assert body["unit_price"] == "800.00"
    assert body["total_amount"] == "1600.00"
    assert body["status"] == "issued"

    repeated = client.post("/api/v1/billing/eft/invoices", headers=headers)
    assert repeated.status_code == 201
    assert repeated.json()["id"] == body["id"]
    assert repeated.json()["invoice_reference"] == body["invoice_reference"]
    listed = client.get("/api/v1/billing/eft/invoices", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["payment_submission"] is None


def test_eft_invoice_requires_at_least_one_active_pos_terminal(client):
    headers = register_owner(client, "eft-no-terminal@example.com")
    response = client.post("/api/v1/billing/eft/invoices", headers=headers)
    assert response.status_code == 409


def test_eft_bank_instructions_are_private_and_fail_closed_until_configured(client, monkeypatch):
    from app.core.config import settings

    headers = register_owner(client, "eft-bank-details@example.com")
    add_terminal(client, headers)
    unavailable = client.post("/api/v1/billing/eft/invoices", headers=headers)
    assert unavailable.status_code == 503

    configure_eft_settings(monkeypatch, settings)
    invoice = client.post("/api/v1/billing/eft/invoices", headers=headers).json()
    monkeypatch.setattr(settings, "s3_bucket", "")
    unavailable = client.get(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/instructions",
        headers=headers,
    )
    assert unavailable.status_code == 503
    configure_eft_settings(monkeypatch, settings)
    instructions = client.get(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/instructions",
        headers=headers,
    )
    assert instructions.status_code == 200
    assert instructions.json()["payment_reference"] == invoice["invoice_reference"]
    assert instructions.json()["amount"] == "800.00"

    other = register_owner(client, "eft-other-tenant@example.com")
    hidden = client.get(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/instructions",
        headers=other,
    )
    assert hidden.status_code == 404


def test_eft_admin_queue_fails_closed_without_operator_allowlist(client, monkeypatch):
    from app.core.config import settings

    headers = register_owner(client, "eft-not-platform-admin@example.com")
    monkeypatch.setattr(settings, "billing_admin_user_ids", "")
    response = client.get("/api/v1/billing/eft/admin/submissions", headers=headers)
    assert response.status_code == 503


def test_eft_routes_require_authentication(client):
    assert client.get("/api/v1/billing/eft/invoices").status_code == 401
    assert client.post("/api/v1/billing/eft/invoices").status_code == 401



def test_eft_proof_does_not_activate_subscription_until_cleared_deposit_is_verified(client, monkeypatch):
    from datetime import date
    from app.core.config import settings
    import app.api.routes.eft_billing as eft_routes

    owner_headers = register_owner(client, "eft-paying-owner@example.com")
    configure_eft_settings(monkeypatch, settings)
    add_terminal(client, owner_headers)
    invoice = client.post("/api/v1/billing/eft/invoices", headers=owner_headers).json()

    monkeypatch.setattr(eft_routes, "presigned_upload", lambda *_args, **_kwargs: {
        "url": "https://private-storage.invalid", "fields": {"key": "test"}, "expires_in": 300
    })
    monkeypatch.setattr(eft_routes, "object_head", lambda _key: {
        "ContentLength": 20, "ContentType": "application/pdf"
    })
    monkeypatch.setattr(eft_routes, "validate_object_content", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(eft_routes, "scan_object_with_clamav", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(eft_routes, "promote_clean_object", lambda *_args, **_kwargs: None)

    upload = client.post(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/proof-upload",
        headers=owner_headers,
        json={
            "filename": "proof.pdf", "content_type": "application/pdf",
            "size_bytes": 20, "customer_bank_reference": "CUSTOMER-REF-123",
        },
    )
    assert upload.status_code == 201
    completed = client.post(
        f"/api/v1/billing/eft/proof-submissions/{upload.json()['submission_id']}/complete",
        headers=owner_headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "submitted"
    invoice_history = client.get("/api/v1/billing/eft/invoices", headers=owner_headers)
    assert invoice_history.json()[0]["payment_submission"]["status"] == "submitted"

    before = client.get("/api/v1/billing/me", headers=owner_headers).json()
    assert before["subscription_status"] == "not_started"
    assert before["payment_status"] == "not_configured"

    admin_headers = register_owner(client, "billing-admin@example.com")
    admin_user_id = client.get("/api/v1/auth/me", headers=admin_headers).json()["id"]
    monkeypatch.setattr(settings, "billing_admin_user_ids", admin_user_id)
    approval = client.post(
        f"/api/v1/billing/eft/admin/submissions/{upload.json()['submission_id']}/approve",
        headers=admin_headers,
        json={
            "bank_deposit_reference": "BANK-CLEARED-REF-001",
            "cleared_on": date.today().isoformat(),
            "amount_received": "800.00",
            "note": "Cleared deposit matched to bank statement.",
        },
    )
    assert approval.status_code == 200
    assert approval.json()["status"] == "paid"

    after = client.get("/api/v1/billing/me", headers=owner_headers).json()
    assert after["subscription_status"] == "active"
    assert after["payment_status"] == "paid"
    assert after["payment_provider"] == "eft"

    duplicate = client.post(
        f"/api/v1/billing/eft/admin/submissions/{upload.json()['submission_id']}/approve",
        headers=admin_headers,
        json={
            "bank_deposit_reference": "BANK-CLEARED-REF-001",
            "cleared_on": date.today().isoformat(),
            "amount_received": "800.00",
        },
    )
    assert duplicate.status_code == 409


def test_platform_billing_operator_cannot_approve_own_business_payment(client, monkeypatch):
    from datetime import date
    from app.core.config import settings
    import app.api.routes.eft_billing as eft_routes

    headers = register_owner(client, "same-business-billing-admin@example.com")
    operator_user_id = client.get("/api/v1/auth/me", headers=headers).json()["id"]
    monkeypatch.setattr(settings, "billing_admin_user_ids", operator_user_id)
    configure_eft_settings(monkeypatch, settings)
    add_terminal(client, headers, "SELF-APPROVAL-POS")
    invoice = client.post("/api/v1/billing/eft/invoices", headers=headers).json()

    monkeypatch.setattr(eft_routes, "presigned_upload", lambda *_args, **_kwargs: {
        "url": "https://private-storage.invalid", "fields": {"key": "test"}, "expires_in": 300
    })
    monkeypatch.setattr(eft_routes, "object_head", lambda _key: {
        "ContentLength": 20, "ContentType": "application/pdf"
    })
    monkeypatch.setattr(eft_routes, "validate_object_content", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(eft_routes, "scan_object_with_clamav", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(eft_routes, "promote_clean_object", lambda *_args, **_kwargs: None)

    upload = client.post(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/proof-upload",
        headers=headers,
        json={
            "filename": "proof.pdf", "content_type": "application/pdf",
            "size_bytes": 20, "customer_bank_reference": "SELF-REF-123",
        },
    )
    completed = client.post(
        f"/api/v1/billing/eft/proof-submissions/{upload.json()['submission_id']}/complete",
        headers=headers,
    )
    assert completed.status_code == 200

    denied = client.post(
        f"/api/v1/billing/eft/admin/submissions/{upload.json()['submission_id']}/approve",
        headers=headers,
        json={
            "bank_deposit_reference": "SELF-BANK-REF-001",
            "cleared_on": date.today().isoformat(),
            "amount_received": "800.00",
        },
    )
    assert denied.status_code == 403


def test_infected_payment_proof_is_rejected_and_never_promoted(client, monkeypatch):
    from fastapi import HTTPException
    from app.core.config import settings
    import app.api.routes.eft_billing as eft_routes

    owner_headers = register_owner(client, "eft-infected-proof@example.com")
    configure_eft_settings(monkeypatch, settings)
    add_terminal(client, owner_headers, "INFECTED-PROOF-POS")
    invoice = client.post("/api/v1/billing/eft/invoices", headers=owner_headers).json()

    monkeypatch.setattr(eft_routes, "presigned_upload", lambda *_args, **_kwargs: {
        "url": "https://private-storage.invalid", "fields": {"key": "test"}, "expires_in": 300
    })
    monkeypatch.setattr(eft_routes, "object_head", lambda _key: {
        "ContentLength": 20, "ContentType": "application/pdf"
    })
    monkeypatch.setattr(eft_routes, "validate_object_content", lambda *_args, **_kwargs: None)
    deleted = []
    promoted = []
    monkeypatch.setattr(eft_routes, "delete_object", lambda key: deleted.append(key))
    monkeypatch.setattr(eft_routes, "promote_clean_object", lambda *args: promoted.append(args))

    def infected_scan(_key):
        raise HTTPException(status_code=422, detail="The uploaded file failed the malware scan and cannot be shared.")

    monkeypatch.setattr(eft_routes, "scan_object_with_clamav", infected_scan)
    upload = client.post(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/proof-upload",
        headers=owner_headers,
        json={
            "filename": "infected.pdf", "content_type": "application/pdf",
            "size_bytes": 20, "customer_bank_reference": "INFECTED-REF-001",
        },
    )
    assert upload.status_code == 201
    submission_id = upload.json()["submission_id"]
    complete = client.post(
        f"/api/v1/billing/eft/proof-submissions/{submission_id}/complete",
        headers=owner_headers,
    )
    assert complete.status_code == 422
    assert promoted == []
    assert len(deleted) == 1
    history = client.get("/api/v1/billing/eft/invoices", headers=owner_headers).json()
    assert history[0]["payment_submission"]["status"] == "rejected"


def test_scanner_outage_keeps_proof_quarantined_for_safe_retry(client, monkeypatch):
    from fastapi import HTTPException
    from app.core.config import settings
    import app.api.routes.eft_billing as eft_routes

    owner_headers = register_owner(client, "eft-scanner-outage@example.com")
    configure_eft_settings(monkeypatch, settings)
    add_terminal(client, owner_headers, "SCANNER-OUTAGE-POS")
    invoice = client.post("/api/v1/billing/eft/invoices", headers=owner_headers).json()

    monkeypatch.setattr(eft_routes, "presigned_upload", lambda *_args, **_kwargs: {
        "url": "https://private-storage.invalid", "fields": {"key": "test"}, "expires_in": 300
    })
    monkeypatch.setattr(eft_routes, "object_head", lambda _key: {
        "ContentLength": 20, "ContentType": "application/pdf"
    })
    monkeypatch.setattr(eft_routes, "validate_object_content", lambda *_args, **_kwargs: None)
    deleted = []
    promoted = []
    monkeypatch.setattr(eft_routes, "delete_object", lambda key: deleted.append(key))
    monkeypatch.setattr(eft_routes, "promote_clean_object", lambda *args: promoted.append(args))

    def unavailable_scan(_key):
        raise HTTPException(status_code=503, detail="Malware scanner unavailable.")

    monkeypatch.setattr(eft_routes, "scan_object_with_clamav", unavailable_scan)
    upload = client.post(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/proof-upload",
        headers=owner_headers,
        json={
            "filename": "proof.pdf", "content_type": "application/pdf",
            "size_bytes": 20, "customer_bank_reference": "SCANNER-REF-001",
        },
    )
    assert upload.status_code == 201
    submission_id = upload.json()["submission_id"]
    complete = client.post(
        f"/api/v1/billing/eft/proof-submissions/{submission_id}/complete",
        headers=owner_headers,
    )
    assert complete.status_code == 503
    assert promoted == []
    assert deleted == []
    history = client.get("/api/v1/billing/eft/invoices", headers=owner_headers).json()
    assert history[0]["payment_submission"]["status"] == "upload_pending"

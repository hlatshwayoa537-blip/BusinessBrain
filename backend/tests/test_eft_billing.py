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


def test_eft_invoice_is_per_active_terminal_and_idempotent_for_period(client):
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


def test_eft_invoice_requires_at_least_one_active_pos_terminal(client):
    headers = register_owner(client, "eft-no-terminal@example.com")
    response = client.post("/api/v1/billing/eft/invoices", headers=headers)
    assert response.status_code == 409


def test_eft_bank_instructions_are_private_and_fail_closed_until_configured(client, monkeypatch):
    from app.core.config import settings

    headers = register_owner(client, "eft-bank-details@example.com")
    add_terminal(client, headers)
    invoice = client.post("/api/v1/billing/eft/invoices", headers=headers).json()

    monkeypatch.setattr(settings, "eft_bank_name", "")
    unavailable = client.get(
        f"/api/v1/billing/eft/invoices/{invoice['id']}/instructions",
        headers=headers,
    )
    assert unavailable.status_code == 503

    monkeypatch.setattr(settings, "eft_bank_name", "Test Bank")
    monkeypatch.setattr(settings, "eft_account_holder", "NexusAI Test")
    monkeypatch.setattr(settings, "eft_account_number", "0000000000")
    monkeypatch.setattr(settings, "eft_account_type", "Business")
    monkeypatch.setattr(settings, "eft_branch_code", "000000")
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
    monkeypatch.setattr(settings, "billing_admin_emails", "")
    response = client.get("/api/v1/billing/eft/admin/submissions", headers=headers)
    assert response.status_code == 503


def test_eft_routes_require_authentication(client):
    assert client.get("/api/v1/billing/eft/invoices").status_code == 401
    assert client.post("/api/v1/billing/eft/invoices").status_code == 401

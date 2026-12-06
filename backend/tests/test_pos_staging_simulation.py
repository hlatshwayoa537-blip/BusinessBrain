from datetime import datetime, timezone

from test_auth import registration_payload


def register_business_owner(client, email):
    response = client.post(
        "/api/v1/auth/register",
        json=registration_payload(email),
    )
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_terminal(client, headers, name):
    response = client.post(
        "/api/v1/pos/connections",
        headers=headers,
        json={
            "provider_name": "VEXION Staging Simulator",
            "display_name": name,
            "integration_method": "webhook",
        },
    )
    assert response.status_code == 201
    return response.json()


def transaction(receipt_id, amount):
    return {
        "external_transaction_id": receipt_id,
        "branch_name": "Staging Branch",
        "till_name": "Staging Till",
        "transaction_type": "sale",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "currency": "ZAR",
        "gross_amount": amount,
        "discount_amount": "0.00",
        "tax_amount": "0.00",
        "net_amount": amount,
        "payment_method": "card",
    }


def test_multi_terminal_simulation_is_idempotent_and_respects_disabled_terminals(client):
    headers = register_business_owner(client, "staging-multi-terminal@example.com")
    till_one = create_terminal(client, headers, "Simulation Till 1")
    till_two = create_terminal(client, headers, "Simulation Till 2")

    till_one_secret = till_one["webhook_secret"]
    till_two_secret = till_two["webhook_secret"]
    receipt = transaction("SIM-RECEIPT-0001", "125.50")

    # The same receipt delivered twice to one terminal must only be recorded once.
    first = client.post(
        f"/api/v1/pos/ingest/{till_one['id']}",
        headers={"X-Vexion-Secret": till_one_secret},
        json=receipt,
    )
    assert first.status_code == 201

    duplicate = client.post(
        f"/api/v1/pos/ingest/{till_one['id']}",
        headers={"X-Vexion-Secret": till_one_secret},
        json=receipt,
    )
    assert duplicate.status_code == 409

    # A different terminal may legitimately use the same provider receipt ID.
    second_terminal_receipt = client.post(
        f"/api/v1/pos/ingest/{till_two['id']}",
        headers={"X-Vexion-Secret": till_two_secret},
        json=receipt,
    )
    assert second_terminal_receipt.status_code == 201

    summary = client.get("/api/v1/pos/summary?days=7", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["transaction_count"] == 2
    assert summary.json()["sales_total"] == "251.00"
    assert summary.json()["net_sales"] == "251.00"

    # Disabling a terminal must prevent future ingestion without deleting its history.
    disabled = client.post(
        f"/api/v1/pos/connections/{till_two['id']}/disable",
        headers=headers,
    )
    assert disabled.status_code == 200
    assert disabled.json()["status"] == "disabled"

    blocked = client.post(
        f"/api/v1/pos/ingest/{till_two['id']}",
        headers={"X-Vexion-Secret": till_two_secret},
        json=transaction("SIM-RECEIPT-0002", "75.00"),
    )
    assert blocked.status_code == 401

    after_disable = client.get("/api/v1/pos/summary?days=7", headers=headers)
    assert after_disable.status_code == 200
    assert after_disable.json()["transaction_count"] == 2
    assert after_disable.json()["sales_total"] == "251.00"

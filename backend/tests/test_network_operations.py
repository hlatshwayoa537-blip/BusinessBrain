def register(client, email):
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Operations Admin",
        "email": email,
        "password": "A-strong-test-password-123",
        "business_name": "Operations Test Business",
        "industry": "Retail",
        "country": "ZA",
    })
    assert response.status_code == 201
    data = response.json()
    return data, {"Authorization": "Bearer " + data["access_token"]}


def test_network_operations_overview_requires_platform_admin(client, monkeypatch):
    registered, headers = register(client, "network-operations-admin@example.co.za")
    denied = client.get("/api/v1/network/admin/operations/overview", headers=headers)
    assert denied.status_code == 403

    monkeypatch.setenv("NETWORK_PLATFORM_ADMIN_USER_IDS", registered["user"]["id"])
    response = client.get("/api/v1/network/admin/operations/overview", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["counts"]["businesses"] == 1
    assert data["counts"]["supplier_profiles"] == 0
    assert data["counts"]["listings_pending"] == 0
    assert data["payment_status"] == "waiting_for_provider_approval"
    assert "calculations only" in data["financial_note"]

import pytest


def register(client, email):
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Network Test User",
        "email": email,
        "password": "A-strong-test-password-123",
        "business_name": "Network Test Trading",
        "industry": "Retail",
        "country": "ZA",
    })
    assert response.status_code == 201
    data = response.json()
    return data, {"Authorization": "Bearer " + data["access_token"]}


def supplier_profile():
    return {
        "supplier_type": "both",
        "legal_name": "Network Test Trading (Pty) Ltd",
        "registration_number": "2026/123456/07",
        "tax_number": None,
        "contact_name": "Test Contact",
        "contact_email": "supplier@example.co.za",
        "contact_phone": "+27315550123",
        "service_regions": ["KwaZulu-Natal", "Gauteng"],
    }


def product_listing():
    return {
        "listing_type": "product",
        "title": "Bulk maize meal",
        "description": "Wholesale maize meal supply in sealed commercial bags.",
        "category": "Agriculture and food",
        "industry_tags": ["wholesale", "agriculture"],
        "currency": "ZAR",
        "pricing_model": "per_unit",
        "unit_label": "25 kg bag",
        "unit_price": "185.00",
        "minimum_quantity": "10",
        "availability_status": "available",
        "lead_time": "2-4 business days",
    }


def test_supplier_verification_and_product_listing_publication(client, monkeypatch):
    registered, headers = register(client, "network-supplier@example.co.za")
    user_id = registered["user"]["id"]
    monkeypatch.setenv("NETWORK_REVIEWER_USER_IDS", user_id)

    saved = client.put("/api/v1/network/supplier-profile", headers=headers, json=supplier_profile())
    assert saved.status_code == 200
    assert saved.json()["verification_status"] == "not_submitted"

    submitted = client.post("/api/v1/network/supplier-profile/submit", headers=headers)
    assert submitted.status_code == 200
    assert submitted.json()["verification_status"] == "pending_review"

    queue = client.get("/api/v1/network/admin/suppliers/pending", headers=headers)
    assert queue.status_code == 200
    assert len(queue.json()) == 1

    approved = client.post(
        "/api/v1/network/admin/suppliers/" + submitted.json()["id"] + "/decision",
        headers=headers,
        json={"decision": "approve", "note": "Business details reviewed."},
    )
    assert approved.status_code == 200
    assert approved.json()["verification_status"] == "verified"

    created = client.post("/api/v1/network/listings", headers=headers, json=product_listing())
    assert created.status_code == 201
    assert created.json()["status"] == "draft"
    assert created.json()["unit_price"] == "185.00"

    pending = client.post("/api/v1/network/listings/" + created.json()["id"] + "/submit", headers=headers)
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending_review"

    listing_queue = client.get("/api/v1/network/admin/listings/pending", headers=headers)
    assert listing_queue.status_code == 200
    assert len(listing_queue.json()) == 1

    published = client.post(
        "/api/v1/network/admin/listings/" + created.json()["id"] + "/decision",
        headers=headers,
        json={"decision": "approve", "note": "Listing checked."},
    )
    assert published.status_code == 200
    assert published.json()["status"] == "published"

    public_rows = client.get("/api/v1/network/listings?listing_type=product", headers=headers)
    assert public_rows.status_code == 200
    assert len(public_rows.json()) == 1
    assert public_rows.json()[0]["business_name"] == "Network Test Trading"


def test_unverified_supplier_cannot_publish_or_create_listing(client):
    _, headers = register(client, "unverified-network@example.co.za")
    response = client.post("/api/v1/network/listings", headers=headers, json=product_listing())
    assert response.status_code == 409


def test_supplier_cannot_edit_pending_profile_without_resubmission(client):
    _, headers = register(client, "supplier-edit@example.co.za")
    client.put("/api/v1/network/supplier-profile", headers=headers, json=supplier_profile())
    submitted = client.post("/api/v1/network/supplier-profile/submit", headers=headers)
    assert submitted.status_code == 200

    changed = supplier_profile()
    changed["contact_phone"] = "+27315550999"
    updated = client.put("/api/v1/network/supplier-profile", headers=headers, json=changed)
    assert updated.status_code == 200
    assert updated.json()["verification_status"] == "not_submitted"

    listing = client.post("/api/v1/network/listings", headers=headers, json=product_listing())
    assert listing.status_code == 409


def test_supplier_cannot_access_another_business_listing(client, monkeypatch):
    first, first_headers = register(client, "first-network@example.co.za")
    _, second_headers = register(client, "second-network@example.co.za")
    monkeypatch.setenv("NETWORK_REVIEWER_USER_IDS", first["user"]["id"])

    client.put("/api/v1/network/supplier-profile", headers=first_headers, json=supplier_profile())
    submitted = client.post("/api/v1/network/supplier-profile/submit", headers=first_headers)
    client.post(
        "/api/v1/network/admin/suppliers/" + submitted.json()["id"] + "/decision",
        headers=first_headers,
        json={"decision": "approve"},
    )
    created = client.post("/api/v1/network/listings", headers=first_headers, json=product_listing())
    assert created.status_code == 201

    denied = client.patch(
        "/api/v1/network/listings/" + created.json()["id"],
        headers=second_headers,
        json={"title": "Attempted cross-business edit"},
    )
    assert denied.status_code == 404

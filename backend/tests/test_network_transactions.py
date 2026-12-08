from datetime import datetime, timedelta, timezone


def register_network_user(client, email, business_name):
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Network Transaction User",
        "email": email,
        "password": "A-strong-test-password-123",
        "business_name": business_name,
        "industry": "Retail",
        "country": "ZA",
    })
    assert response.status_code == 201, response.text
    data = response.json()
    return data, {"Authorization": "Bearer " + data["access_token"]}


def verified_listing(client, monkeypatch, supplier, headers, listing_type):
    user_id = supplier["user"]["id"]
    monkeypatch.setenv("NETWORK_REVIEWER_USER_IDS", user_id)
    profile = {
        "supplier_type": "both", "legal_name": supplier["business"]["name"],
        "registration_number": None, "tax_number": None,
        "contact_name": "Supplier Contact", "contact_email": supplier["user"]["email"],
        "contact_phone": "+27315550123", "service_regions": ["KwaZulu-Natal"],
    }
    assert client.put("/api/v1/network/supplier-profile", headers=headers, json=profile).status_code == 200
    submitted = client.post("/api/v1/network/supplier-profile/submit", headers=headers)
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        "/api/v1/network/admin/suppliers/" + submitted.json()["id"] + "/decision",
        headers=headers, json={"decision": "approve", "note": "Test review"},
    )
    assert approved.status_code == 200, approved.text
    listing = {
        "listing_type": listing_type,
        "title": "Bulk product supply" if listing_type == "product" else "Commercial electrical maintenance",
        "description": "Reliable supply or delivery of the requested commercial work and requirements.",
        "category": "General business", "industry_tags": ["business"],
        "currency": "ZAR", "pricing_model": "per_unit" if listing_type == "product" else "quote_required",
        "unit_label": "unit" if listing_type == "product" else None,
        "unit_price": "100.00" if listing_type == "product" else None,
        "minimum_quantity": "1" if listing_type == "product" else None,
        "availability_status": "available", "service_area": "KwaZulu-Natal" if listing_type == "service" else None,
        "lead_time": "3 business days",
    }
    created = client.post("/api/v1/network/listings", headers=headers, json=listing)
    assert created.status_code == 201, created.text
    pending = client.post("/api/v1/network/listings/" + created.json()["id"] + "/submit", headers=headers)
    assert pending.status_code == 200, pending.text
    published = client.post(
        "/api/v1/network/admin/listings/" + created.json()["id"] + "/decision",
        headers=headers, json={"decision": "approve", "note": "Test listing review"},
    )
    assert published.status_code == 200, published.text
    return published.json()


def test_product_rfq_quote_order_and_delivery_lifecycle(client, monkeypatch):
    supplier, supplier_headers = register_network_user(client, "network-product-supplier@example.co.za", "Product Supplier")
    buyer, buyer_headers = register_network_user(client, "network-product-buyer@example.co.za", "Product Buyer")
    listing = verified_listing(client, monkeypatch, supplier, supplier_headers, "product")

    request = client.post("/api/v1/network/requests", headers=buyer_headers, json={
        "listing_id": listing["id"], "quantity": "5",
        "description": "Please quote for five units and confirm delivery arrangements.",
        "fulfilment_location": "Bergville, KwaZulu-Natal",
    })
    assert request.status_code == 201, request.text
    inbox = client.get("/api/v1/network/requests/inbox", headers=supplier_headers)
    assert inbox.status_code == 200 and inbox.json()[0]["id"] == request.json()["id"]

    quote = client.post("/api/v1/network/requests/" + request.json()["id"] + "/quotes", headers=supplier_headers, json={
        "unit_price": "125.50", "valid_until": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        "notes": "Delivery included.",
    })
    assert quote.status_code == 201, quote.text
    assert quote.json()["total_amount"] == "627.50"

    accepted = client.post("/api/v1/network/quotes/" + quote.json()["id"] + "/decision", headers=buyer_headers, json={"decision": "accept"})
    assert accepted.status_code == 200, accepted.text
    order = accepted.json()["transaction"]
    assert order["status"] == "placed" and order["total_amount"] == "627.50"

    dispatch = client.post("/api/v1/network/orders/" + order["id"] + "/dispatch", headers=supplier_headers, json={"dispatch_reference": "TRACK-12345"})
    assert dispatch.status_code == 200 and dispatch.json()["status"] == "dispatched"
    delivered = client.post("/api/v1/network/orders/" + order["id"] + "/confirm-delivery", headers=buyer_headers)
    assert delivered.status_code == 200 and delivered.json()["status"] == "delivered"
    complete = client.post("/api/v1/network/orders/" + order["id"] + "/accept", headers=buyer_headers)
    assert complete.status_code == 200 and complete.json()["status"] == "completed"


def test_service_rfq_quote_and_booking_lifecycle(client, monkeypatch):
    supplier, supplier_headers = register_network_user(client, "network-service-supplier@example.co.za", "Service Supplier")
    buyer, buyer_headers = register_network_user(client, "network-service-buyer@example.co.za", "Service Buyer")
    listing = verified_listing(client, monkeypatch, supplier, supplier_headers, "service")

    request = client.post("/api/v1/network/requests", headers=buyer_headers, json={
        "listing_id": listing["id"], "quantity": "2",
        "description": "Please quote for two hours of electrical maintenance work.",
        "fulfilment_location": "Ladysmith, KwaZulu-Natal",
    })
    assert request.status_code == 201, request.text
    quote = client.post("/api/v1/network/requests/" + request.json()["id"] + "/quotes", headers=supplier_headers, json={
        "unit_price": "450.00",
        "valid_until": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        "proposed_start_at": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(),
        "notes": "Includes labour.",
    })
    assert quote.status_code == 201, quote.text
    accepted = client.post("/api/v1/network/quotes/" + quote.json()["id"] + "/decision", headers=buyer_headers, json={"decision": "accept"})
    assert accepted.status_code == 200, accepted.text
    booking = accepted.json()["transaction"]
    assert booking["status"] == "pending_confirmation"

    confirmed = client.post("/api/v1/network/bookings/" + booking["id"] + "/confirm", headers=supplier_headers)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "confirmed"
    completed = client.post("/api/v1/network/bookings/" + booking["id"] + "/complete", headers=supplier_headers)
    assert completed.status_code == 200 and completed.json()["status"] == "completed_by_supplier"
    accepted_work = client.post("/api/v1/network/bookings/" + booking["id"] + "/accept", headers=buyer_headers)
    assert accepted_work.status_code == 200 and accepted_work.json()["status"] == "completed"


def test_request_and_quote_permissions_and_minimum_quantity(client, monkeypatch):
    supplier, supplier_headers = register_network_user(client, "network-security-supplier@example.co.za", "Security Supplier")
    buyer, buyer_headers = register_network_user(client, "network-security-buyer@example.co.za", "Security Buyer")
    other, other_headers = register_network_user(client, "network-security-other@example.co.za", "Other Buyer")
    listing = verified_listing(client, monkeypatch, supplier, supplier_headers, "product")

    too_small = client.post("/api/v1/network/requests", headers=buyer_headers, json={
        "listing_id": listing["id"], "quantity": "0.5",
        "description": "Please provide a quotation for this product.",
    })
    assert too_small.status_code == 422

    request = client.post("/api/v1/network/requests", headers=buyer_headers, json={
        "listing_id": listing["id"], "quantity": "2",
        "description": "Please provide a quotation for these two products.",
    })
    assert request.status_code == 201
    forbidden = client.post("/api/v1/network/requests/" + request.json()["id"] + "/quotes", headers=other_headers, json={
        "unit_price": "120", "valid_until": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
    })
    assert forbidden.status_code == 404
    own_listing = client.post("/api/v1/network/requests", headers=supplier_headers, json={
        "listing_id": listing["id"], "quantity": "2",
        "description": "Attempt to request a quote from our own listing.",
    })
    assert own_listing.status_code == 409


def test_commission_assessment_and_dispute_lifecycle(client, monkeypatch):
    supplier, supplier_headers = register_network_user(client, "network-commercial-supplier@example.co.za", "Commercial Supplier")
    buyer, buyer_headers = register_network_user(client, "network-commercial-buyer@example.co.za", "Commercial Buyer")
    listing = verified_listing(client, monkeypatch, supplier, supplier_headers, "product")

    # Test-only 2% rule: production commission rates must be set by an authorised administrator.
    monkeypatch.setenv("NETWORK_FINANCE_ADMIN_USER_IDS", buyer["user"]["id"])
    rule = client.post("/api/v1/network/admin/commission-rules", headers=buyer_headers, json={
        "listing_type": "product", "category": "General business",
        "rate_bps": 200, "currency": "ZAR",
    })
    assert rule.status_code == 201, rule.text

    request = client.post("/api/v1/network/requests", headers=buyer_headers, json={
        "listing_id": listing["id"], "quantity": "4",
        "description": "Please quote for four units with delivery to the business premises.",
        "fulfilment_location": "Bergville, KwaZulu-Natal",
    })
    assert request.status_code == 201, request.text
    quote = client.post("/api/v1/network/requests/" + request.json()["id"] + "/quotes", headers=supplier_headers, json={
        "unit_price": "250.00",
        "valid_until": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
    })
    assert quote.status_code == 201, quote.text
    accepted = client.post("/api/v1/network/quotes/" + quote.json()["id"] + "/decision", headers=buyer_headers, json={"decision": "accept"})
    assert accepted.status_code == 200, accepted.text
    order = accepted.json()["transaction"]
    client.post("/api/v1/network/orders/" + order["id"] + "/dispatch", headers=supplier_headers, json={"dispatch_reference": "COMM-TRACK-01"})
    client.post("/api/v1/network/orders/" + order["id"] + "/confirm-delivery", headers=buyer_headers)
    completed = client.post("/api/v1/network/orders/" + order["id"] + "/accept", headers=buyer_headers)
    assert completed.status_code == 200, completed.text

    assessments = client.get("/api/v1/network/finance/assessments/mine", headers=buyer_headers)
    assert assessments.status_code == 200
    assessment = next(a for a in assessments.json() if a["order_id"] == order["id"])
    assert assessment["gross_amount"] == "1000.00"
    assert assessment["commission_rate_bps"] == 200
    assert assessment["commission_amount"] == "20.00"
    assert assessment["supplier_net_amount"] == "980.00"
    assert assessment["status"] == "awaiting_payment_integration"

    dispute = client.post("/api/v1/network/disputes", headers=buyer_headers, json={
        "transaction_type": "product", "transaction_id": order["id"],
        "reason": "damaged_goods",
        "description": "The delivered goods appear damaged and require a documented review.",
    })
    assert dispute.status_code == 201, dispute.text
    assert dispute.json()["status"] == "open"

    reply = client.post("/api/v1/network/disputes/" + dispute.json()["id"] + "/messages", headers=supplier_headers, json={
        "message": "We acknowledge the report and will review the delivery evidence.",
    })
    assert reply.status_code == 201, reply.text
    admin_queue = client.get("/api/v1/network/admin/disputes?status=under_review", headers=buyer_headers)
    assert admin_queue.status_code == 200
    assert any(d["id"] == dispute.json()["id"] for d in admin_queue.json())

    resolved = client.post("/api/v1/network/admin/disputes/" + dispute.json()["id"] + "/resolve", headers=buyer_headers, json={
        "resolution": "The parties agreed that the supplier will replace the damaged goods. No refund has been processed.",
    })
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    refreshed = client.get("/api/v1/network/finance/assessments/mine", headers=buyer_headers)
    assessment = next(a for a in refreshed.json() if a["order_id"] == order["id"])
    assert assessment["status"] == "awaiting_payment_integration"


def test_commission_rate_not_configured_is_not_invented(client, monkeypatch):
    supplier, supplier_headers = register_network_user(client, "network-no-rate-supplier@example.co.za", "No Rate Supplier")
    buyer, buyer_headers = register_network_user(client, "network-no-rate-buyer@example.co.za", "No Rate Buyer")
    listing = verified_listing(client, monkeypatch, supplier, supplier_headers, "product")
    request = client.post("/api/v1/network/requests", headers=buyer_headers, json={
        "listing_id": listing["id"], "quantity": "2",
        "description": "Please quote for two units and confirm the delivery details.",
    })
    assert request.status_code == 201, request.text
    quote = client.post("/api/v1/network/requests/" + request.json()["id"] + "/quotes", headers=supplier_headers, json={
        "unit_price": "100.00",
        "valid_until": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
    })
    assert quote.status_code == 201, quote.text
    accepted = client.post("/api/v1/network/quotes/" + quote.json()["id"] + "/decision", headers=buyer_headers, json={"decision": "accept"})
    assert accepted.status_code == 200, accepted.text
    assessments = client.get("/api/v1/network/finance/assessments/mine", headers=buyer_headers)
    assessment = next(a for a in assessments.json() if a["order_id"] == accepted.json()["transaction"]["id"])
    assert assessment["status"] == "rate_not_configured"
    assert assessment["commission_rate_bps"] is None
    assert assessment["commission_amount"] is None
    assert assessment["supplier_net_amount"] is None

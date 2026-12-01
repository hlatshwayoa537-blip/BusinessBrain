from datetime import datetime, timezone

from sqlalchemy import select

from app.db import get_db
from app.models import Business, Membership


EARLIER_MEMBERSHIP = datetime(2020, 1, 1, tzinfo=timezone.utc)
LATER_MEMBERSHIP = datetime(2024, 1, 1, tzinfo=timezone.utc)


def registration_payload(email="workspace-profile@example.com"):
    return {
        "full_name": "Workspace Test Founder",
        "email": email,
        "password": "A-strong-test-password-123",
        "business_name": "Original Trading",
        "industry": "Retail",
        "country": "ZA",
    }


def add_membership(client, user_id, name, role, created_at, city=None):
    db_generator = client.app.dependency_overrides[get_db]()
    db = next(db_generator)
    try:
        business = Business(name=name, industry="Retail", country="ZA", city=city)
        db.add(business)
        db.flush()
        db.add(
            Membership(
                user_id=user_id,
                business_id=business.id,
                role=role,
                created_at=created_at,
            )
        )
        db.commit()
        return business.id
    finally:
        db_generator.close()


def update_membership(client, user_id, business_id, *, role=None, created_at=None):
    db_generator = client.app.dependency_overrides[get_db]()
    db = next(db_generator)
    try:
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == user_id,
                Membership.business_id == business_id,
            )
        )
        assert membership is not None
        if role is not None:
            membership.role = role
        if created_at is not None:
            membership.created_at = created_at
        db.commit()
    finally:
        db_generator.close()


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def register_user(client, email):
    response = client.post(
        "/api/v1/auth/register",
        json=registration_payload(email),
    )
    assert response.status_code == 201
    return response.json()


def test_profile_update_targets_the_switched_business(client):
    registered = register_user(client, "switched-owner@example.com")
    user_id = registered["user"]["id"]
    original_id = registered["business"]["id"]
    original_headers = auth_headers(registered["access_token"])
    update_membership(
        client, user_id, original_id, created_at=EARLIER_MEMBERSHIP
    )
    selected_id = add_membership(
        client,
        user_id,
        "Selected Trading",
        "owner",
        LATER_MEMBERSHIP,
        city="Before update",
    )

    switched = client.post(
        "/api/v1/auth/business/switch",
        headers=original_headers,
        json={"business_id": selected_id},
    )
    assert switched.status_code == 200
    selected_headers = auth_headers(switched.json()["access_token"])

    response = client.patch(
        "/api/v1/auth/business/profile",
        headers=selected_headers,
        json={"city": "Selected City"},
    )
    assert response.status_code == 200
    assert response.json()["id"] == selected_id
    assert response.json()["city"] == "Selected City"

    original = client.get(
        "/api/v1/auth/business/profile", headers=original_headers
    )
    assert original.status_code == 200
    assert original.json()["id"] == original_id
    assert original.json()["city"] is None


def test_staff_roles_cannot_update_the_selected_business_profile(client):
    registered = register_user(client, "staff-profile@example.com")
    user_id = registered["user"]["id"]
    original_id = registered["business"]["id"]
    original_headers = auth_headers(registered["access_token"])
    update_membership(
        client, user_id, original_id, created_at=EARLIER_MEMBERSHIP
    )

    for role in ("manager", "employee", "hr"):
        selected_id = add_membership(
            client,
            user_id,
            f"{role.title()} Workspace",
            role,
            LATER_MEMBERSHIP,
            city="Must remain unchanged",
        )
        switched = client.post(
            "/api/v1/auth/business/switch",
            headers=original_headers,
            json={"business_id": selected_id},
        )
        assert switched.status_code == 200
        selected_headers = auth_headers(switched.json()["access_token"])

        denied = client.patch(
            "/api/v1/auth/business/profile",
            headers=selected_headers,
            json={"city": "Must not be written"},
        )
        assert denied.status_code == 403
        assert denied.json()["detail"] == (
            "Only business owners or administrators can edit this profile."
        )

        selected = client.get(
            "/api/v1/auth/business/profile", headers=selected_headers
        )
        assert selected.status_code == 200
        assert selected.json()["id"] == selected_id
        assert selected.json()["city"] == "Must remain unchanged"


def test_selected_owner_can_edit_when_older_membership_is_staff(client):
    registered = register_user(client, "selected-owner@example.com")
    user_id = registered["user"]["id"]
    original_id = registered["business"]["id"]
    original_headers = auth_headers(registered["access_token"])
    update_membership(
        client,
        user_id,
        original_id,
        role="manager",
        created_at=EARLIER_MEMBERSHIP,
    )
    selected_id = add_membership(
        client,
        user_id,
        "Later Owned Workspace",
        "owner",
        LATER_MEMBERSHIP,
        city="Before update",
    )

    switched = client.post(
        "/api/v1/auth/business/switch",
        headers=original_headers,
        json={"business_id": selected_id},
    )
    assert switched.status_code == 200
    selected_headers = auth_headers(switched.json()["access_token"])

    response = client.patch(
        "/api/v1/auth/business/profile",
        headers=selected_headers,
        json={"city": "Owner Updated"},
    )
    assert response.status_code == 200
    assert response.json()["id"] == selected_id
    assert response.json()["city"] == "Owner Updated"

    original = client.get(
        "/api/v1/auth/business/profile", headers=original_headers
    )
    assert original.status_code == 200
    assert original.json()["id"] == original_id
    assert original.json()["city"] is None


def test_selected_admin_edits_selected_business_not_oldest(client):
    registered = register_user(client, "selected-admin@example.com")
    user_id = registered["user"]["id"]
    original_id = registered["business"]["id"]
    original_headers = auth_headers(registered["access_token"])
    update_membership(
        client, user_id, original_id, created_at=EARLIER_MEMBERSHIP
    )
    selected_id = add_membership(
        client,
        user_id,
        "Admin Workspace",
        "admin",
        LATER_MEMBERSHIP,
        city="Before admin update",
    )

    switched = client.post(
        "/api/v1/auth/business/switch",
        headers=original_headers,
        json={"business_id": selected_id},
    )
    assert switched.status_code == 200
    selected_headers = auth_headers(switched.json()["access_token"])

    response = client.patch(
        "/api/v1/auth/business/profile",
        headers=selected_headers,
        json={"city": "Admin Updated"},
    )
    assert response.status_code == 200
    assert response.json()["id"] == selected_id
    assert response.json()["city"] == "Admin Updated"

    original = client.get(
        "/api/v1/auth/business/profile", headers=original_headers
    )
    assert original.status_code == 200
    assert original.json()["id"] == original_id
    assert original.json()["city"] is None


def test_profile_update_ignores_client_supplied_business_id(client):
    registered = register_user(client, "ignore-business-id@example.com")
    outsider = register_user(client, "unrelated-business@example.com")
    user_id = registered["user"]["id"]
    original_id = registered["business"]["id"]
    original_headers = auth_headers(registered["access_token"])
    update_membership(
        client, user_id, original_id, created_at=EARLIER_MEMBERSHIP
    )
    selected_id = add_membership(
        client,
        user_id,
        "Selected Workspace",
        "owner",
        LATER_MEMBERSHIP,
        city="Before update",
    )

    switched = client.post(
        "/api/v1/auth/business/switch",
        headers=original_headers,
        json={"business_id": selected_id},
    )
    assert switched.status_code == 200
    selected_headers = auth_headers(switched.json()["access_token"])

    response = client.patch(
        "/api/v1/auth/business/profile",
        headers=selected_headers,
        json={
            "city": "Only Selected Workspace",
            "business_id": outsider["business"]["id"],
        },
    )
    assert response.status_code == 200
    assert response.json()["id"] == selected_id
    assert response.json()["city"] == "Only Selected Workspace"

    outsider_profile = client.get(
        "/api/v1/auth/business/profile",
        headers=auth_headers(outsider["access_token"]),
    )
    assert outsider_profile.status_code == 200
    assert outsider_profile.json()["id"] == outsider["business"]["id"]
    assert outsider_profile.json()["city"] is None

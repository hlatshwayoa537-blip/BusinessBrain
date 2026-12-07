import json
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.business_context import get_business_membership
from app.api.routes.auth import get_current_user
from app.db import get_db
from app.models import Business, Membership, NetworkListing, NetworkSupplierProfile, User

router = APIRouter(prefix="/network", tags=["VEXION Network catalogue"])
MANAGERS = {"owner", "admin", "manager"}
READERS = MANAGERS | {"staff", "employee"}
LISTING_TYPES = {"product", "service"}


def workspace(user: User, db: Session, write: bool = False) -> Membership:
    membership = get_business_membership(user, db)
    allowed = MANAGERS if write else READERS
    if membership.role not in allowed:
        raise HTTPException(status_code=403, detail="Your business role does not have VEXION Network access.")
    return membership


def reviewer_required(user: User) -> None:
    allowed = {value.strip() for value in os.getenv("NETWORK_REVIEWER_USER_IDS", "").split(",") if value.strip()}
    if not allowed or user.id not in allowed:
        raise HTTPException(status_code=403, detail="Network verification reviewer access is not configured for this account.")


def supplier_payload(row: NetworkSupplierProfile) -> dict:
    return {
        "id": row.id, "business_id": row.business_id, "supplier_type": row.supplier_type,
        "legal_name": row.legal_name, "registration_number": row.registration_number, "tax_number": row.tax_number,
        "contact_name": row.contact_name, "contact_email": row.contact_email,
        "contact_phone": row.contact_phone, "service_regions": json.loads(row.service_regions_json or "[]"),
        "verification_status": row.verification_status, "verification_note": row.verification_note,
        "submitted_at": row.submitted_at, "reviewed_at": row.reviewed_at,
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


def listing_payload(row: NetworkListing, business: Business | None = None) -> dict:
    return {
        "id": row.id, "business_id": row.business_id,
        "business_name": business.name if business else None,
        "listing_type": row.listing_type, "title": row.title, "description": row.description,
        "category": row.category, "industry_tags": json.loads(row.industry_tags_json or "[]"),
        "currency": row.currency, "pricing_model": row.pricing_model,
        "unit_label": row.unit_label, "unit_price": str(row.unit_price) if row.unit_price is not None else None,
        "minimum_quantity": str(row.minimum_quantity) if row.minimum_quantity is not None else None,
        "availability_status": row.availability_status,
        "availability_updated_at": row.availability_updated_at,
        "service_area": row.service_area, "lead_time": row.lead_time,
        "status": row.status, "moderation_note": row.moderation_note,
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


class SupplierProfileInput(BaseModel):
    supplier_type: str = Field(default="both", pattern=r"^(products|services|both)$")
    legal_name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = Field(default=None, max_length=100)
    tax_number: str | None = Field(default=None, max_length=100)
    contact_name: str = Field(min_length=2, max_length=160)
    contact_email: EmailStr
    contact_phone: str = Field(min_length=7, max_length=40)
    service_regions: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("service_regions")
    @classmethod
    def clean_regions(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(value.strip() for value in values if value.strip()))
        if any(len(value) > 120 for value in cleaned):
            raise ValueError("Each service region must be 120 characters or fewer.")
        return cleaned


class ListingCreate(BaseModel):
    listing_type: str = Field(pattern=r"^(product|service)$")
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=20, max_length=6000)
    category: str = Field(min_length=2, max_length=100)
    industry_tags: list[str] = Field(default_factory=list, max_length=20)
    currency: str = Field(default="ZAR", pattern=r"^[A-Za-z]{3}$")
    pricing_model: str = Field(pattern=r"^(fixed|hourly|daily|per_unit|quote_required)$")
    unit_label: str | None = Field(default=None, max_length=40)
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    minimum_quantity: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=3)
    availability_status: str = Field(default="available", pattern=r"^(available|limited|quote_required|temporarily_unavailable)$")
    service_area: str | None = Field(default=None, max_length=240)
    lead_time: str | None = Field(default=None, max_length=120)

    @field_validator("industry_tags")
    @classmethod
    def clean_tags(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(value.strip() for value in values if value.strip()))
        if any(len(value) > 80 for value in cleaned):
            raise ValueError("Industry tags must be 80 characters or fewer.")
        return cleaned

    @model_validator(mode="after")
    def validate_listing_rules(self):
        if self.listing_type == "product" and self.pricing_model not in {"fixed", "quote_required", "per_unit"}:
            raise ValueError("Products must use fixed, per-unit or quote-required pricing.")
        if self.listing_type == "service" and self.pricing_model not in {"fixed", "hourly", "daily", "per_unit", "quote_required"}:
            raise ValueError("Select a supported service pricing model.")
        if self.pricing_model == "quote_required" and self.unit_price is not None:
            raise ValueError("Do not set a unit price when pricing requires a quotation.")
        if self.pricing_model != "quote_required" and self.unit_price is None:
            raise ValueError("Enter a price or select quote-required pricing.")
        return self


class ListingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, min_length=20, max_length=6000)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    industry_tags: list[str] | None = Field(default=None, max_length=20)
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    pricing_model: str | None = Field(default=None, pattern=r"^(fixed|hourly|daily|per_unit|quote_required)$")
    unit_label: str | None = Field(default=None, max_length=40)
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    minimum_quantity: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=3)
    availability_status: str | None = Field(default=None, pattern=r"^(available|limited|quote_required|temporarily_unavailable)$")
    service_area: str | None = Field(default=None, max_length=240)
    lead_time: str | None = Field(default=None, max_length=120)


class ModerationDecision(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject)$")
    note: str | None = Field(default=None, max_length=1000)


@router.get("/supplier-profile")
def get_supplier_profile(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db)
    row = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id == membership.business_id))
    return supplier_payload(row) if row else None


@router.put("/supplier-profile")
def save_supplier_profile(payload: SupplierProfileInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db, write=True)
    row = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id == membership.business_id))
    values = payload.model_dump()
    values["legal_name"] = values["legal_name"].strip()
    values["contact_name"] = values["contact_name"].strip()
    values["contact_email"] = values["contact_email"].strip().lower()
    values["contact_phone"] = values["contact_phone"].strip()
    values["service_regions_json"] = json.dumps(values.pop("service_regions"), ensure_ascii=False)
    if row and row.verification_status in {"verified", "pending_review", "rejected"}:
        prior_status = row.verification_status
        row.verification_status = "not_submitted"
        row.reviewed_at = None
        row.reviewed_by_user_id = None
        row.verification_note = "Supplier details changed; resubmission is required."
        if prior_status == "verified":
            affected = db.scalars(select(NetworkListing).where(NetworkListing.business_id == membership.business_id, NetworkListing.status.in_({"published", "pending_review"}))).all()
            for listing in affected:
                listing.status = "paused" if listing.status == "published" else "draft"
                listing.moderation_note = "Supplier profile changed; listing review is required again."
                listing.updated_at = datetime.now(timezone.utc)
    if row:
        for key, value in values.items():
            setattr(row, key, value)
        row.updated_at = datetime.now(timezone.utc)
    else:
        row = NetworkSupplierProfile(id=str(uuid.uuid4()), business_id=membership.business_id, **values)
        db.add(row)
    db.commit()
    db.refresh(row)
    return supplier_payload(row)


@router.post("/supplier-profile/submit")
def submit_supplier_profile(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db, write=True)
    row = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id == membership.business_id).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Save the supplier profile before submitting it for verification.")
    if row.verification_status == "verified":
        return supplier_payload(row)
    row.verification_status = "pending_review"
    row.verification_note = None
    row.submitted_at = datetime.now(timezone.utc)
    row.updated_at = row.submitted_at
    db.commit()
    db.refresh(row)
    return supplier_payload(row)


@router.get("/admin/suppliers/pending")
def pending_supplier_reviews(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reviewer_required(user)
    rows = db.scalars(select(NetworkSupplierProfile).where(
        NetworkSupplierProfile.verification_status == "pending_review"
    ).order_by(NetworkSupplierProfile.submitted_at.asc()).limit(200)).all()
    result = []
    for row in rows:
        business = db.get(Business, row.business_id)
        result.append({**supplier_payload(row), "business_name": business.name if business else None})
    return result


@router.post("/admin/suppliers/{profile_id}/decision")
def decide_supplier(profile_id: str, payload: ModerationDecision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reviewer_required(user)
    row = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.id == profile_id).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Supplier application not found.")
    if row.verification_status != "pending_review":
        raise HTTPException(status_code=409, detail="Only pending supplier applications can be reviewed.")
    row.verification_status = "verified" if payload.decision == "approve" else "rejected"
    row.verification_note = payload.note.strip() if payload.note else None
    row.reviewed_by_user_id = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    row.updated_at = row.reviewed_at
    db.commit()
    db.refresh(row)
    return supplier_payload(row)


@router.get("/listings")
def search_network_listings(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    listing_type: str | None = Query(default=None, pattern=r"^(product|service)$"),
    category: str | None = Query(default=None, max_length=100),
    country: str | None = Query(default=None, min_length=2, max_length=2),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    statement = select(NetworkListing, Business).join(Business, Business.id == NetworkListing.business_id).join(
        NetworkSupplierProfile, NetworkSupplierProfile.business_id == Business.id
    ).where(
        NetworkListing.status == "published",
        NetworkSupplierProfile.verification_status == "verified",
    )
    if q:
        term = f"%{q.strip()}%"
        statement = statement.where(or_(NetworkListing.title.ilike(term), NetworkListing.description.ilike(term), Business.name.ilike(term)))
    if listing_type:
        statement = statement.where(NetworkListing.listing_type == listing_type)
    if category:
        statement = statement.where(NetworkListing.category.ilike(f"%{category.strip()}%"))
    if country:
        statement = statement.where(Business.country == country.upper())
    rows = db.execute(statement.order_by(NetworkListing.updated_at.desc()).limit(limit)).all()
    return [listing_payload(row, business) for row, business in rows]


@router.get("/listings/mine")
def my_network_listings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db)
    rows = db.scalars(select(NetworkListing).where(
        NetworkListing.business_id == membership.business_id
    ).order_by(NetworkListing.updated_at.desc()).limit(200)).all()
    return [listing_payload(row) for row in rows]


@router.post("/listings", status_code=status.HTTP_201_CREATED)
def create_network_listing(payload: ListingCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db, write=True)
    profile = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id == membership.business_id))
    if not profile or profile.verification_status != "verified":
        raise HTTPException(status_code=409, detail="Your supplier profile must be verified before creating marketplace listings.")
    values = payload.model_dump()
    values["title"] = values["title"].strip()
    values["description"] = values["description"].strip()
    values["category"] = values["category"].strip()
    values["currency"] = values["currency"].upper()
    values["industry_tags_json"] = json.dumps(values.pop("industry_tags"), ensure_ascii=False)
    if values["listing_type"] == "product" and profile.supplier_type not in {"products", "both"}:
        raise HTTPException(status_code=403, detail="Your supplier profile is not approved to list products.")
    if values["listing_type"] == "service" and profile.supplier_type not in {"services", "both"}:
        raise HTTPException(status_code=403, detail="Your supplier profile is not approved to list services.")
    row = NetworkListing(id=str(uuid.uuid4()), business_id=membership.business_id, created_by_user_id=user.id, status="draft", **values)
    db.add(row)
    db.commit()
    db.refresh(row)
    return listing_payload(row)


@router.patch("/listings/{listing_id}")
def update_network_listing(listing_id: str, payload: ListingUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db, write=True)
    row = db.scalar(select(NetworkListing).where(
        NetworkListing.id == listing_id, NetworkListing.business_id == membership.business_id
    ).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found.")
    if row.status not in {"draft", "rejected", "paused"}:
        raise HTTPException(status_code=409, detail="Only draft, rejected or paused listings can be edited.")
    changes = payload.model_dump(exclude_unset=True)
    tags = changes.pop("industry_tags", None)
    if tags is not None:
        cleaned_tags = list(dict.fromkeys(tag.strip() for tag in tags if tag.strip()))
        if any(len(tag) > 80 for tag in cleaned_tags):
            raise HTTPException(status_code=422, detail="Industry tags must be 80 characters or fewer.")
        changes["industry_tags_json"] = json.dumps(cleaned_tags, ensure_ascii=False)
    final_pricing_model = changes.get("pricing_model", row.pricing_model)
    final_unit_price = changes.get("unit_price", row.unit_price)
    if row.listing_type == "product" and final_pricing_model not in {"fixed", "per_unit", "quote_required"}:
        raise HTTPException(status_code=422, detail="Products must use fixed, per-unit or quote-required pricing.")
    if final_pricing_model == "quote_required":
        if final_unit_price is not None and "unit_price" not in changes:
            changes["unit_price"] = None
        elif final_unit_price is not None:
            raise HTTPException(status_code=422, detail="Do not set a unit price when pricing requires a quotation.")
    elif final_unit_price is None:
        raise HTTPException(status_code=422, detail="Enter a price or select quote-required pricing.")
    for key in ("title", "description", "category"):
        if key in changes and changes[key] is not None:
            changes[key] = changes[key].strip()
    if "currency" in changes and changes["currency"] is not None:
        changes["currency"] = changes["currency"].upper()
    for key, value in changes.items():
        setattr(row, key, value)
    if "availability_status" in changes:
        row.availability_updated_at = datetime.now(timezone.utc)
    row.status = "draft"
    row.moderation_note = None
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return listing_payload(row)


@router.post("/listings/{listing_id}/submit")
def submit_network_listing(listing_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    membership = workspace(user, db, write=True)
    row = db.scalar(select(NetworkListing).where(
        NetworkListing.id == listing_id, NetworkListing.business_id == membership.business_id
    ).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found.")
    profile = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id == membership.business_id))
    if not profile or profile.verification_status != "verified":
        raise HTTPException(status_code=409, detail="Supplier verification is required before submitting listings.")
    if row.status not in {"draft", "rejected"}:
        raise HTTPException(status_code=409, detail="Only draft or rejected listings can be submitted.")
    row.status = "pending_review"
    row.moderation_note = None
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return listing_payload(row)


@router.get("/admin/listings/pending")
def pending_listing_reviews(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reviewer_required(user)
    rows = db.execute(select(NetworkListing, Business).join(Business, Business.id == NetworkListing.business_id).where(
        NetworkListing.status == "pending_review"
    ).order_by(NetworkListing.created_at.asc()).limit(200)).all()
    return [listing_payload(row, business) for row, business in rows]


@router.post("/admin/listings/{listing_id}/decision")
def decide_listing(listing_id: str, payload: ModerationDecision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reviewer_required(user)
    row = db.scalar(select(NetworkListing).where(NetworkListing.id == listing_id).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Listing not found.")
    if row.status != "pending_review":
        raise HTTPException(status_code=409, detail="Only pending listings can be moderated.")
    if payload.decision == "approve":
        profile = db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id == row.business_id))
        if not profile or profile.verification_status != "verified":
            raise HTTPException(status_code=409, detail="The supplier must remain verified before a listing can be published.")
    row.status = "published" if payload.decision == "approve" else "rejected"
    row.moderation_note = payload.note.strip() if payload.note else None
    row.reviewed_by_user_id = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    row.updated_at = row.reviewed_at
    db.commit()
    db.refresh(row)
    return listing_payload(row)

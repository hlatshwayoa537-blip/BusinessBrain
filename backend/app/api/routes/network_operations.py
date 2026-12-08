import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.routes.auth import get_current_user
from app.db import get_db
from app.models import (
    Business, NetworkBooking, NetworkDispute, NetworkListing, NetworkOrder,
    NetworkRequest, NetworkSupplierProfile, User,
)

router = APIRouter(prefix="/network/admin/operations", tags=["VEXION Network operations"])
 
def require_platform_admin(user: User) -> None:
    allowed = {value.strip() for value in os.getenv("NETWORK_PLATFORM_ADMIN_USER_IDS", "").split(",") if value.strip()}
    if not allowed or user.id not in allowed:
        raise HTTPException(status_code=403, detail="VEXION Network platform administrator access is not configured for this account.")

def count(db: Session, model, *criteria) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(*criteria)) or 0)

@router.get("/overview")
def operations_overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_platform_admin(user)
    suppliers = db.scalars(select(NetworkSupplierProfile).order_by(NetworkSupplierProfile.updated_at.desc()).limit(8)).all()
    listings = db.execute(
        select(NetworkListing, Business).join(Business, Business.id == NetworkListing.business_id)
        .where(NetworkListing.status == "pending_review")
        .order_by(NetworkListing.updated_at.asc()).limit(8)
    ).all()
    disputes = db.scalars(
        select(NetworkDispute).where(NetworkDispute.status.in_({"open", "under_review"}))
        .order_by(NetworkDispute.created_at.asc()).limit(8)
    ).all()
    recent_orders = db.scalars(select(NetworkOrder).order_by(NetworkOrder.created_at.desc()).limit(8)).all()
    recent_bookings = db.scalars(select(NetworkBooking).order_by(NetworkBooking.created_at.desc()).limit(8)).all()
    return {
        "counts": {
            "businesses": count(db, Business),
            "supplier_profiles": count(db, NetworkSupplierProfile),
            "suppliers_pending": count(db, NetworkSupplierProfile, NetworkSupplierProfile.verification_status == "pending_review"),
            "suppliers_verified": count(db, NetworkSupplierProfile, NetworkSupplierProfile.verification_status == "verified"),
            "listings_pending": count(db, NetworkListing, NetworkListing.status == "pending_review"),
            "listings_published": count(db, NetworkListing, NetworkListing.status == "published"),
            "requests_open": count(db, NetworkRequest, NetworkRequest.status == "open"),
            "orders_active": count(db, NetworkOrder, NetworkOrder.status.in_({"placed", "dispatched", "delivered"})),
            "bookings_active": count(db, NetworkBooking, NetworkBooking.status.in_({"pending_confirmation", "confirmed", "completed_by_supplier"})),
            "disputes_open": count(db, NetworkDispute, NetworkDispute.status.in_({"open", "under_review"})),
        },
        "supplier_reviews": [{
            "id": row.id, "business_id": row.business_id,
            "business_name": (db.get(Business, row.business_id).name if db.get(Business, row.business_id) else None),
            "legal_name": row.legal_name, "verification_status": row.verification_status,
            "submitted_at": row.submitted_at, "reviewed_at": row.reviewed_at,
        } for row in suppliers if row.verification_status == "pending_review"],
        "listing_reviews": [{
            "id": row.id, "business_id": row.business_id, "business_name": business.name,
            "title": row.title, "listing_type": row.listing_type, "category": row.category,
            "created_at": row.created_at, "updated_at": row.updated_at,
        } for row, business in listings],
        "open_disputes": [{
            "id": row.id, "order_id": row.order_id, "booking_id": row.booking_id,
            "reason": row.reason, "status": row.status, "description": row.description,
            "created_at": row.created_at,
        } for row in disputes],
        "recent_orders": [{
            "id": row.id, "reference": row.reference, "status": row.status,
            "currency": row.currency, "total_amount": str(row.total_amount),
            "created_at": row.created_at,
        } for row in recent_orders],
        "recent_bookings": [{
            "id": row.id, "reference": row.reference, "status": row.status,
            "currency": row.currency, "total_amount": str(row.total_amount),
            "scheduled_start_at": row.scheduled_start_at,
        } for row in recent_bookings],
        "payment_status": "waiting_for_provider_approval",
        "financial_note": "Commission assessments are calculations only. This dashboard does not represent collected payments, settled commission revenue or supplier payouts.",
    }

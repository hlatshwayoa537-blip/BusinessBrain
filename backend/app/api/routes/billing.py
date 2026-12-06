import hashlib
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.business_context import get_business_membership
from app.api.routes.auth import get_current_user
from app.db import get_db
from app.models import BusinessReferral, BusinessSubscription, BusinessPOSTerminal, Membership, POSConnection, POSTransaction, User
from app.core.config import settings

router = APIRouter(prefix="/billing", tags=["billing"])
STANDARD_PRICE = Decimal("800.00")
REFERRAL_PRICE = Decimal("500.00")


def current_business(user: User, db: Session) -> tuple[Membership, str]:
    membership = get_business_membership(user, db)
    if not membership:
        raise HTTPException(status_code=403, detail="A business workspace is required.")
    if membership.role not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="Only business owners or administrators can manage billing.")
    return membership, membership.business_id


class TerminalCreate(BaseModel):
    external_terminal_id: str = Field(min_length=1, max_length=180)
    display_name: str = Field(min_length=2, max_length=160)
    branch_name: str | None = Field(default=None, max_length=160)
    connection_id: str | None = Field(default=None, min_length=36, max_length=36)


class TerminalStatusUpdate(BaseModel):
    status: str = Field(pattern="^(active|inactive)$")


def terminal_payload(row: BusinessPOSTerminal) -> dict:
    return {
        "id": row.id,
        "external_terminal_id": row.external_terminal_id,
        "display_name": row.display_name,
        "branch_name": row.branch_name,
        "connection_id": row.connection_id,
        "source": "connected_pos_feed" if row.connection_id else "manual",
        "status": row.status,
        "created_at": row.created_at.isoformat(),
    }


def sync_discovered_terminals(db: Session, business_id: str) -> int:
    """Create billing terminal records from real POS transactions carrying a till identifier."""
    discovered = db.execute(
        select(
            POSTransaction.connection_id,
            POSTransaction.branch_name,
            POSTransaction.till_name,
        )
        .join(POSConnection, POSConnection.id == POSTransaction.connection_id)
        .where(
            POSTransaction.business_id == business_id,
            POSConnection.business_id == business_id,
            POSConnection.status != "disabled",
            POSTransaction.till_name.is_not(None),
            func.trim(POSTransaction.till_name) != "",
        )
        .distinct()
    ).all()
    created = 0
    for connection_id, branch_name, till_name in discovered:
        branch = (branch_name or "").strip() or None
        till = till_name.strip()
        # Stable per-connection + branch + till key. Till labels alone are not globally unique.
        identity = f"{connection_id}|{branch or ''}|{till}".casefold()
        external_id = "AUTO-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
        existing = db.scalar(
            select(BusinessPOSTerminal).where(
                BusinessPOSTerminal.business_id == business_id,
                BusinessPOSTerminal.external_terminal_id == external_id,
            )
        )
        if existing:
            # Discovery refreshes descriptive metadata but never overrides a manual status decision.
            if existing.connection_id == connection_id:
                existing.display_name = till[:160]
                existing.branch_name = branch[:160] if branch else None
            continue
        db.add(BusinessPOSTerminal(
            business_id=business_id,
            connection_id=connection_id,
            external_terminal_id=external_id,
            display_name=till[:160],
            branch_name=branch[:160] if branch else None,
            status="active",
        ))
        created += 1
    if created or discovered:
        db.flush()
    return created


@router.post("/terminals/discover")
def discover_pos_terminals(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Explicitly sync terminal records from POS transactions; never run this during a GET."""
    _, business_id = current_business(user, db)
    created = sync_discovered_terminals(db, business_id)
    db.commit()
    terminals = db.scalars(
        select(BusinessPOSTerminal)
        .where(BusinessPOSTerminal.business_id == business_id)
        .order_by(BusinessPOSTerminal.created_at.desc())
    ).all()
    return {
        "created": created,
        "total": len(terminals),
        "terminals": [terminal_payload(row) for row in terminals],
    }


@router.get("/me")
def billing_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    _, business_id = current_business(user, db)
    terminals = db.scalars(
        select(BusinessPOSTerminal).where(BusinessPOSTerminal.business_id == business_id).order_by(BusinessPOSTerminal.created_at.desc())
    ).all()
    active_count = sum(1 for terminal in terminals if terminal.status == "active")
    paid_referrals = db.scalar(
        select(func.count(BusinessReferral.id)).where(
            BusinessReferral.referrer_business_id == business_id,
            BusinessReferral.status == "payment_verified",
        )
    ) or 0
    discount_eligible = paid_referrals >= 5
    unit_price = REFERRAL_PRICE if discount_eligible else STANDARD_PRICE
    subscription = db.scalar(select(BusinessSubscription).where(BusinessSubscription.business_id == business_id))
    return {
        "currency": "ZAR",
        "subscription_status": subscription.status if subscription else "not_started",
        "payment_status": "paid" if subscription and subscription.status == "active" else ("pending" if subscription and subscription.status == "pending" else "cancelled" if subscription and subscription.status == "cancelled" else "failed" if subscription and subscription.status == "failed" else "not_configured"),
        "payment_provider": "eft" if subscription and subscription.payment_provider == "eft" else None,
        "active_pos_terminals": active_count,
        "inactive_pos_terminals": len(terminals) - active_count,
        "verified_direct_referrals": paid_referrals,
        "referral_discount_eligible": discount_eligible,
        "unit_price_per_pos_month": str(unit_price),
        "estimated_monthly_total": str((unit_price * active_count).quantize(Decimal("0.01"))),
        "standard_unit_price": str(STANDARD_PRICE),
        "referral_unit_price": str(REFERRAL_PRICE),
        "checkout_available": False,
        "eft_available": bool(
            settings.eft_bank_name and settings.eft_account_holder and settings.eft_account_number
            and settings.eft_account_type and settings.eft_branch_code
            and settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key
            and settings.clamav_host
        ),
        "subscription_price_out_of_sync": False,
        "subscription_update_available": False,
        "cancel_available": False,
        "terminals": [terminal_payload(row) for row in terminals],
        "notice": "EFT invoices are calculated per active POS terminal. Uploading proof does not activate a subscription; NexusAI must verify the cleared bank deposit first.",
    }


@router.post("/terminals", status_code=status.HTTP_201_CREATED)
def register_terminal(payload: TerminalCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    _, business_id = current_business(user, db)
    external_id = payload.external_terminal_id.strip()
    if payload.connection_id:
        connection = db.scalar(select(POSConnection).where(
            POSConnection.id == payload.connection_id,
            POSConnection.business_id == business_id,
        ))
        if not connection:
            raise HTTPException(status_code=404, detail="POS connection not found for this business.")
    row = BusinessPOSTerminal(
        business_id=business_id,
        connection_id=payload.connection_id,
        external_terminal_id=external_id,
        display_name=payload.display_name.strip(),
        branch_name=payload.branch_name.strip() if payload.branch_name else None,
        status="active",
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That POS terminal is already registered for this business.") from None
    db.refresh(row)
    return terminal_payload(row)


@router.patch("/terminals/{terminal_id}")
def update_terminal(terminal_id: str, payload: TerminalStatusUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    _, business_id = current_business(user, db)
    row = db.scalar(select(BusinessPOSTerminal).where(
        BusinessPOSTerminal.id == terminal_id,
        BusinessPOSTerminal.business_id == business_id,
    ))
    if not row:
        raise HTTPException(status_code=404, detail="POS terminal not found.")
    row.status = payload.status
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return terminal_payload(row)



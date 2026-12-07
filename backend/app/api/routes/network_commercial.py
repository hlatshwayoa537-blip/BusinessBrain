import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.business_context import get_business_membership
from app.api.routes.auth import get_current_user
from app.db import get_db
from app.models import (
    Business, Membership, NetworkBooking, NetworkCommissionAssessment,
    NetworkCommissionRule, NetworkDispute, NetworkDisputeMessage,
    NetworkListing, NetworkOrder, NetworkRequest, User,
)

router = APIRouter(prefix="/network", tags=["VEXION Network commercial controls"])
MANAGERS = {"owner", "admin", "manager"}
REASONS = {"quality", "quantity", "damaged_goods", "late_delivery", "non_delivery", "service_not_completed", "scope_disagreement", "payment", "other"}

def now():
    return datetime.now(timezone.utc)

def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def workspace(user: User, db: Session) -> Membership:
    membership = get_business_membership(user, db)
    if not membership or membership.role not in MANAGERS:
        raise HTTPException(status_code=403, detail="A business owner, admin or manager is required.")
    return membership

def finance_admin(user: User):
    allowed = {x.strip() for x in os.getenv("NETWORK_FINANCE_ADMIN_USER_IDS", "").split(",") if x.strip()}
    if not allowed or user.id not in allowed:
        raise HTTPException(status_code=403, detail="VEXION Network finance administrator access is not configured for this account.")

def _business_name(db: Session, business_id: str) -> str:
    row = db.get(Business, business_id)
    return row.name if row else "Business"

def _rule_payload(r: NetworkCommissionRule):
    return {"id":r.id,"listing_type":r.listing_type,"category":r.category,"rate_bps":r.rate_bps,"rate_percent":str(Decimal(r.rate_bps)/100),"currency":r.currency,"active":r.active,"effective_from":r.effective_from,"effective_until":r.effective_until,"created_at":r.created_at}

def _assessment_payload(a: NetworkCommissionAssessment, db: Session):
    return {"id":a.id,"order_id":a.order_id,"booking_id":a.booking_id,"transaction_type":"product" if a.order_id else "service","transaction_reference":(db.get(NetworkOrder,a.order_id).reference if a.order_id else db.get(NetworkBooking,a.booking_id).reference),"buyer_business_name":_business_name(db,a.buyer_business_id),"supplier_business_name":_business_name(db,a.supplier_business_id),"currency":a.currency,"gross_amount":str(a.gross_amount),"commission_rate_bps":a.commission_rate_bps,"commission_percent":str(Decimal(a.commission_rate_bps)/100) if a.commission_rate_bps is not None else None,"commission_amount":str(a.commission_amount) if a.commission_amount is not None else None,"supplier_net_amount":str(a.supplier_net_amount) if a.supplier_net_amount is not None else None,"status":a.status,"created_at":a.created_at}

def _dispute_payload(d: NetworkDispute, db: Session):
    transaction = db.get(NetworkOrder,d.order_id) if d.order_id else db.get(NetworkBooking,d.booking_id)
    return {"id":d.id,"reference":transaction.reference if transaction else None,"transaction_type":"product" if d.order_id else "service","order_id":d.order_id,"booking_id":d.booking_id,"buyer_business_id":d.buyer_business_id,"buyer_business_name":_business_name(db,d.buyer_business_id),"supplier_business_id":d.supplier_business_id,"supplier_business_name":_business_name(db,d.supplier_business_id),"raised_by_business_id":d.raised_by_business_id,"reason":d.reason,"description":d.description,"status":d.status,"resolution":d.resolution,"created_at":d.created_at,"updated_at":d.updated_at,"messages":[{"id":m.id,"business_name":_business_name(db,m.business_id),"message":m.message,"created_at":m.created_at} for m in db.scalars(select(NetworkDisputeMessage).where(NetworkDisputeMessage.dispute_id==d.id).order_by(NetworkDisputeMessage.created_at.asc())).all()]}

def create_assessment(db: Session, transaction_type: str, transaction):
    existing_query = select(NetworkCommissionAssessment).where(
        NetworkCommissionAssessment.order_id == transaction.id if transaction_type == "product"
        else NetworkCommissionAssessment.booking_id == transaction.id
    )
    existing = db.scalar(existing_query)
    if existing:
        return existing
    request = db.get(NetworkRequest, transaction.request_id)
    listing = db.get(NetworkListing, request.listing_id) if request else None
    current = now()
    rules = db.scalars(select(NetworkCommissionRule).where(
        NetworkCommissionRule.listing_type == transaction_type,
        NetworkCommissionRule.currency == transaction.currency,
        NetworkCommissionRule.active.is_(True),
        NetworkCommissionRule.effective_from <= current,
    ).order_by(NetworkCommissionRule.effective_from.desc())).all()
    applicable = [r for r in rules if r.effective_until is None or r.effective_until > current]
    exact = next((r for r in applicable if listing and r.category and r.category.casefold() == listing.category.casefold()), None)
    rule = exact or next((r for r in applicable if r.category is None), None)
    gross = Decimal(transaction.total_amount).quantize(Decimal("0.01"))
    open_dispute = db.scalar(select(NetworkDispute).where(
        NetworkDispute.order_id == transaction.id if transaction_type == "product" else NetworkDispute.booking_id == transaction.id,
        NetworkDispute.status.in_(["open", "under_review"]),
    ))
    if rule:
        commission = (gross * Decimal(rule.rate_bps) / Decimal(10000)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        supplier_net = gross - commission
        rate_bps = rule.rate_bps
        rule_id = rule.id
        assessment_status = "disputed" if open_dispute else "awaiting_payment_integration"
    else:
        commission = None
        supplier_net = None
        rate_bps = None
        rule_id = None
        assessment_status = "disputed" if open_dispute else "rate_not_configured"
    assessment = NetworkCommissionAssessment(
        order_id=transaction.id if transaction_type == "product" else None,
        booking_id=transaction.id if transaction_type == "service" else None,
        commission_rule_id=rule_id,
        buyer_business_id=transaction.buyer_business_id,
        supplier_business_id=transaction.supplier_business_id,
        currency=transaction.currency,
        gross_amount=gross,
        commission_rate_bps=rate_bps,
        commission_amount=commission,
        supplier_net_amount=supplier_net,
        status=assessment_status,
        created_at=current,
    )
    db.add(assessment)
    return assessment

class CommissionRuleCreate(BaseModel):
    listing_type: str = Field(pattern=r"^(product|service)$")
    category: str | None = Field(default=None,min_length=1,max_length=100)
    rate_bps: int = Field(ge=0,le=10000)
    currency: str = Field(default="ZAR",pattern=r"^[A-Z]{3}$")
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    @field_validator("category")
    @classmethod
    def normalise_category(cls,value):
        return value.strip() if value else None

class DisputeCreate(BaseModel):
    transaction_type: str = Field(pattern=r"^(product|service)$")
    transaction_id: str = Field(min_length=36,max_length=36)
    reason: str = Field(pattern=r"^(quality|quantity|damaged_goods|late_delivery|non_delivery|service_not_completed|scope_disagreement|payment|other)$")
    description: str = Field(min_length=20,max_length=5000)
    @field_validator("description")
    @classmethod
    def clean_description(cls,value): return value.strip()

class DisputeMessageCreate(BaseModel):
    message: str = Field(min_length=2,max_length=4000)
    @field_validator("message")
    @classmethod
    def clean_message(cls,value): return value.strip()

class DisputeResolve(BaseModel):
    resolution: str = Field(min_length=20,max_length=5000)
    @field_validator("resolution")
    @classmethod
    def clean_resolution(cls,value): return value.strip()

@router.post("/disputes",status_code=status.HTTP_201_CREATED)
def open_dispute(payload:DisputeCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=workspace(user,db)
    if payload.transaction_type=="product":
        t=db.scalar(select(NetworkOrder).where(NetworkOrder.id==payload.transaction_id).with_for_update())
    else:
        t=db.scalar(select(NetworkBooking).where(NetworkBooking.id==payload.transaction_id).with_for_update())
    if not t: raise HTTPException(status_code=404,detail="Marketplace transaction not found.")
    if m.business_id not in {t.buyer_business_id,t.supplier_business_id}: raise HTTPException(status_code=403,detail="Only the buyer or supplier can dispute this transaction.")
    if t.status not in ({"placed","dispatched","delivered","completed"} if payload.transaction_type=="product" else {"pending_confirmation","confirmed","completed_by_supplier","completed"}):
        raise HTTPException(status_code=409,detail="This transaction is not in a disputable state.")
    existing=db.scalar(select(NetworkDispute).where(NetworkDispute.order_id==t.id if payload.transaction_type=="product" else NetworkDispute.booking_id==t.id))
    if existing: raise HTTPException(status_code=409,detail="A dispute already exists for this transaction.")
    current=now()
    d=NetworkDispute(order_id=t.id if payload.transaction_type=="product" else None,booking_id=t.id if payload.transaction_type=="service" else None,buyer_business_id=t.buyer_business_id,supplier_business_id=t.supplier_business_id,raised_by_business_id=m.business_id,reason=payload.reason,description=payload.description,status="open",created_by_user_id=user.id,created_at=current,updated_at=current)
    db.add(d);db.flush()
    db.add(NetworkDisputeMessage(dispute_id=d.id,business_id=m.business_id,created_by_user_id=user.id,message=payload.description,created_at=current))
    assessment=db.scalar(select(NetworkCommissionAssessment).where(NetworkCommissionAssessment.order_id==t.id if payload.transaction_type=="product" else NetworkCommissionAssessment.booking_id==t.id))
    if assessment: assessment.status="disputed"
    db.commit();db.refresh(d)
    return _dispute_payload(d,db)

@router.get("/disputes/mine")
def list_my_disputes(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=workspace(user,db)
    rows=db.scalars(select(NetworkDispute).where((NetworkDispute.buyer_business_id==m.business_id)|(NetworkDispute.supplier_business_id==m.business_id)).order_by(NetworkDispute.created_at.desc()).limit(100)).all()
    return [_dispute_payload(d,db) for d in rows]

@router.post("/disputes/{dispute_id}/messages",status_code=status.HTTP_201_CREATED)
def add_dispute_message(dispute_id:str,payload:DisputeMessageCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=workspace(user,db);d=db.scalar(select(NetworkDispute).where(NetworkDispute.id==dispute_id).with_for_update())
    if not d: raise HTTPException(status_code=404,detail="Dispute not found.")
    if m.business_id not in {d.buyer_business_id,d.supplier_business_id}: raise HTTPException(status_code=403,detail="Only the transaction parties can access this dispute.")
    if d.status in {"resolved","closed"}: raise HTTPException(status_code=409,detail="This dispute is closed to new messages.")
    row=NetworkDisputeMessage(dispute_id=d.id,business_id=m.business_id,created_by_user_id=user.id,message=payload.message,created_at=now())
    db.add(row);d.status="under_review";d.updated_at=now();db.commit()
    return {"id":row.id,"message":row.message,"created_at":row.created_at}

@router.get("/admin/commission-rules")
def list_commission_rules(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    finance_admin(user)
    rows=db.scalars(select(NetworkCommissionRule).order_by(NetworkCommissionRule.created_at.desc()).limit(250)).all()
    return [_rule_payload(r) for r in rows]

@router.post("/admin/commission-rules",status_code=status.HTTP_201_CREATED)
def create_commission_rule(payload:CommissionRuleCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    finance_admin(user)
    start=aware(payload.effective_from) if payload.effective_from else now()
    end=aware(payload.effective_until) if payload.effective_until else None
    if end and end<=start: raise HTTPException(status_code=422,detail="The rule end must be later than its start.")
    row=NetworkCommissionRule(listing_type=payload.listing_type,category=payload.category,rate_bps=payload.rate_bps,currency=payload.currency,active=True,effective_from=start,effective_until=end,created_by_user_id=user.id,created_at=now())
    db.add(row);db.commit();db.refresh(row)
    return _rule_payload(row)

@router.post("/admin/commission-rules/{rule_id}/deactivate")
def deactivate_commission_rule(rule_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    finance_admin(user);r=db.scalar(select(NetworkCommissionRule).where(NetworkCommissionRule.id==rule_id).with_for_update())
    if not r: raise HTTPException(status_code=404,detail="Commission rule not found.")
    r.active=False;db.commit()
    return _rule_payload(r)

@router.get("/finance/assessments/mine")
def list_my_assessments(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=workspace(user,db)
    rows=db.scalars(select(NetworkCommissionAssessment).where((NetworkCommissionAssessment.buyer_business_id==m.business_id)|(NetworkCommissionAssessment.supplier_business_id==m.business_id)).order_by(NetworkCommissionAssessment.created_at.desc()).limit(100)).all()
    return [_assessment_payload(a,db) for a in rows]

@router.get("/admin/finance/assessments")
def admin_assessments(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    finance_admin(user)
    rows=db.scalars(select(NetworkCommissionAssessment).order_by(NetworkCommissionAssessment.created_at.desc()).limit(500)).all()
    return [_assessment_payload(a,db) for a in rows]

@router.get("/admin/disputes")
def admin_disputes(status_filter:str|None=Query(default=None,alias="status",pattern=r"^(open|under_review|resolved|closed)$"),db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    finance_admin(user);q=select(NetworkDispute)
    if status_filter:q=q.where(NetworkDispute.status==status_filter)
    rows=db.scalars(q.order_by(NetworkDispute.created_at.desc()).limit(250)).all()
    return [_dispute_payload(d,db) for d in rows]

@router.post("/admin/disputes/{dispute_id}/resolve")
def resolve_dispute(dispute_id:str,payload:DisputeResolve,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    finance_admin(user);d=db.scalar(select(NetworkDispute).where(NetworkDispute.id==dispute_id).with_for_update())
    if not d: raise HTTPException(status_code=404,detail="Dispute not found.")
    if d.status in {"resolved","closed"}: raise HTTPException(status_code=409,detail="This dispute has already been resolved.")
    d.status="resolved";d.resolution=payload.resolution;d.resolved_by_user_id=user.id;d.resolved_at=now();d.updated_at=now()
    assessment=db.scalar(select(NetworkCommissionAssessment).where(NetworkCommissionAssessment.order_id==d.order_id if d.order_id else NetworkCommissionAssessment.booking_id==d.booking_id))
    if assessment: assessment.status="awaiting_payment_integration" if assessment.commission_rate_bps is not None else "rate_not_configured"
    db.commit();db.refresh(d)
    return _dispute_payload(d,db)

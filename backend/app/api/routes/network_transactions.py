import secrets
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.business_context import get_business_membership
from app.api.routes.auth import get_current_user
from app.db import get_db
from app.models import Business, Membership, NetworkBooking, NetworkListing, NetworkOrder, NetworkQuote, NetworkRequest, NetworkSupplierProfile, User
from app.api.routes.network_commercial import create_assessment

router = APIRouter(prefix="/network", tags=["VEXION Network transactions"])
MANAGERS = {"owner", "admin", "manager"}
CENT = Decimal("0.01")

def _workspace(user: User, db: Session) -> Membership:
    membership = get_business_membership(user, db)
    if not membership or membership.role not in MANAGERS:
        raise HTTPException(status_code=403, detail="A business owner, admin or manager is required for marketplace transactions.")
    return membership

def _now() -> datetime:
    return datetime.now(timezone.utc)

def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def _business_name(db: Session, business_id: str) -> str:
    row = db.get(Business, business_id)
    return row.name if row else "Business"

def _request_payload(row: NetworkRequest, db: Session) -> dict:
    listing = db.get(NetworkListing, row.listing_id)
    return {"id":row.id,"reference":row.reference,"listing_id":row.listing_id,"listing_title":listing.title if listing else "Listing","request_type":row.request_type,"buyer_business_id":row.buyer_business_id,"buyer_business_name":_business_name(db,row.buyer_business_id),"supplier_business_id":row.supplier_business_id,"supplier_business_name":_business_name(db,row.supplier_business_id),"quantity":str(row.quantity),"description":row.description,"required_by":row.required_by,"fulfilment_location":row.fulfilment_location,"status":row.status,"created_at":row.created_at,"updated_at":row.updated_at}

def _quote_payload(row: NetworkQuote, db: Session) -> dict:
    return {"id":row.id,"request_id":row.request_id,"reference":row.reference,"buyer_business_id":row.buyer_business_id,"supplier_business_id":row.supplier_business_id,"supplier_business_name":_business_name(db,row.supplier_business_id),"currency":row.currency,"quantity":str(row.quantity),"unit_price":str(row.unit_price),"total_amount":str(row.total_amount),"notes":row.notes,"proposed_start_at":row.proposed_start_at,"valid_until":row.valid_until,"status":row.status,"response_note":row.response_note,"created_at":row.created_at}

def _order_payload(row: NetworkOrder, db: Session) -> dict:
    return {"id":row.id,"reference":row.reference,"request_id":row.request_id,"quote_id":row.quote_id,"buyer_business_id":row.buyer_business_id,"buyer_business_name":_business_name(db,row.buyer_business_id),"supplier_business_id":row.supplier_business_id,"supplier_business_name":_business_name(db,row.supplier_business_id),"currency":row.currency,"quantity":str(row.quantity),"total_amount":str(row.total_amount),"status":row.status,"dispatch_reference":row.dispatch_reference,"dispatched_at":row.dispatched_at,"delivered_at":row.delivered_at,"accepted_at":row.accepted_at,"created_at":row.created_at}

def _booking_payload(row: NetworkBooking, db: Session) -> dict:
    return {"id":row.id,"reference":row.reference,"request_id":row.request_id,"quote_id":row.quote_id,"buyer_business_id":row.buyer_business_id,"buyer_business_name":_business_name(db,row.buyer_business_id),"supplier_business_id":row.supplier_business_id,"supplier_business_name":_business_name(db,row.supplier_business_id),"currency":row.currency,"quantity":str(row.quantity),"total_amount":str(row.total_amount),"scheduled_start_at":row.scheduled_start_at,"status":row.status,"confirmed_at":row.confirmed_at,"completed_by_supplier_at":row.completed_by_supplier_at,"accepted_at":row.accepted_at,"created_at":row.created_at}

class RequestCreate(BaseModel):
    listing_id: str = Field(min_length=36,max_length=36)
    quantity: Decimal = Field(gt=0,max_digits=14,decimal_places=3)
    description: str = Field(min_length=10,max_length=4000)
    required_by: date | None = None
    fulfilment_location: str | None = Field(default=None,max_length=500)
    @field_validator("description")
    @classmethod
    def clean_description(cls,value:str)->str: return value.strip()

class QuoteCreate(BaseModel):
    unit_price: Decimal = Field(gt=0,max_digits=14,decimal_places=2)
    quantity: Decimal | None = Field(default=None,gt=0,max_digits=14,decimal_places=3)
    notes: str | None = Field(default=None,max_length=3000)
    valid_until: datetime
    proposed_start_at: datetime | None = None
    @field_validator("notes")
    @classmethod
    def clean_notes(cls,value:str|None)->str|None: return value.strip() if value else value

class QuoteDecision(BaseModel):
    decision: str = Field(pattern=r"^(accept|decline)$")
    note: str | None = Field(default=None,max_length=1000)

class DispatchInput(BaseModel):
    dispatch_reference: str = Field(min_length=2,max_length=120)

def _request_for_member(db:Session,request_id:str,business_id:str,lock:bool=False)->NetworkRequest:
    q=select(NetworkRequest).where(NetworkRequest.id==request_id, (NetworkRequest.buyer_business_id==business_id)|(NetworkRequest.supplier_business_id==business_id))
    if lock:q=q.with_for_update()
    row=db.scalar(q)
    if not row:raise HTTPException(status_code=404,detail="Marketplace request not found.")
    return row

@router.post("/requests",status_code=status.HTTP_201_CREATED)
def create_request(payload:RequestCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    membership=_workspace(user,db)
    listing=db.scalar(select(NetworkListing).where(NetworkListing.id==payload.listing_id,NetworkListing.status=="published"))
    if not listing:raise HTTPException(status_code=404,detail="Published marketplace listing not found.")
    profile=db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id==listing.business_id,NetworkSupplierProfile.verification_status=="verified"))
    if not profile:raise HTTPException(status_code=409,detail="This supplier is not currently verified.")
    if membership.business_id==listing.business_id:raise HTTPException(status_code=409,detail="You cannot request a quotation from your own business.")
    if listing.availability_status=="temporarily_unavailable":raise HTTPException(status_code=409,detail="This listing is temporarily unavailable.")
    if listing.listing_type=="product" and listing.minimum_quantity and payload.quantity<listing.minimum_quantity:raise HTTPException(status_code=422,detail=f"Minimum order quantity is {listing.minimum_quantity}.")
    if payload.required_by and payload.required_by<date.today():raise HTTPException(status_code=422,detail="Required-by date cannot be in the past.")
    if listing.listing_type=="service" and not payload.fulfilment_location:raise HTTPException(status_code=422,detail="Provide the location where the service is required.")
    now=_now()
    row=NetworkRequest(listing_id=listing.id,buyer_business_id=membership.business_id,supplier_business_id=listing.business_id,request_type=listing.listing_type,reference="VXR-"+secrets.token_hex(5).upper(),quantity=payload.quantity,description=payload.description.strip(),required_by=payload.required_by,fulfilment_location=payload.fulfilment_location.strip() if payload.fulfilment_location else None,status="open",created_by_user_id=user.id,created_at=now,updated_at=now)
    db.add(row);db.commit();db.refresh(row)
    return _request_payload(row,db)

@router.get("/requests/mine")
def list_my_requests(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db)
    rows=db.scalars(select(NetworkRequest).where(NetworkRequest.buyer_business_id==m.business_id).order_by(NetworkRequest.created_at.desc()).limit(100)).all()
    return [_request_payload(r,db) for r in rows]

@router.get("/requests/inbox")
def list_supplier_requests(status_filter:str|None=Query(default=None,alias="status",pattern=r"^(open|awarded|cancelled|closed)$"),db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);q=select(NetworkRequest).where(NetworkRequest.supplier_business_id==m.business_id)
    if status_filter:q=q.where(NetworkRequest.status==status_filter)
    return [_request_payload(r,db) for r in db.scalars(q.order_by(NetworkRequest.created_at.desc()).limit(100)).all()]

@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkRequest).where(NetworkRequest.id==request_id,NetworkRequest.buyer_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Marketplace request not found.")
    if r.status!="open":raise HTTPException(status_code=409,detail="Only open requests can be cancelled.")
    r.status="cancelled";r.updated_at=_now();db.commit()
    return _request_payload(r,db)

@router.post("/requests/{request_id}/quotes",status_code=status.HTTP_201_CREATED)
def create_quote(request_id:str,payload:QuoteCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkRequest).where(NetworkRequest.id==request_id,NetworkRequest.supplier_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Marketplace request not found.")
    if r.status!="open":raise HTTPException(status_code=409,detail="This request is no longer open for quotations.")
    listing=db.get(NetworkListing,r.listing_id);profile=db.scalar(select(NetworkSupplierProfile).where(NetworkSupplierProfile.business_id==m.business_id,NetworkSupplierProfile.verification_status=="verified"))
    if not listing or listing.status!="published" or not profile:raise HTTPException(status_code=409,detail="The listing and supplier must remain published and verified.")
    valid=_aware(payload.valid_until)
    if valid<=_now():raise HTTPException(status_code=422,detail="Quotation expiry must be in the future.")
    qty=payload.quantity or r.quantity
    if qty!=r.quantity:raise HTTPException(status_code=422,detail="Quotation quantity must match the buyer's request.")
    if r.request_type=="service":
        if not payload.proposed_start_at or _aware(payload.proposed_start_at)<=_now():raise HTTPException(status_code=422,detail="A future proposed service date and time are required.")
        start=_aware(payload.proposed_start_at)
    else:
        if payload.proposed_start_at:raise HTTPException(status_code=422,detail="Product quotations do not accept a service appointment time.")
        start=None
    total=(qty*payload.unit_price).quantize(CENT,rounding=ROUND_HALF_UP)
    row=NetworkQuote(request_id=r.id,buyer_business_id=r.buyer_business_id,supplier_business_id=m.business_id,reference="VXQ-"+secrets.token_hex(5).upper(),currency=listing.currency,quantity=qty,unit_price=payload.unit_price,total_amount=total,notes=payload.notes,proposed_start_at=start,valid_until=valid,status="sent",created_by_user_id=user.id)
    db.add(row);db.commit();db.refresh(row)
    return _quote_payload(row,db)

@router.get("/requests/{request_id}/quotes")
def list_request_quotes(request_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=_request_for_member(db,request_id,m.business_id)
    return [_quote_payload(q,db) for q in db.scalars(select(NetworkQuote).where(NetworkQuote.request_id==r.id).order_by(NetworkQuote.created_at.desc()).limit(100)).all()]

@router.post("/quotes/{quote_id}/decision")
def decide_quote(quote_id:str,payload:QuoteDecision,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);q=db.scalar(select(NetworkQuote).where(NetworkQuote.id==quote_id).with_for_update())
    if not q:raise HTTPException(status_code=404,detail="Quotation not found.")
    if q.buyer_business_id!=m.business_id:raise HTTPException(status_code=403,detail="Only the requesting business can decide on this quotation.")
    r=db.scalar(select(NetworkRequest).where(NetworkRequest.id==q.request_id).with_for_update())
    if not r or r.status!="open" or q.status!="sent":raise HTTPException(status_code=409,detail="This request or quotation is no longer available.")
    if _aware(q.valid_until)<=_now():
        q.status="expired";db.commit();raise HTTPException(status_code=410,detail="This quotation has expired.")
    q.status="accepted" if payload.decision=="accept" else "declined";q.response_note=payload.note.strip() if payload.note else None;q.responded_by_user_id=user.id;q.responded_at=_now()
    result=None
    if payload.decision=="accept":
        r.status="awarded";r.updated_at=_now()
        siblings=db.scalars(select(NetworkQuote).where(NetworkQuote.request_id==r.id,NetworkQuote.id!=q.id,NetworkQuote.status=="sent").with_for_update()).all()
        for s in siblings:s.status="declined";s.response_note="Another quotation was accepted.";s.responded_by_user_id=user.id;s.responded_at=_now()
        if r.request_type=="product":
            result=NetworkOrder(request_id=r.id,quote_id=q.id,buyer_business_id=q.buyer_business_id,supplier_business_id=q.supplier_business_id,reference="VXO-"+secrets.token_hex(5).upper(),currency=q.currency,quantity=q.quantity,total_amount=q.total_amount,status="placed")
        else:
            result=NetworkBooking(request_id=r.id,quote_id=q.id,buyer_business_id=q.buyer_business_id,supplier_business_id=q.supplier_business_id,reference="VXB-"+secrets.token_hex(5).upper(),currency=q.currency,quantity=q.quantity,total_amount=q.total_amount,scheduled_start_at=q.proposed_start_at,status="pending_confirmation")
        db.add(result)
        db.flush()
        create_assessment(db, "product" if isinstance(result, NetworkOrder) else "service", result)
    db.commit();db.refresh(q)
    response={"quote":_quote_payload(q,db),"transaction":None}
    if result:
        db.refresh(result);response["transaction"]=_order_payload(result,db) if isinstance(result,NetworkOrder) else _booking_payload(result,db)
    return response

@router.get("/orders/mine")
def list_my_orders(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);rows=db.scalars(select(NetworkOrder).where((NetworkOrder.buyer_business_id==m.business_id)|(NetworkOrder.supplier_business_id==m.business_id)).order_by(NetworkOrder.created_at.desc()).limit(100)).all()
    return [_order_payload(r,db)|{"my_role":"buyer" if r.buyer_business_id==m.business_id else "supplier"} for r in rows]

@router.post("/orders/{order_id}/dispatch")
def dispatch_order(order_id:str,payload:DispatchInput,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkOrder).where(NetworkOrder.id==order_id,NetworkOrder.supplier_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Product order not found.")
    if r.status!="placed":raise HTTPException(status_code=409,detail="Only newly placed orders can be dispatched.")
    r.dispatch_reference=payload.dispatch_reference.strip();r.status="dispatched";r.dispatched_at=_now();r.updated_at=_now();db.commit()
    return _order_payload(r,db)

@router.post("/orders/{order_id}/confirm-delivery")
def confirm_order_delivery(order_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkOrder).where(NetworkOrder.id==order_id,NetworkOrder.buyer_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Product order not found.")
    if r.status!="dispatched":raise HTTPException(status_code=409,detail="Only dispatched orders can be marked delivered.")
    r.status="delivered";r.delivered_at=_now();r.updated_at=_now();db.commit()
    return _order_payload(r,db)

@router.post("/orders/{order_id}/accept")
def accept_order(order_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkOrder).where(NetworkOrder.id==order_id,NetworkOrder.buyer_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Product order not found.")
    if r.status!="delivered":raise HTTPException(status_code=409,detail="Confirm delivery before accepting the order.")
    r.status="completed";r.accepted_at=_now();r.updated_at=_now();db.commit()
    return _order_payload(r,db)

@router.get("/bookings/mine")
def list_my_bookings(db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);rows=db.scalars(select(NetworkBooking).where((NetworkBooking.buyer_business_id==m.business_id)|(NetworkBooking.supplier_business_id==m.business_id)).order_by(NetworkBooking.created_at.desc()).limit(100)).all()
    return [_booking_payload(r,db)|{"my_role":"buyer" if r.buyer_business_id==m.business_id else "supplier"} for r in rows]

@router.post("/bookings/{booking_id}/confirm")
def confirm_booking(booking_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkBooking).where(NetworkBooking.id==booking_id,NetworkBooking.supplier_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Service booking not found.")
    if r.status!="pending_confirmation":raise HTTPException(status_code=409,detail="Only pending service bookings can be confirmed.")
    r.status="confirmed";r.confirmed_at=_now();r.updated_at=_now();db.commit()
    return _booking_payload(r,db)

@router.post("/bookings/{booking_id}/complete")
def complete_booking(booking_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkBooking).where(NetworkBooking.id==booking_id,NetworkBooking.supplier_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Service booking not found.")
    if r.status!="confirmed":raise HTTPException(status_code=409,detail="Only confirmed service bookings can be marked complete.")
    r.status="completed_by_supplier";r.completed_by_supplier_at=_now();r.updated_at=_now();db.commit()
    return _booking_payload(r,db)

@router.post("/bookings/{booking_id}/accept")
def accept_booking(booking_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    m=_workspace(user,db);r=db.scalar(select(NetworkBooking).where(NetworkBooking.id==booking_id,NetworkBooking.buyer_business_id==m.business_id).with_for_update())
    if not r:raise HTTPException(status_code=404,detail="Service booking not found.")
    if r.status!="completed_by_supplier":raise HTTPException(status_code=409,detail="The supplier must mark the service complete before acceptance.")
    r.status="completed";r.accepted_at=_now();r.updated_at=_now();db.commit()
    return _booking_payload(r,db)

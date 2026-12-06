import json
import logging
import re
import uuid
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.business_context import get_business_membership
from app.api.routes.auth import get_current_user
from app.core.config import settings
from app.db import get_db
from app.models import (
    BusinessReferral, BusinessSubscription, BusinessPOSTerminal, EFTPaymentSubmission,
    EFTSettlement, Membership, PlatformBillingAuditEvent, PlatformBillingInvoice, User,
)
from app.services.private_storage import (
    delete_object, object_head, presigned_download, presigned_upload,
    promote_clean_object, scan_object_with_clamav, validate_object_content,
)

router = APIRouter(prefix="/billing/eft", tags=["EFT platform billing"])
logger = logging.getLogger(__name__)
MAX_PROOF_BYTES = 10 * 1024 * 1024
ALLOWED_PROOF_TYPES = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
}


class ProofUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=180)
    content_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(gt=0, le=MAX_PROOF_BYTES)
    customer_bank_reference: str = Field(min_length=3, max_length=100)


class SettlementApprovalRequest(BaseModel):
    bank_deposit_reference: str = Field(min_length=3, max_length=100)
    cleared_on: date
    amount_received: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    note: str | None = Field(default=None, max_length=1000)


class SubmissionRejectionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


def _business_membership(user: User, db: Session) -> Membership:
    membership = get_business_membership(user, db)
    if not membership or membership.role not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="Only a business owner or administrator can manage subscription billing.")
    return membership


def _platform_billing_admin(user: User) -> None:
    allowed = settings.platform_billing_admin_user_id_set
    if not allowed:
        raise HTTPException(status_code=503, detail="Platform billing administration is not configured.")
    if user.id not in allowed:
        raise HTTPException(status_code=403, detail="Authorised NexusAI billing operator access is required.")


def _audit(db: Session, actor: User, event_type: str, *, business_id=None, invoice_id=None, submission_id=None, details=None) -> None:
    db.add(PlatformBillingAuditEvent(
        business_id=business_id, invoice_id=invoice_id, submission_id=submission_id,
        actor_user_id=actor.id, event_type=event_type,
        details_json=json.dumps(details or {}, sort_keys=True, default=str),
    ))


def _invoice_payload(row: PlatformBillingInvoice) -> dict:
    return {
        "id": row.id, "invoice_reference": row.invoice_reference,
        "billing_period": row.billing_period, "period_start": row.period_start,
        "period_end": row.period_end, "due_date": row.due_date,
        "currency": row.currency, "terminal_count": row.terminal_count,
        "unit_price": f"{Decimal(row.unit_price):.2f}",
        "total_amount": f"{Decimal(row.total_amount):.2f}",
        "referral_discount_applied": row.referral_discount_applied,
        "status": row.status, "created_at": row.created_at,
    }


def _submission_payload(row: EFTPaymentSubmission) -> dict:
    return {
        "id": row.id, "invoice_id": row.invoice_id,
        "customer_bank_reference": row.customer_bank_reference,
        "proof_filename": row.proof_filename, "proof_content_type": row.proof_content_type,
        "proof_size_bytes": row.proof_size_bytes, "status": row.status,
        "review_note": row.review_note, "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
    }


def _bank_details() -> dict:
    if not all([settings.s3_bucket, settings.s3_access_key_id, settings.s3_secret_access_key, settings.clamav_host]):
        raise HTTPException(status_code=503, detail="Private proof storage and malware scanning are not configured by NexusAI.")
    fields = {
        "bank_name": settings.eft_bank_name.strip(),
        "account_holder": settings.eft_account_holder.strip(),
        "account_number": settings.eft_account_number.strip(),
        "account_type": settings.eft_account_type.strip(),
        "branch_code": settings.eft_branch_code.strip(),
    }
    if not all(fields.values()):
        raise HTTPException(status_code=503, detail="EFT bank instructions have not yet been configured by NexusAI.")
    return fields


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def issue_invoice(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    membership = _business_membership(user, db)
    business_id = membership.business_id
    now_local = datetime.now(ZoneInfo("Africa/Johannesburg"))
    today = now_local.date()
    period = today.strftime("%Y-%m")
    existing = db.scalar(select(PlatformBillingInvoice).where(
        PlatformBillingInvoice.business_id == business_id,
        PlatformBillingInvoice.billing_period == period,
    ))
    if existing:
        return _invoice_payload(existing)

    terminals = db.scalars(select(BusinessPOSTerminal).where(
        BusinessPOSTerminal.business_id == business_id,
        BusinessPOSTerminal.status == "active",
    )).all()
    terminal_count = len(terminals)
    if terminal_count < 1:
        raise HTTPException(status_code=409, detail="Register or discover at least one active POS terminal before requesting an invoice.")
    _bank_details()

    referral_count = db.scalar(select(func.count(BusinessReferral.id)).where(
        BusinessReferral.referrer_business_id == business_id,
        BusinessReferral.status == "payment_verified",
    )) or 0
    discounted = referral_count >= 5
    unit_price = Decimal("500.00") if discounted else Decimal("800.00")
    total = (unit_price * terminal_count).quantize(Decimal("0.01"))
    last_day = monthrange(today.year, today.month)[1]
    invoice = PlatformBillingInvoice(
        business_id=business_id,
        invoice_reference=f"{settings.eft_payment_reference_prefix.strip().upper() or 'VEX'}-{today.strftime('%Y%m')}-{uuid.uuid4().hex[:8].upper()}",
        billing_period=period,
        period_start=today.replace(day=1),
        period_end=today.replace(day=last_day),
        due_date=today + timedelta(days=max(1, settings.eft_invoice_due_days)),
        currency="ZAR", terminal_count=terminal_count,
        unit_price=unit_price, total_amount=total,
        referral_discount_applied=discounted, status="issued",
        issued_by_user_id=user.id,
    )
    db.add(invoice)
    _audit(db, user, "invoice_issued", business_id=business_id, details={
        "billing_period": period, "terminal_count": terminal_count,
        "unit_price": str(unit_price), "total_amount": str(total),
    })
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(PlatformBillingInvoice).where(
            PlatformBillingInvoice.business_id == business_id,
            PlatformBillingInvoice.billing_period == period,
        ))
        if existing:
            return _invoice_payload(existing)
        raise HTTPException(status_code=409, detail="Invoice could not be issued; please retry.") from None
    db.refresh(invoice)
    return _invoice_payload(invoice)


@router.get("/invoices")
def list_invoices(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    membership = _business_membership(user, db)
    rows = db.scalars(select(PlatformBillingInvoice).where(
        PlatformBillingInvoice.business_id == membership.business_id,
    ).order_by(PlatformBillingInvoice.created_at.desc()).limit(100)).all()
    result = []
    for invoice in rows:
        submission = db.scalar(select(EFTPaymentSubmission).where(
            EFTPaymentSubmission.invoice_id == invoice.id,
            EFTPaymentSubmission.business_id == membership.business_id,
        ).order_by(EFTPaymentSubmission.created_at.desc()).limit(1))
        result.append({
            **_invoice_payload(invoice),
            "payment_submission": _submission_payload(submission) if submission else None,
        })
    return result


@router.get("/invoices/{invoice_id}/instructions")
def payment_instructions(invoice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    membership = _business_membership(user, db)
    invoice = db.scalar(select(PlatformBillingInvoice).where(
        PlatformBillingInvoice.id == invoice_id,
        PlatformBillingInvoice.business_id == membership.business_id,
    ))
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if invoice.status != "issued":
        raise HTTPException(status_code=409, detail="This invoice is not awaiting payment.")
    _audit(db, user, "eft_instructions_viewed", business_id=invoice.business_id, invoice_id=invoice.id)
    db.commit()
    return {
        **_bank_details(),
        "payment_reference": invoice.invoice_reference,
        "amount": f"{Decimal(invoice.total_amount):.2f}",
        "currency": invoice.currency,
        "invoice_reference": invoice.invoice_reference,
        "due_date": invoice.due_date,
    }


@router.post("/invoices/{invoice_id}/proof-upload", status_code=status.HTTP_201_CREATED)
def create_proof_upload(
    invoice_id: str, payload: ProofUploadRequest,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    membership = _business_membership(user, db)
    invoice = db.scalar(select(PlatformBillingInvoice).where(
        PlatformBillingInvoice.id == invoice_id,
        PlatformBillingInvoice.business_id == membership.business_id,
    ))
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if invoice.status != "issued":
        raise HTTPException(status_code=409, detail="Only an unpaid invoice can receive proof of payment.")
    filename = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(payload.filename.replace("\\", "/")).name).strip(" .")
    extension = Path(filename).suffix.lower()
    if not filename or extension not in ALLOWED_PROOF_TYPES or payload.content_type not in ALLOWED_PROOF_TYPES[extension]:
        raise HTTPException(status_code=415, detail="Upload a valid PDF, PNG or JPG proof of payment.")
    existing = db.scalar(select(EFTPaymentSubmission).where(
        EFTPaymentSubmission.invoice_id == invoice.id,
        EFTPaymentSubmission.status.in_({"upload_pending", "submitted"}),
    ))
    if existing:
        raise HTTPException(status_code=409, detail="A proof submission already exists for this invoice.")
    submission_id = str(uuid.uuid4())
    key = f"quarantine/billing/{membership.business_id}/{invoice.id}/{submission_id}"
    upload = presigned_upload(key, payload.content_type, MAX_PROOF_BYTES)
    row = EFTPaymentSubmission(
        id=submission_id, invoice_id=invoice.id, business_id=membership.business_id,
        submitted_by_user_id=user.id, customer_bank_reference=payload.customer_bank_reference.strip(),
        proof_storage_key=key, proof_filename=filename, proof_content_type=payload.content_type,
        proof_size_bytes=payload.size_bytes, status="upload_pending",
    )
    db.add(row)
    _audit(db, user, "eft_proof_upload_started", business_id=invoice.business_id,
           invoice_id=invoice.id, submission_id=row.id, details={"filename": filename, "size_bytes": payload.size_bytes})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A proof submission already exists for this invoice.") from None
    return {"submission_id": row.id, "upload_url": upload["url"], "method": "POST",
            "fields": upload["fields"], "expires_in": 300}


@router.post("/proof-submissions/{submission_id}/complete")
def complete_proof_upload(
    submission_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    membership = _business_membership(user, db)
    row = db.scalar(select(EFTPaymentSubmission).where(
        EFTPaymentSubmission.id == submission_id,
        EFTPaymentSubmission.business_id == membership.business_id,
    ))
    if not row:
        raise HTTPException(status_code=404, detail="Payment submission not found.")
    if row.submitted_by_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the uploader can complete this proof upload.")
    if row.status == "submitted":
        return _submission_payload(row)
    if row.status != "upload_pending":
        raise HTTPException(status_code=409, detail="This proof upload cannot be completed.")
    head = object_head(row.proof_storage_key)
    if int(head.get("ContentLength", 0)) != row.proof_size_bytes or head.get("ContentType") != row.proof_content_type:
        row.status = "rejected"
        row.review_note = "Uploaded file metadata did not match the declared file."
        _audit(db, user, "eft_proof_rejected", business_id=row.business_id, invoice_id=row.invoice_id,
               submission_id=row.id, details={"reason": "metadata_mismatch"})
        db.commit()
        delete_object(row.proof_storage_key)
        raise HTTPException(status_code=422, detail="Uploaded file size or content type does not match the request.")
    try:
        validate_object_content(row.proof_storage_key, Path(row.proof_filename).suffix.lower())
        scan_object_with_clamav(row.proof_storage_key)
    except HTTPException as exc:
        if exc.status_code in {413, 422}:
            row.status = "rejected"
            row.review_note = "Proof failed file validation or malware scanning."
            _audit(db, user, "eft_proof_rejected", business_id=row.business_id, invoice_id=row.invoice_id,
                   submission_id=row.id, details={"reason": "validation_or_scan_failed"})
            db.commit()
            delete_object(row.proof_storage_key)
        raise
    final_key = f"billing/{row.business_id}/{row.invoice_id}/{row.id}"
    promote_clean_object(row.proof_storage_key, final_key)
    promoted = object_head(final_key)
    if int(promoted.get("ContentLength", 0)) != row.proof_size_bytes or promoted.get("ContentType") != row.proof_content_type:
        row.status = "rejected"
        row.review_note = "Private storage verification failed after scanning."
        _audit(db, user, "eft_proof_rejected", business_id=row.business_id, invoice_id=row.invoice_id,
               submission_id=row.id, details={"reason": "promoted_metadata_mismatch"})
        db.commit()
        delete_object(final_key)
        raise HTTPException(status_code=503, detail="The scanned proof could not be verified in private storage.")
    row.proof_storage_key = final_key
    row.status = "submitted"
    _audit(db, user, "eft_proof_submitted", business_id=row.business_id,
           invoice_id=row.invoice_id, submission_id=row.id)
    db.commit()
    db.refresh(row)
    return _submission_payload(row)


@router.get("/admin/submissions")
def admin_list_submissions(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    _platform_billing_admin(user)
    rows = db.scalars(select(EFTPaymentSubmission).where(
        EFTPaymentSubmission.status == "submitted",
    ).order_by(EFTPaymentSubmission.created_at.asc()).limit(200)).all()
    return [_submission_payload(row) for row in rows]


@router.post("/admin/submissions/{submission_id}/proof-download")
def admin_download_proof(
    submission_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    _platform_billing_admin(user)
    row = db.get(EFTPaymentSubmission, submission_id)
    if not row or row.status not in {"submitted", "approved", "rejected"}:
        raise HTTPException(status_code=404, detail="Payment proof not found.")
    return {"download_url": presigned_download(row.proof_storage_key, row.proof_filename, row.proof_content_type),
            "expires_in": 60}


@router.post("/admin/submissions/{submission_id}/reject")
def admin_reject_submission(
    submission_id: str, payload: SubmissionRejectionRequest,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    _platform_billing_admin(user)
    row = db.scalar(select(EFTPaymentSubmission).where(
        EFTPaymentSubmission.id == submission_id,
    ).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Payment submission not found.")
    if row.status != "submitted":
        raise HTTPException(status_code=409, detail="Only a submitted proof can be rejected.")
    if db.scalar(select(Membership.id).where(
        Membership.business_id == row.business_id, Membership.user_id == user.id,
    ).limit(1)):
        raise HTTPException(status_code=403, detail="A billing operator who belongs to this business cannot review its payment.")
    row.status = "rejected"
    row.review_note = payload.reason.strip()
    row.reviewed_by_user_id = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    _audit(db, user, "eft_proof_rejected_by_operator", business_id=row.business_id,
           invoice_id=row.invoice_id, submission_id=row.id, details={"reason": row.review_note})
    db.commit()
    db.refresh(row)
    return _submission_payload(row)


@router.post("/admin/submissions/{submission_id}/approve")
def admin_approve_settlement(
    submission_id: str, payload: SettlementApprovalRequest,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    _platform_billing_admin(user)
    if not payload.bank_deposit_reference.strip():
        raise HTTPException(status_code=422, detail="A cleared bank deposit reference is required.")
    row = db.scalar(select(EFTPaymentSubmission).where(
        EFTPaymentSubmission.id == submission_id,
    ).with_for_update())
    if not row:
        raise HTTPException(status_code=404, detail="Payment submission not found.")
    if row.status != "submitted":
        raise HTTPException(status_code=409, detail="Only a submitted proof can be settled.")
    if db.scalar(select(Membership.id).where(
        Membership.business_id == row.business_id, Membership.user_id == user.id,
    ).limit(1)):
        raise HTTPException(status_code=403, detail="A billing operator who belongs to this business cannot approve its payment.")
    invoice = db.scalar(select(PlatformBillingInvoice).where(
        PlatformBillingInvoice.id == row.invoice_id,
        PlatformBillingInvoice.business_id == row.business_id,
    ).with_for_update())
    if not invoice or invoice.status != "issued":
        raise HTTPException(status_code=409, detail="The invoice is no longer awaiting settlement.")
    if payload.amount_received.quantize(Decimal("0.01")) != Decimal(invoice.total_amount).quantize(Decimal("0.01")):
        raise HTTPException(status_code=422, detail="The cleared deposit amount must exactly match the invoice total.")
    if payload.cleared_on > date.today():
        raise HTTPException(status_code=422, detail="The cleared date cannot be in the future.")
    settlement = EFTSettlement(
        invoice_id=invoice.id, submission_id=row.id, business_id=row.business_id,
        amount=payload.amount_received.quantize(Decimal("0.01")), currency=invoice.currency,
        bank_deposit_reference=payload.bank_deposit_reference.strip(),
        cleared_on=payload.cleared_on, verified_by_user_id=user.id,
    )
    db.add(settlement)
    invoice.status = "paid"
    row.status = "approved"
    row.reviewed_by_user_id = user.id
    row.reviewed_at = datetime.now(timezone.utc)
    row.review_note = payload.note.strip() if payload.note else "Cleared bank deposit verified by NexusAI."
    subscription = db.scalar(select(BusinessSubscription).where(
        BusinessSubscription.business_id == invoice.business_id,
    ).with_for_update())
    if not subscription:
        subscription = BusinessSubscription(business_id=invoice.business_id)
        db.add(subscription)
        db.flush()
    subscription.status = "active"
    subscription.currency = "ZAR"
    subscription.unit_price = invoice.unit_price
    subscription.discounted_unit_price = Decimal("500.00")
    subscription.active_pos_count = invoice.terminal_count
    subscription.referral_discount_applied = invoice.referral_discount_applied
    subscription.payment_provider = "eft"
    subscription.provider_customer_reference = None
    subscription.provider_subscription_reference = None
    referral = db.scalar(select(BusinessReferral).where(
        BusinessReferral.referred_business_id == invoice.business_id,
    ))
    if referral and referral.status in {"pending_payment", "cancelled"}:
        referral.status = "payment_verified"
    _audit(db, user, "eft_settlement_verified", business_id=invoice.business_id,
           invoice_id=invoice.id, submission_id=row.id, details={
               "amount": str(payload.amount_received), "bank_deposit_reference": payload.bank_deposit_reference,
               "cleared_on": payload.cleared_on.isoformat(), "subscription_activated": True,
           })
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This invoice or bank deposit has already been settled.") from None
    return {"status": "paid", "invoice_reference": invoice.invoice_reference,
            "subscription_status": "active", "settled_amount": f"{Decimal(invoice.total_amount):.2f}"}

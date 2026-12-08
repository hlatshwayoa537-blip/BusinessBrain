"""Stitch GraphQL primitives. Live use remains disabled until marketplace approval and settlement configuration."""

import base64
import hashlib
import hmac
import os
import time
from typing import Any

import httpx

TOKEN_URL = "https://secure.stitch.money/connect/token"
GRAPHQL_URL = "https://api.stitch.money/graphql"

CREATE_PAYMENT_REQUEST = """
mutation CreateVexionPaymentRequest(
  $amount: MoneyInput!,
  $payerReference: String!,
  $beneficiaryReference: String!,
  $externalReference: String!,
  $externalMerchantId: String,
  $expireAt: Date,
  $payerInformation: PayerInformationInput
) {
  clientPaymentInitiationRequestCreate(input: {
    amount: $amount,
    payerReference: $payerReference,
    beneficiaryReference: $beneficiaryReference,
    externalReference: $externalReference,
    externalMerchantId: $externalMerchantId,
    expireAt: $expireAt,
    payerInformation: $payerInformation
  }) {
    paymentInitiationRequest { id url }
  }
}
"""


class StitchConfigurationError(RuntimeError):
    pass


class StitchAPIError(RuntimeError):
    pass


def marketplace_is_enabled() -> bool:
    return (
        os.getenv("STITCH_MARKETPLACE_ENABLED", "").strip().lower() == "true"
        and os.getenv("STITCH_MARKETPLACE_APPROVED", "").strip().lower() == "true"
        and bool(os.getenv("STITCH_CLIENT_ID"))
        and bool(os.getenv("STITCH_CLIENT_SECRET"))
        and bool(os.getenv("STITCH_WEBHOOK_SECRET"))
        and os.getenv("STITCH_SETTLEMENT_MODEL", "").strip() in {"platform_float", "supplier_merchant"}
    )


def _require_enabled() -> None:
    if not marketplace_is_enabled():
        raise StitchConfigurationError(
            "Stitch marketplace payments are disabled until provider approval, credentials, webhook verification and settlement model are configured."
        )


def get_client_token(scopes: tuple[str, ...], timeout: float = 15.0) -> str:
    _require_enabled()
    client_id = os.environ["STITCH_CLIENT_ID"]
    client_secret = os.environ["STITCH_CLIENT_SECRET"]
    response = httpx.post(
        TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "scope": " ".join(scopes),
            "audience": TOKEN_URL,
            "client_secret": client_secret,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=timeout,
    )
    if response.is_error:
        raise StitchAPIError(f"Stitch token request failed with HTTP {response.status_code}.")
    try:
        payload = response.json()
        token = payload["access_token"]
    except (ValueError, KeyError, TypeError) as exc:
        raise StitchAPIError("Stitch token response did not contain an access token.") from exc
    if not isinstance(token, str) or not token:
        raise StitchAPIError("Stitch returned an invalid access token.")
    return token


def create_payment_request(
    *,
    amount: str,
    currency: str,
    payer_reference: str,
    beneficiary_reference: str,
    external_reference: str,
    payer_id: str,
    external_merchant_id: str | None = None,
    expires_at: str | None = None,
    timeout: float = 20.0,
) -> dict[str, str]:
    """Create a hosted Stitch payment request; callers must persist references before redirecting."""
    _require_enabled()
    if currency != "ZAR":
        raise StitchConfigurationError("VEXION Network currently supports ZAR marketplace payments only.")
    if len(payer_reference) > 12 or len(beneficiary_reference) > 20:
        raise ValueError("Stitch payer and beneficiary references exceed the documented length limits.")
    if external_merchant_id and len(external_merchant_id) > 64:
        raise ValueError("Stitch external merchant ID exceeds 64 characters.")

    token = get_client_token(("client_paymentrequest",))
    variables: dict[str, Any] = {
        "amount": {"quantity": amount, "currency": currency},
        "payerReference": payer_reference,
        "beneficiaryReference": beneficiary_reference,
        "externalReference": external_reference,
        "externalMerchantId": external_merchant_id,
        "expireAt": expires_at,
        "payerInformation": {"payerId": payer_id},
    }
    response = httpx.post(
        GRAPHQL_URL,
        json={"query": CREATE_PAYMENT_REQUEST, "variables": variables},
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=timeout,
    )
    if response.is_error:
        raise StitchAPIError(f"Stitch payment request failed with HTTP {response.status_code}.")
    try:
        payload = response.json()
        if payload.get("errors"):
            raise StitchAPIError("Stitch rejected the payment request.")
        request = payload["data"]["clientPaymentInitiationRequestCreate"]["paymentInitiationRequest"]
        payment_id, checkout_url = request["id"], request["url"]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise StitchAPIError("Stitch returned an unexpected payment request response.") from exc
    if not isinstance(payment_id, str) or not isinstance(checkout_url, str):
        raise StitchAPIError("Stitch returned invalid payment request identifiers.")
    return {"provider_payment_id": payment_id, "checkout_url": checkout_url}


def verify_svix_signature(
    *,
    raw_body: bytes,
    svix_id: str | None,
    svix_timestamp: str | None,
    svix_signature: str | None,
    secret: str | None = None,
    tolerance_seconds: int = 300,
    now_seconds: int | None = None,
) -> bool:
    """Verify Stitch's Svix webhook signature against the exact, unchanged request body."""
    signing_secret = secret if secret is not None else os.getenv("STITCH_WEBHOOK_SECRET", "")
    if not (svix_id and svix_timestamp and svix_signature and signing_secret.startswith("whsec_")):
        return False
    try:
        timestamp = int(svix_timestamp)
        key = base64.b64decode(signing_secret.split("_", 1)[1], validate=True)
    except (ValueError, TypeError):
        return False
    current = int(time.time()) if now_seconds is None else now_seconds
    if abs(current - timestamp) > tolerance_seconds:
        return False
    signed_content = svix_id.encode() + b"." + svix_timestamp.encode() + b"." + raw_body
    expected = base64.b64encode(hmac.new(key, signed_content, hashlib.sha256).digest()).decode()
    for item in svix_signature.split():
        version, separator, candidate = item.partition(",")
        if separator and version == "v1" and hmac.compare_digest(expected, candidate):
            return True
    return False

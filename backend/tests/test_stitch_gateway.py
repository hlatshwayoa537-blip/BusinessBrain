import base64
import hashlib
import hmac

import pytest

from app.services.stitch_gateway import (
    StitchConfigurationError,
    marketplace_is_enabled,
    verify_svix_signature,
    _require_enabled,
)


def _signed_headers(body: bytes, secret_bytes: bytes, timestamp: int, event_id: str = "evt_test_001"):
    secret = "whsec_" + base64.b64encode(secret_bytes).decode()
    signed = event_id.encode() + b"." + str(timestamp).encode() + b"." + body
    signature = base64.b64encode(hmac.new(secret_bytes, signed, hashlib.sha256).digest()).decode()
    return secret, event_id, str(timestamp), "v1," + signature


def test_stitch_marketplace_fails_closed_without_explicit_approval(monkeypatch):
    monkeypatch.delenv("STITCH_MARKETPLACE_ENABLED", raising=False)
    monkeypatch.setenv("STITCH_MARKETPLACE_APPROVED", "true")
    monkeypatch.setenv("STITCH_CLIENT_ID", "test-client")
    monkeypatch.setenv("STITCH_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("STITCH_WEBHOOK_SECRET", "whsec_dGVzdA==")
    monkeypatch.setenv("STITCH_SETTLEMENT_MODEL", "platform_float")
    assert marketplace_is_enabled() is False
    with pytest.raises(StitchConfigurationError):
        _require_enabled()


def test_stitch_marketplace_requires_approved_settlement_model(monkeypatch):
    for key, value in {
        "STITCH_MARKETPLACE_ENABLED": "true",
        "STITCH_MARKETPLACE_APPROVED": "true",
        "STITCH_CLIENT_ID": "test-client",
        "STITCH_CLIENT_SECRET": "test-secret",
        "STITCH_WEBHOOK_SECRET": "whsec_dGVzdA==",
        "STITCH_SETTLEMENT_MODEL": "unknown",
    }.items():
        monkeypatch.setenv(key, value)
    assert marketplace_is_enabled() is False


def test_svix_signature_verifies_exact_raw_body():
    body = b'{"type":"payment","data":{"externalReference":"VEX-123"}}'
    secret, event_id, timestamp, signature = _signed_headers(body, b"test-signing-key", 1_800_000_000)
    assert verify_svix_signature(
        raw_body=body, svix_id=event_id, svix_timestamp=timestamp,
        svix_signature=signature, secret=secret,
        now_seconds=1_800_000_000,
    )


def test_svix_signature_rejects_tampered_body():
    body = b'{"type":"payment","data":{"externalReference":"VEX-123"}}'
    secret, event_id, timestamp, signature = _signed_headers(body, b"test-signing-key", 1_800_000_000)
    assert not verify_svix_signature(
        raw_body=body + b" ", svix_id=event_id, svix_timestamp=timestamp,
        svix_signature=signature, secret=secret,
        now_seconds=1_800_000_000,
    )


def test_svix_signature_rejects_stale_timestamp():
    body = b'{"type":"payment"}'
    secret, event_id, timestamp, signature = _signed_headers(body, b"test-signing-key", 1_800_000_000)
    assert not verify_svix_signature(
        raw_body=body, svix_id=event_id, svix_timestamp=timestamp,
        svix_signature=signature, secret=secret,
        now_seconds=1_800_000_600,
    )


def test_svix_signature_accepts_rotating_v1_signatures():
    body = b'{"type":"payment"}'
    secret, event_id, timestamp, signature = _signed_headers(body, b"test-signing-key", 1_800_000_000)
    combined = "v2,invalid " + signature
    assert verify_svix_signature(
        raw_body=body, svix_id=event_id, svix_timestamp=timestamp,
        svix_signature=combined, secret=secret,
        now_seconds=1_800_000_000,
    )

import io
import struct

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.services import private_storage


class FakeBody:
    def __init__(self, data: bytes):
        self._body = io.BytesIO(data)
        self.closed = False

    def read(self, size=-1):
        return self._body.read(size)

    def close(self):
        self.closed = True


class FakeS3:
    def __init__(self, data: bytes):
        self.body = FakeBody(data)

    def get_object(self, **_kwargs):
        return {"Body": self.body}


class FakeSocket:
    def __init__(self, response: bytes):
        self.response = io.BytesIO(response)
        self.sent = bytearray()
        self.timeout = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def settimeout(self, value):
        self.timeout = value

    def sendall(self, value):
        self.sent.extend(value)

    def recv(self, size):
        return self.response.read(size)


def configure_scanner(monkeypatch, data: bytes, response: bytes):
    fake_s3 = FakeS3(data)
    fake_socket = FakeSocket(response)
    monkeypatch.setattr(private_storage, "s3_client", lambda: fake_s3)
    monkeypatch.setattr(private_storage.socket, "create_connection", lambda *_args, **_kwargs: fake_socket)
    monkeypatch.setattr(settings, "clamav_host", "clamav.test.internal")
    monkeypatch.setattr(settings, "clamav_port", 3310)
    monkeypatch.setattr(settings, "clamav_timeout_seconds", 5)
    return fake_s3, fake_socket


def test_clamav_instream_accepts_only_explicit_clean_verdict(monkeypatch):
    data = b"verified-payment-proof-bytes"
    fake_s3, fake_socket = configure_scanner(monkeypatch, data, b"stream: OK" + bytes([10]))

    private_storage.scan_object_with_clamav("quarantine/test-proof")

    expected = b"zINSTREAM" + bytes([0]) + struct.pack("!I", len(data)) + data + struct.pack("!I", 0)
    assert bytes(fake_socket.sent) == expected
    assert fake_socket.timeout == 5
    assert fake_s3.body.closed is True


def test_clamav_instream_rejects_eicar_signature(monkeypatch):
    # EICAR is a harmless industry-standard antivirus test signature, not malware.
    eicar = b"X5O!P%@AP[4" + bytes([92]) + b"PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    fake_s3, fake_socket = configure_scanner(monkeypatch, eicar, b"stream: Eicar-Signature FOUND" + bytes([10]))

    with pytest.raises(HTTPException) as error:
        private_storage.scan_object_with_clamav("quarantine/eicar-test")

    assert error.value.status_code == 422
    assert bytes(fake_socket.sent).startswith(b"zINSTREAM" + bytes([0]))
    assert fake_s3.body.closed is True


def test_clamav_instream_fails_closed_on_truncated_verdict(monkeypatch):
    fake_s3, _fake_socket = configure_scanner(monkeypatch, b"file", b"stream: O")

    with pytest.raises(HTTPException) as error:
        private_storage.scan_object_with_clamav("quarantine/truncated")

    assert error.value.status_code == 503
    assert fake_s3.body.closed is True


def test_clamav_instream_fails_closed_when_scanner_is_unreachable(monkeypatch):
    monkeypatch.setattr(private_storage, "s3_client", lambda: FakeS3(b"file"))

    def unavailable(*_args, **_kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(private_storage.socket, "create_connection", unavailable)
    monkeypatch.setattr(settings, "clamav_host", "clamav.test.internal")

    with pytest.raises(HTTPException) as error:
        private_storage.scan_object_with_clamav("quarantine/unreachable")

    assert error.value.status_code == 503

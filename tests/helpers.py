"""Test helpers for generating synthetic in-memory PDFs and auth headers."""

from __future__ import annotations

import io
import time

import jwt
from apps.application_registry.authentication import compute_request_signature
from django.conf import settings
from pypdf import PdfWriter


def build_minimal_text_pdf(lines: list[str]) -> bytes:
    """Create a valid single-page PDF with embedded searchable text (zero external binaries)."""
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines]
    text_cmds = ["BT", "/F1 12 Tf", "72 720 Td"]
    for idx, line in enumerate(escaped):
        if idx > 0:
            text_cmds.append("0 -18 Td")
        text_cmds.append(f"({line}) Tj")
    text_cmds.append("ET")
    stream = "\n".join(text_cmds).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        ),
        (
            b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
        ),
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode("latin-1")
    buf.write(trailer)
    return buf.getvalue()


def build_multi_page_text_pdf(pages_lines: list[list[str]]) -> bytes:
    """Create a valid multi-page PDF with embedded searchable text per page."""
    writer = PdfWriter()
    for lines in pages_lines:
        single = build_minimal_text_pdf(lines)
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(single))
        writer.add_page(reader.pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def build_encrypted_pdf(lines: list[str], password: str = "secret123") -> bytes:
    """Create a password-protected PDF for security validation tests."""
    raw = build_minimal_text_pdf(lines)
    writer = PdfWriter(clone_from=io.BytesIO(raw))
    writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def build_auth_headers(
    *,
    app_code: str,
    secret: str,
    method: str,
    path: str,
    body_bytes: bytes = b"",
    actor_id: str = "user-1",
    actor_role: str = "FRONT_DESK",
    timestamp: int | None = None,
) -> dict[str, str]:
    """Generate valid Bearer JWT + HMAC-SHA256 headers for Django APIClient."""
    now = int(time.time()) if timestamp is None else timestamp
    token = jwt.encode(
        {
            "sub": app_code,
            "iss": settings.AICDIS_JWT_ISSUER,
            "aud": settings.AICDIS_JWT_AUDIENCE,
            "iat": now,
            "exp": now + 300,
            "actor_id": actor_id,
            "actor_role": actor_role,
        },
        secret,
        algorithm="HS256",
    )
    sig = compute_request_signature(
        secret=secret,
        method=method,
        path=path,
        timestamp=str(now),
        body_bytes=body_bytes,
    )
    return {
        "HTTP_AUTHORIZATION": f"Bearer {token}",
        "HTTP_X_APP_ID": app_code,
        "HTTP_X_TIMESTAMP": str(now),
        "HTTP_X_SIGNATURE": sig,
    }

"""File integrity, magic-byte MIME, size, and encrypted-PDF validation."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError

ALLOWED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/tiff",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
)


class DocumentValidationError(Exception):
    """Raised when an uploaded file fails security or format integrity checks."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ValidatedFileInfo:
    sha256: str
    detected_mime: str
    size_bytes: int
    page_count: int


def detect_mime_from_bytes(data: bytes) -> str:
    """Detect actual file type from magic bytes rather than trusting filename extension."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    if data.startswith(b"PK\x03\x04"):
        # Check for DOCX ZIP structure
        if b"word/" in data[:4096] or b"[Content_Types].xml" in data[:4096]:
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return "application/octet-stream"


def validate_document_bytes(
    data: bytes,
    *,
    max_bytes: int,
    max_pdf_pages: int = 200,
    expected_sha256: str | None = None,
) -> ValidatedFileInfo:
    """Validate checksum, size, magic-byte MIME type, encryption, and page count."""
    if not data:
        raise DocumentValidationError("EMPTY_FILE", "Uploaded document is empty.")
    if len(data) > max_bytes:
        raise DocumentValidationError(
            "FILE_TOO_LARGE", f"File exceeds maximum allowed size ({max_bytes} bytes)."
        )

    actual_sha256 = hashlib.sha256(data).hexdigest()
    if expected_sha256 and actual_sha256.lower() != expected_sha256.lower():
        raise DocumentValidationError(
            "CHECKSUM_MISMATCH", "File SHA-256 checksum does not match registered checksum."
        )

    detected_mime = detect_mime_from_bytes(data)
    if detected_mime not in ALLOWED_MIME_TYPES:
        raise DocumentValidationError(
            "UNSUPPORTED_FILE_TYPE",
            f"Detected file type '{detected_mime}' is not supported.",
        )

    page_count = 1
    if detected_mime == "application/pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise DocumentValidationError(
                    "PASSWORD_PROTECTED_PDF",
                    "Document is password-protected. Please upload an unlocked copy.",
                )
            page_count = len(reader.pages)
        except DocumentValidationError:
            raise
        except (PdfReadError, Exception) as exc:
            raise DocumentValidationError(
                "CORRUPT_PDF", "Unable to read PDF structure; file may be corrupted."
            ) from exc

        if page_count == 0:
            raise DocumentValidationError("EMPTY_PDF", "PDF contains zero pages.")
        if page_count > max_pdf_pages:
            raise DocumentValidationError(
                "TOO_MANY_PAGES",
                f"PDF has {page_count} pages, exceeding limit of {max_pdf_pages}.",
            )
    elif detected_mime in {"image/jpeg", "image/png", "image/tiff"}:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img2:
                page_count = getattr(img2, "n_frames", 1)
        except Exception as exc:
            raise DocumentValidationError(
                "CORRUPT_IMAGE", "Unable to decode image file."
            ) from exc

    return ValidatedFileInfo(
        sha256=actual_sha256,
        detected_mime=detected_mime,
        size_bytes=len(data),
        page_count=page_count,
    )

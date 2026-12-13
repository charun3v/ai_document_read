"""Pluggable OCR fallback for scanned PDF pages and uploaded images."""

from __future__ import annotations

import io
import shutil
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageOps, ImageStat


@dataclass
class OCRPageResult:
    text: str
    word_boxes: list[dict[str, Any]]
    engine_used: str
    status: str  # COMPLETED | SKIPPED_BLANK | ENGINE_UNAVAILABLE


def preprocess_image_for_ocr(image_bytes: bytes) -> tuple[Image.Image, bool, float, list[str]]:
    """Apply EXIF orientation fix, grayscale conversion, autocontrast, and blank check."""
    methods: list[str] = []
    with Image.open(io.BytesIO(image_bytes)) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img)
        if oriented is not raw_img:
            methods.append("exif_transpose")
        gray = oriented.convert("L")
        methods.append("grayscale")
        enhanced = ImageOps.autocontrast(gray, cutoff=1)
        methods.append("autocontrast")
        stat = ImageStat.Stat(enhanced)
        stddev = float(stat.stddev[0]) if stat.stddev else 0.0
        is_blank = stddev < 4.0
        quality = round(min(1.0, stddev / 45.0), 3)
        return enhanced.copy(), is_blank, quality, methods


def run_ocr_on_image_bytes(image_bytes: bytes) -> OCRPageResult:
    """Run local OCR using installed engine (pytesseract if available); never invent text."""
    pil_img, is_blank, _, _ = preprocess_image_for_ocr(image_bytes)
    if is_blank:
        return OCRPageResult(text="", word_boxes=[], engine_used="none", status="SKIPPED_BLANK")

    # Optional pytesseract + tesseract binary if installed on host
    if shutil.which("tesseract"):
        try:
            import pytesseract  # type: ignore[import-untyped]

            data = pytesseract.image_to_data(pil_img, output_type=pytesseract.Output.DICT)
            w_img, h_img = pil_img.size
            words: list[str] = []
            boxes: list[dict[str, Any]] = []
            for i, word in enumerate(data.get("text", [])):
                cleaned = str(word).strip()
                if not cleaned:
                    continue
                x = float(data["left"][i])
                y = float(data["top"][i])
                bw = float(data["width"][i])
                bh = float(data["height"][i])
                words.append(cleaned)
                boxes.append(
                    {
                        "text": cleaned,
                        "bbox": [
                            round((x / w_img) * 1000.0, 1),
                            round((y / h_img) * 1000.0, 1),
                            round(((x + bw) / w_img) * 1000.0, 1),
                            round(((y + bh) / h_img) * 1000.0, 1),
                        ],
                    }
                )
            return OCRPageResult(
                text=" ".join(words),
                word_boxes=boxes,
                engine_used="tesseract",
                status="COMPLETED",
            )
        except Exception as exc:
            return OCRPageResult(
                text="",
                word_boxes=[],
                engine_used=f"tesseract_error:{type(exc).__name__}",
                status="ENGINE_UNAVAILABLE",
            )

    return OCRPageResult(
        text="",
        word_boxes=[],
        engine_used="unavailable",
        status="ENGINE_UNAVAILABLE",
    )

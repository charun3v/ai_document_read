"""Deterministic embedded PDF text + coordinate extraction and page rendering."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageStat


@dataclass
class ExtractedPagePayload:
    page_number: int
    has_embedded_text: bool
    extracted_text: str
    word_boxes: list[dict[str, Any]]
    width_px: int
    height_px: int
    is_blank: bool
    quality_score: float
    rendered_png_bytes: bytes


def _is_image_blank(img: Image.Image) -> tuple[bool, float]:
    """Estimate blankness and contrast quality from grayscale pixel variance."""
    gray = img.convert("L")
    stat = ImageStat.Stat(gray)
    stddev = float(stat.stddev[0]) if stat.stddev else 0.0
    is_blank = stddev < 4.0
    quality = min(1.0, stddev / 45.0)
    return is_blank, round(quality, 3)


def extract_pdf_pages(
    pdf_bytes: bytes, *, render_scale: float = 2.0
) -> list[ExtractedPagePayload]:
    """Extract embedded text, normalized 0..1000 word bboxes, and rendered PNGs for a PDF."""
    results: list[ExtractedPagePayload] = []
    pdf_doc = pdfium.PdfDocument(pdf_bytes)
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as plumber_pdf:
            for idx, plumber_page in enumerate(plumber_pdf.pages):
                page_num = idx + 1
                page_width = float(plumber_page.width or 1.0)
                page_height = float(plumber_page.height or 1.0)

                text = (plumber_page.extract_text() or "").strip()
                raw_words = plumber_page.extract_words() or []
                word_boxes: list[dict[str, Any]] = []
                for w in raw_words:
                    x0 = max(0.0, min(1000.0, (float(w["x0"]) / page_width) * 1000.0))
                    y0 = max(0.0, min(1000.0, (float(w["top"]) / page_height) * 1000.0))
                    x1 = max(x0, min(1000.0, (float(w["x1"]) / page_width) * 1000.0))
                    y1 = max(y0, min(1000.0, (float(w["bottom"]) / page_height) * 1000.0))
                    word_boxes.append(
                        {
                            "text": str(w.get("text", "")),
                            "bbox": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
                        }
                    )

                pdfium_page = pdf_doc[idx]
                bitmap = pdfium_page.render(scale=render_scale)
                pil_img = bitmap.to_pil()
                width_px, height_px = pil_img.size
                is_blank, quality_score = _is_image_blank(pil_img)

                png_buf = io.BytesIO()
                pil_img.save(png_buf, format="PNG")
                results.append(
                    ExtractedPagePayload(
                        page_number=page_num,
                        has_embedded_text=bool(text),
                        extracted_text=text,
                        word_boxes=word_boxes,
                        width_px=width_px,
                        height_px=height_px,
                        is_blank=is_blank and not bool(text),
                        quality_score=quality_score,
                        rendered_png_bytes=png_buf.getvalue(),
                    )
                )
    finally:
        pdf_doc.close()

    return results

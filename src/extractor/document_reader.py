"""Multi-format document reader supporting text files, PDFs, and images via OCR."""

from dataclasses import dataclass, field
from functools import lru_cache
import io
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}
TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".log"}


class DocumentReadError(ValueError):
    """Raised when an uploaded document cannot be decoded or read."""


@dataclass(slots=True)
class DocumentContent:
    """Extracted plain text plus metadata about how the document was read."""

    text: str
    source_type: str
    warnings: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def get_ocr_engine() -> Any:
    """Load RapidOCR once and reuse it across requests and reruns."""
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _ocr_results_to_lines(ocr_results: list[Any] | None) -> str:
    """Reconstruct top-to-bottom, left-to-right text lines from RapidOCR detections."""
    if not ocr_results:
        return ""

    entries: list[tuple[float, float, float, str]] = []
    for item in ocr_results:
        box, text, _score = item
        xs = [float(pt[0]) for pt in box]
        ys = [float(pt[1]) for pt in box]
        y_center = sum(ys) / len(ys)
        x_left = min(xs)
        height = max(ys) - min(ys)
        cleaned = str(text).strip()
        if cleaned:
            entries.append((y_center, x_left, height, cleaned))

    if not entries:
        return ""

    entries.sort(key=lambda item: (item[0], item[1]))
    heights = [entry[2] for entry in entries if entry[2] > 0]
    avg_height = sum(heights) / len(heights) if heights else 20.0
    line_tolerance = max(10.0, avg_height * 0.55)

    grouped_lines: list[list[tuple[float, float, str]]] = []
    for y_center, x_left, _height, text in entries:
        if not grouped_lines:
            grouped_lines.append([(y_center, x_left, text)])
            continue

        last_group = grouped_lines[-1]
        group_y = sum(item[0] for item in last_group) / len(last_group)
        if abs(y_center - group_y) <= line_tolerance:
            last_group.append((y_center, x_left, text))
        else:
            grouped_lines.append([(y_center, x_left, text)])

    rendered_lines: list[str] = []
    for group in grouped_lines:
        group.sort(key=lambda item: item[1])
        rendered_lines.append(" ".join(item[2] for item in group))

    return "\n".join(rendered_lines)


def _ocr_pil_image(image: Image.Image) -> str:
    """Run offline OCR on a PIL Image and return reconstructed text lines."""
    rgb_image = image.convert("RGB")
    ocr_engine = get_ocr_engine()
    results, _elapsed = ocr_engine(np.array(rgb_image))
    return _ocr_results_to_lines(results)


def _read_pdf_bytes(raw_bytes: bytes) -> DocumentContent:
    """Extract embedded text from a PDF, falling back to OCR for scanned pages."""
    warnings: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise DocumentReadError(f"Could not read PDF file: {exc}") from exc

    page_texts: list[str] = []
    for page in reader.pages:
        extracted = (page.extract_text() or "").strip()
        if extracted:
            page_texts.append(extracted)

    if page_texts:
        return DocumentContent(
            text="\n\n".join(page_texts),
            source_type="pdf_text",
            warnings=warnings,
        )

    # Scanned / image-only PDF fallback: render pages via pypdfium2 and run OCR.
    import pypdfium2 as pdfium

    try:
        pdf_doc = pdfium.PdfDocument(raw_bytes)
    except Exception as exc:
        raise DocumentReadError(f"Could not render PDF pages for OCR: {exc}") from exc

    ocr_pages: list[str] = []
    try:
        for page_index in range(len(pdf_doc)):
            page = pdf_doc[page_index]
            bitmap = page.render(scale=2.0)
            pil_image = bitmap.to_pil()
            page_text = _ocr_pil_image(pil_image)
            if page_text.strip():
                ocr_pages.append(page_text)
    finally:
        pdf_doc.close()

    if not ocr_pages:
        raise DocumentReadError("No readable text found in PDF (text extraction and OCR both empty).")

    warnings.append("PDF had no selectable text; extracted text using offline OCR.")
    return DocumentContent(
        text="\n\n".join(ocr_pages),
        source_type="pdf_ocr",
        warnings=warnings,
    )


def _read_image_bytes(raw_bytes: bytes) -> DocumentContent:
    """Decode an image file and extract text using offline OCR."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            text = _ocr_pil_image(img)
    except UnidentifiedImageError as exc:
        raise DocumentReadError("Uploaded file is not a valid image.") from exc

    if not text.strip():
        raise DocumentReadError("No text could be detected in the uploaded image.")

    return DocumentContent(
        text=text,
        source_type="image_ocr",
        warnings=["Text extracted from image using offline OCR; verify values if needed."],
    )


def read_document_bytes(raw_bytes: bytes, filename: str | None = None) -> DocumentContent:
    """Read raw bytes from a text file, PDF, or image into plain text."""
    if not raw_bytes:
        raise DocumentReadError("Uploaded file is empty.")

    ext = Path(filename or "").suffix.lower()

    if ext == ".pdf" or raw_bytes.startswith(b"%PDF"):
        return _read_pdf_bytes(raw_bytes)

    if ext in IMAGE_EXTENSIONS:
        return _read_image_bytes(raw_bytes)

    # Try decoding as UTF-8 text first when extension is text or unknown.
    if ext in TEXT_EXTENSIONS or not ext:
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentReadError("Uploaded file must be UTF-8 encoded text.") from exc
        if not text.strip():
            raise DocumentReadError("Uploaded file is empty.")
        return DocumentContent(text=text, source_type="text")

    # Last chance: maybe it's an image with an unusual extension.
    try:
        return _read_image_bytes(raw_bytes)
    except DocumentReadError:
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentReadError(
                f"Unsupported file format '{ext}'. Please upload TXT, PDF, PNG, JPG, or WEBP."
            ) from exc
        if not text.strip():
            raise DocumentReadError("Uploaded file is empty.")
        return DocumentContent(text=text, source_type="text")

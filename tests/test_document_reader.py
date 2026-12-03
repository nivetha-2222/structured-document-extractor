"""Tests for multi-format document reading (TXT, PNG via OCR, and PDF via pypdf/OCR)."""

from pathlib import Path

import pytest

from extractor.document_reader import DocumentReadError, read_document_bytes
from extractor.parser import extract_invoice

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


def test_read_text_document() -> None:
    raw = (SAMPLES_DIR / "invoice_01.txt").read_bytes()
    doc = read_document_bytes(raw, filename="invoice_01.txt")

    assert doc.source_type == "text"
    assert "INV-2026-0042" in doc.text
    assert doc.warnings == []


def test_read_png_invoice_with_ocr_and_extract() -> None:
    raw = (SAMPLES_DIR / "invoice_03.png").read_bytes()
    doc = read_document_bytes(raw, filename="invoice_03.png")

    assert doc.source_type == "image_ocr"
    assert "INV-2026-0042" in doc.text

    result = extract_invoice(doc.text, extra_warnings=doc.warnings)
    assert result.is_valid is True
    assert result.data is not None
    assert result.data.invoice_number == "INV-2026-0042"
    assert result.data.total == 679.81


def test_read_scanned_pdf_invoice_falls_back_to_ocr() -> None:
    raw = (SAMPLES_DIR / "invoice_04.pdf").read_bytes()
    doc = read_document_bytes(raw, filename="invoice_04.pdf")

    assert doc.source_type == "pdf_ocr"
    assert "INV-2026-0042" in doc.text
    assert any("OCR" in warning for warning in doc.warnings)


def test_rejects_empty_and_corrupt_files() -> None:
    with pytest.raises(DocumentReadError, match="empty"):
        read_document_bytes(b"", filename="empty.txt")

    with pytest.raises(DocumentReadError, match="valid image"):
        read_document_bytes(b"not-an-image", filename="broken.png")

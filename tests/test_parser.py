"""Step 5: Pytest unit tests for the step-by-step invoice text extractor."""

import pytest

from extractor.parser import extract_invoice, parse_date, parse_is_paid, parse_money


@pytest.mark.parametrize(
    ("raw", "expected_date", "has_warning"),
    [
        ("2026-11-15", "2026-11-15", False),
        ("11/20/2026", "2026-11-20", False),
        (None, None, False),
        ("TBD", None, True),
        ("2026-99-99", None, True),
    ],
)
def test_parse_date(raw: str | None, expected_date: str | None, has_warning: bool) -> None:
    value, warning = parse_date(raw, "issue_date")
    assert value == expected_date
    assert (warning is not None) is has_warning


@pytest.mark.parametrize(
    ("raw", "expected_amount", "has_warning"),
    [
        ("$249.50", 249.5, False),
        ("$1,200.00", 1200.0, False),
        ("628.00", 628.0, False),
        (None, None, False),
        ("N/A", None, True),
    ],
)
def test_parse_money(raw: str | None, expected_amount: float | None, has_warning: bool) -> None:
    value, warning = parse_money(raw, "total")
    assert value == expected_amount
    assert (warning is not None) is has_warning


@pytest.mark.parametrize(
    ("raw", "expected_paid", "has_warning"),
    [
        ("PAID", True, False),
        ("paid", True, False),
        ("UNPAID", False, False),
        ("OPEN", False, False),
        (None, False, True),
        ("UNKNOWN", False, True),
    ],
)
def test_parse_is_paid(raw: str | None, expected_paid: bool, has_warning: bool) -> None:
    value, warning = parse_is_paid(raw)
    assert value is expected_paid
    assert (warning is not None) is has_warning


def test_extract_clean_invoice(sample_invoice_01_text: str) -> None:
    result = extract_invoice(sample_invoice_01_text)

    assert result.is_valid is True
    assert result.data is not None
    assert result.data.invoice_number == "INV-2026-0042"
    assert str(result.data.issue_date) == "2026-11-15"
    assert result.data.due_date is None
    assert result.data.is_paid is False
    assert result.data.vendor.name == "ACME OFFICE SUPPLIES INC."
    assert len(result.data.line_items) == 2
    assert result.data.total == 679.81
    assert result.missing_fields == ["due_date"]
    assert result.warnings == []
    assert result.validation_errors == []


def test_extract_messy_invoice_captures_warnings_and_validation_errors(
    sample_invoice_02_messy_text: str,
) -> None:
    result = extract_invoice(sample_invoice_02_messy_text)

    assert result.is_valid is False
    assert result.data is None
    assert result.missing_fields == ["invoice_number", "due_date"]
    assert "Could not parse due_date: 'TBD'" in result.warnings
    assert len(result.validation_errors) == 1
    assert "subtotal + tax" in result.validation_errors[0]["msg"]
    assert result.raw_extracted["is_paid"] is True
    assert result.raw_extracted["subtotal"] == 1500.0


def test_extract_unstructured_text_tracks_all_missing_fields() -> None:
    result = extract_invoice("Random unstructured note without invoice fields")

    assert result.is_valid is True
    assert result.data is not None
    assert "invoice_number" in result.missing_fields
    assert "line_items" in result.missing_fields
    assert result.data.line_items == []

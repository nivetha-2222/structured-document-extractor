"""Step 5: Pytest unit tests for Pydantic Invoice, LineItem, and Vendor models."""

from datetime import date

from pydantic import ValidationError
import pytest

from extractor.models import Invoice, LineItem


def test_valid_invoice_parses_and_roundtrips_json(valid_invoice_payload: dict) -> None:
    invoice = Invoice.model_validate(valid_invoice_payload)

    assert invoice.invoice_number == "INV-100"
    assert invoice.issue_date == date(2026, 11, 15)
    assert invoice.due_date is None

    reloaded = Invoice.model_validate_json(invoice.model_dump_json())
    assert reloaded == invoice


def test_currency_is_normalized_to_uppercase(valid_invoice_payload: dict) -> None:
    valid_invoice_payload["currency"] = "  eur "
    invoice = Invoice.model_validate(valid_invoice_payload)
    assert invoice.currency == "EUR"


@pytest.mark.parametrize("bad_currency", ["US", "USDD", "123", ""])
def test_invalid_currency_rejected(valid_invoice_payload: dict, bad_currency: str) -> None:
    valid_invoice_payload["currency"] = bad_currency
    with pytest.raises(ValidationError):
        Invoice.model_validate(valid_invoice_payload)


def test_line_item_rejects_mismatched_amount() -> None:
    with pytest.raises(ValidationError, match="does not match quantity \\* unit_price"):
        LineItem(description="Widget", quantity=3, unit_price=10.0, amount=25.0)


def test_invoice_rejects_mismatched_total(valid_invoice_payload: dict) -> None:
    valid_invoice_payload["total"] = 999.99
    with pytest.raises(ValidationError, match="does not match subtotal \\+ tax"):
        Invoice.model_validate(valid_invoice_payload)


def test_invoice_forbids_extra_fields(valid_invoice_payload: dict) -> None:
    valid_invoice_payload["unexpected_key"] = "oops"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Invoice.model_validate(valid_invoice_payload)

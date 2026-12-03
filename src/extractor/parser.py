"""Step 3: Deterministic, step-by-step invoice text extractor."""

from datetime import datetime
import re
from typing import Any

from pydantic import ValidationError

from extractor.models import ExtractionResult, Invoice

LINE_ITEM_PATTERN = re.compile(
    r"^\d+\.\s*(.+?)\s*(?:\||\s+[Il]\s+)\s*Qty\s*:\s*(\d+)\s*(?:\||\s+[Il]\s+)\s*Unit\s*Price\s*:\s*(.+?)\s*(?:\||\s+[Il]\s+)\s*Amount\s*:\s*(.+)$",
    re.IGNORECASE,
)

# Fallback for tabular / OCR line items like: "1. Desk Chair  2  $249.50  $499.00"
SIMPLE_LINE_ITEM_PATTERN = re.compile(
    r"^(?:\d+[.)]\s*)?(.+?)\s{2,}(\d+)\s+([$€£₹]?\s*[\d,]+(?:\.\d{1,2})?)\s+([$€£₹]?\s*[\d,]+(?:\.\d{1,2})?)$"
)

HEADER_STOP_PATTERN = re.compile(
    r"^(?:(?:TAX\s+)?INVOICE(?:\s*#|\s*NO\.?)?|Invoice\s*(?:Number|No\.?|#)\s*:)",
    re.IGNORECASE,
)


def normalize_lines(text: str) -> list[str]:
    """Split raw document text into stripped lines."""
    return [line.strip() for line in text.splitlines()]


def extract_vendor_block(lines: list[str]) -> dict[str, str | None]:
    """Read vendor name and address from lines appearing before 'INVOICE'."""
    header_lines: list[str] = []
    for line in lines:
        if HEADER_STOP_PATTERN.match(line):
            break
        if line:
            header_lines.append(line)

    if not header_lines:
        return {"name": None, "address": None}

    name = header_lines[0]
    address = ", ".join(header_lines[1:]) if len(header_lines) > 1 else None
    return {"name": name, "address": address}


def extract_label_value(lines: list[str], label_pattern: str) -> str | None:
    """Find the first line matching '<label>: <value>' and return stripped value or None."""
    regex = re.compile(rf"^(?:{label_pattern})\s*:\s*(.*)$", re.IGNORECASE)
    for line in lines:
        match = regex.match(line)
        if match:
            value = match.group(1).strip()
            return value if value else None
    return None


def parse_date(raw: str | None, field_name: str) -> tuple[str | None, str | None]:
    """Parse common date formats into ISO-8601 (YYYY-MM-DD), returning (value, warning)."""
    if raw is None:
        return None, None

    cleaned = raw.strip()
    formats = (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%Y/%m/%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d %b %Y",
        "%d %B %Y",
    )
    for fmt in formats:
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            return parsed.isoformat(), None
        except ValueError:
            continue

    return None, f"Could not parse {field_name}: '{raw}'"


def parse_money(raw: str | None, field_name: str) -> tuple[float | None, str | None]:
    """Strip currency symbols/commas and parse a float, returning (value, warning)."""
    if raw is None:
        return None, None

    cleaned = re.sub(r"[^0-9.\-]", "", raw)
    if not cleaned:
        return None, f"Could not parse {field_name}: '{raw}'"

    try:
        return float(cleaned), None
    except ValueError:
        return None, f"Could not parse {field_name}: '{raw}'"


def parse_is_paid(raw: str | None) -> tuple[bool, str | None]:
    """Map status text to a boolean flag."""
    if raw is None:
        return False, "Status missing; defaulted is_paid to false"

    normalized = raw.strip().upper()
    if normalized == "PAID":
        return True, None
    if normalized in {"UNPAID", "DUE", "OPEN", "PENDING"}:
        return False, None
    return False, f"Unrecognized status '{raw}'; defaulted is_paid to false"


def infer_currency(text: str, explicit_currency: str | None) -> str:
    """Use explicit Currency label when present, otherwise infer from currency symbols."""
    if explicit_currency:
        return explicit_currency
    if "€" in text:
        return "EUR"
    if "£" in text:
        return "GBP"
    if "₹" in text:
        return "INR"
    return "USD"


def extract_line_items(lines: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract line items from pipe-delimited or whitespace-aligned rows."""
    items: list[dict[str, Any]] = []
    warnings: list[str] = []

    for line in lines:
        match = LINE_ITEM_PATTERN.match(line)
        if match:
            description = match.group(1).strip()
            quantity = int(match.group(2))
            unit_price, up_warn = parse_money(match.group(3), f"line_item '{description}' unit_price")
            amount, amt_warn = parse_money(match.group(4), f"line_item '{description}' amount")
        else:
            simple_match = SIMPLE_LINE_ITEM_PATTERN.match(line)
            if not simple_match:
                continue
            description = simple_match.group(1).strip()
            quantity = int(simple_match.group(2))
            unit_price, up_warn = parse_money(
                simple_match.group(3), f"line_item '{description}' unit_price"
            )
            amount, amt_warn = parse_money(
                simple_match.group(4), f"line_item '{description}' amount"
            )

        for w in (up_warn, amt_warn):
            if w:
                warnings.append(w)

        items.append(
            {
                "description": description,
                "quantity": quantity,
                "unit_price": unit_price,
                "amount": amount,
            }
        )

    return items, warnings


def extract_invoice(text: str, extra_warnings: list[str] | None = None) -> ExtractionResult:
    """Parse raw invoice text into raw fields, track missing/warnings, and validate with Pydantic."""
    lines = normalize_lines(text)
    warnings: list[str] = list(extra_warnings or [])

    vendor = extract_vendor_block(lines)
    invoice_number = extract_label_value(
        lines, r"Invoice\s*Number|Invoice\s*No\.?|Invoice\s*#|Inv\.?\s*No\.?|Inv\.?\s*#"
    )
    customer_name = extract_label_value(lines, r"Bill\s*To|Customer\s*Name|Customer|Client")
    explicit_currency = extract_label_value(lines, r"Currency")
    currency = infer_currency(text, explicit_currency)

    issue_date, issue_warn = parse_date(
        extract_label_value(lines, r"Issue\s*Date|Invoice\s*Date|Date"), "issue_date"
    )
    due_date, due_warn = parse_date(
        extract_label_value(lines, r"Due\s*Date|Payment\s*Due"), "due_date"
    )
    is_paid, paid_warn = parse_is_paid(extract_label_value(lines, r"Status|Payment\s*Status"))

    subtotal, sub_warn = parse_money(
        extract_label_value(lines, r"Sub\s*-?\s*Total"), "subtotal"
    )
    tax, tax_warn = parse_money(
        extract_label_value(lines, r"(?:Tax|GST|VAT)(?:\s*\([^)]*\))?"), "tax"
    )
    total, tot_warn = parse_money(
        extract_label_value(
            lines, r"Grand\s*Total|Total\s*Due|Amount\s*Due|Balance\s*Due|Total"
        ),
        "total",
    )

    line_items, item_warns = extract_line_items(lines)

    for w in (issue_warn, due_warn, paid_warn, sub_warn, tax_warn, tot_warn, *item_warns):
        if w:
            warnings.append(w)

    missing_fields: list[str] = []
    nullable_checks = {
        "invoice_number": invoice_number,
        "issue_date": issue_date,
        "due_date": due_date,
        "vendor.name": vendor["name"],
        "vendor.address": vendor["address"],
        "customer_name": customer_name,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
    }
    for field_name, val in nullable_checks.items():
        if val is None:
            missing_fields.append(field_name)

    if not line_items:
        missing_fields.append("line_items")

    raw_extracted: dict[str, Any] = {
        "invoice_number": invoice_number,
        "issue_date": issue_date,
        "due_date": due_date,
        "is_paid": is_paid,
        "currency": currency,
        "vendor": vendor,
        "customer_name": customer_name,
        "line_items": line_items,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
        "missing_fields": missing_fields,
    }

    try:
        validated = Invoice.model_validate(raw_extracted)
        return ExtractionResult(
            is_valid=True,
            data=validated,
            raw_extracted=raw_extracted,
            missing_fields=missing_fields,
            warnings=warnings,
        )
    except ValidationError as exc:
        clean_errors = [
            {
                "loc": list(err["loc"]),
                "type": err["type"],
                "msg": err["msg"],
            }
            for err in exc.errors()
        ]
        return ExtractionResult(
            is_valid=False,
            data=None,
            raw_extracted=raw_extracted,
            missing_fields=missing_fields,
            warnings=warnings,
            validation_errors=clean_errors,
        )

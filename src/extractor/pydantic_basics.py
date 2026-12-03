"""Step 2: Hands-on tour of Pydantic validation, errors, and JSON Schema generation."""

import json
from pathlib import Path

from pydantic import ValidationError

from extractor.models import Invoice

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_JSON_PATH = PROJECT_ROOT / "samples" / "invoice_01.json"


def main() -> None:
    # 1. Validate a good JSON file directly with Invoice.model_validate_json().
    raw_json = SAMPLE_JSON_PATH.read_text(encoding="utf-8")
    invoice = Invoice.model_validate_json(raw_json)

    print("=== Validated Invoice ===")
    print("Invoice number:", invoice.invoice_number)
    print("Issue date type:", type(invoice.issue_date).__name__, "->", invoice.issue_date)
    print("First item:", invoice.line_items[0].description, invoice.line_items[0].amount)

    # 2. Serialize back to clean JSON string.
    print("\n=== Re-serialized JSON (first 200 chars) ===")
    print(invoice.model_dump_json(indent=2)[:200], "...")

    # 3. Auto-generate JSON Schema straight from the Python class.
    schema = Invoice.model_json_schema()
    print("\n=== Auto-generated JSON Schema title & top-level keys ===")
    print("Title:", schema["title"])
    print("Properties:", list(schema["properties"].keys()))

    # 4. Trigger ValidationError intentionally with bad data.
    bad_payload = {
        "invoice_number": "",  # fails min_length=1
        "issue_date": "not-a-date",  # fails date parsing
        "currency": " usd ",  # normalized to "USD" before pattern check!
        "line_items": [
            {
                "description": "Chair",
                "quantity": 2,
                "unit_price": 100.0,
                "amount": 999.0,  # fails LineItem math check
            }
        ],
        "extra_typo_field": 123,  # fails extra="forbid"
    }

    print("\n=== Validation Errors on Bad Data ===")
    try:
        Invoice.model_validate(bad_payload)
    except ValidationError as exc:
        for err in exc.errors():
            print(f"- loc={err['loc']} | type={err['type']} | msg={err['msg']}")


if __name__ == "__main__":
    main()

"""Step 1B: Working with JSON in Python using the built-in `json` module."""

import json
from pathlib import Path

# 1. Locate sample JSON relative to the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_JSON_PATH = PROJECT_ROOT / "samples" / "invoice_01.json"


def main() -> None:
    # 2. Read raw JSON text from disk, then parse it into Python objects.
    raw_text = SAMPLE_JSON_PATH.read_text(encoding="utf-8")
    data = json.loads(raw_text)

    print("Python type of root:", type(data).__name__)
    print("Invoice number:", data["invoice_number"])
    print("Vendor name:", data["vendor"]["name"])
    print("Due date (Python value):", repr(data["due_date"]))
    print("Line items count:", len(data["line_items"]))

    # 3. Safe lookup with .get() avoids KeyError when an optional key is absent.
    notes = data.get("notes", "No notes provided")
    print("Notes:", notes)

    # 4. Serialize a Python dict back into a pretty-printed JSON string.
    summary = {
        "invoice_number": data["invoice_number"],
        "total": data["total"],
        "missing_fields": data["missing_fields"],
    }
    json_output = json.dumps(summary, indent=2)
    print("\nSerialized summary JSON:")
    print(json_output)


if __name__ == "__main__":
    main()

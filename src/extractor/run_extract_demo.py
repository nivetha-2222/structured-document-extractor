"""Step 3: Run the extractor on clean and messy sample invoices."""

from pathlib import Path

from extractor.parser import extract_invoice

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SAMPLES_DIR = PROJECT_ROOT / "samples"


def main() -> None:
    for filename in ("invoice_01.txt", "invoice_02_messy.txt"):
        text = (SAMPLES_DIR / filename).read_text(encoding="utf-8")
        result = extract_invoice(text)
        print(f"\n==================== {filename} ====================")
        print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()

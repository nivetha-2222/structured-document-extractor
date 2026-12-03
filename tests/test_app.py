"""Headless Streamlit UI tests using AppTest."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_PATH = str(PROJECT_ROOT / "app.py")
SAMPLES_DIR = PROJECT_ROOT / "samples"


def test_app_initial_render() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15).run()
    assert not at.exception
    assert at.title[0].value == "Structured document extractor"
    assert at.info


def test_app_sample_mode_extracts_valid_json() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15).run()
    at.segmented_control(key="input_mode").set_value("Sample or paste text").run()

    assert not at.exception
    assert at.success
    assert at.metric[0].value == "INV-2026-0042"

    at.segmented_control(key="output_view").set_value("Line items & vendor").run()
    assert not at.exception
    assert len(at.dataframe[0].value) == 2

    at.segmented_control(key="output_view").set_value("Diagnostics").run()
    assert not at.exception


def test_app_upload_txt_invoice() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15).run()
    sample_bytes = (SAMPLES_DIR / "invoice_01.txt").read_bytes()
    at.file_uploader(key="invoice_uploader").upload("invoice_01.txt", sample_bytes).run()

    assert not at.exception
    assert at.success
    assert at.metric[0].value == "INV-2026-0042"


def test_app_upload_png_invoice_ocr() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    sample_bytes = (SAMPLES_DIR / "invoice_03.png").read_bytes()
    at.file_uploader(key="invoice_uploader").upload("invoice_03.png", sample_bytes).run()

    assert not at.exception
    assert at.success
    assert at.metric[0].value == "INV-2026-0042"
    assert at.metric[2].value == "679.81 USD"


def test_app_upload_multiple_files_including_pdf() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=25).run()
    pdf_bytes = (SAMPLES_DIR / "invoice_04.pdf").read_bytes()
    txt_bytes = (SAMPLES_DIR / "invoice_02_messy.txt").read_bytes()

    uploader = at.file_uploader(key="invoice_uploader")
    uploader.upload("invoice_04.pdf", pdf_bytes)
    uploader.upload("invoice_02_messy.txt", txt_bytes)
    uploader.run()

    assert not at.exception
    assert len(at.dataframe) >= 2
    summary_df = at.dataframe[1].value
    assert list(summary_df["File"]) == ["invoice_04.pdf", "invoice_02_messy.txt"]
    assert list(summary_df["Status"]) == ["Completed", "Completed"]
    labels = [btn.label for btn in at.download_button]
    assert "Download combined JSON (2 files)" in labels
    assert "Download separate JSONs (.zip, 2 files)" in labels
    assert "invoice_04.json" in labels
    assert "invoice_02_messy.json" in labels


def test_app_batch_continues_when_one_file_fails_and_deduplicates_names() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=25).run()
    pdf_bytes = (SAMPLES_DIR / "invoice_04.pdf").read_bytes()
    txt_bytes = (SAMPLES_DIR / "invoice_01.txt").read_bytes()

    uploader = at.file_uploader(key="invoice_uploader")
    uploader.upload("Invoice.pdf", pdf_bytes)
    uploader.upload("broken.png", b"not-an-image")
    uploader.upload("invoice.txt", txt_bytes)
    uploader.run()

    assert not at.exception
    summary_df = at.dataframe[1].value
    assert list(summary_df["File"]) == ["Invoice.pdf", "broken.png", "invoice.txt"]
    assert list(summary_df["Status"]) == ["Completed", "Failed", "Completed"]

    labels = [btn.label for btn in at.download_button]
    assert "Invoice.json" in labels
    assert "broken.json" in labels
    assert "invoice_2.json" in labels

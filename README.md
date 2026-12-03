# Structured Document Extractor

Extracts defined fields from invoice documents (`.txt`, `.pdf`, `.png`, `.jpg`, `.webp`) and returns Pydantic-validated JSON through both a **Streamlit dashboard** and a **FastAPI backend**, verified with **Pytest**.

## Live App

- **Streamlit Dashboard:** https://structured-document-extractor.streamlit.app/
- **FastAPI Backend:** https://structured-document-extractor-api.onrender.com (Swagger UI: https://structured-document-extractor-api.onrender.com/docs)

## Project Structure

- `app.py` — Streamlit dashboard for uploading invoices (TXT, PDF, images) and downloading validated JSON
- `samples/` — Sample invoices (`invoice_01.txt`, `invoice_01.json`, `invoice_02_messy.txt`, `invoice_03.png`, `invoice_04.pdf`)
- `schemas/invoice.schema.json` — Hand-written JSON Schema (Draft 2020-12) reference contract
- `src/extractor/models.py` — Pydantic models (`Vendor`, `LineItem`, `Invoice`, `ExtractionResult`)
- `src/extractor/document_reader.py` — Multi-format reader (UTF-8 text, `pypdf` text PDF, `pypdfium2` + `RapidOCR` offline OCR for scanned PDFs and images)
- `src/extractor/parser.py` — Step-by-step deterministic invoice field extractor
- `src/extractor/api.py` — FastAPI app (`GET /`, `GET /health`, `GET /schema`, `POST /extract`, `POST /extract/file`)
- `tests/` — Pytest unit, reader, API, and Streamlit `AppTest` integration tests

## Quick Start (PowerShell)

Run the Streamlit dashboard (upload TXT, PDF, or image invoices):

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```

Run the FastAPI server (Swagger UI at `http://127.0.0.1:8000/docs`):

```powershell
.\.venv\Scripts\uvicorn.exe extractor.api:app --app-dir src --reload
```

Run the automated test suite:

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Deployment

- **Streamlit Dashboard (Streamlit Community Cloud):** Deploys `app.py` directly from `main` using `requirements.txt` and `packages.txt`.
- **FastAPI Backend (Render / Docker):** Configured with `Dockerfile` and `render.yaml` (`GET /health` health check, Swagger UI at `/docs`). On Render, choose **New + → Blueprint** and connect this GitHub repository.

"""Step 4: FastAPI backend exposing structured document extraction and JSON Schema."""

from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator

from extractor.document_reader import DocumentReadError, read_document_bytes
from extractor.models import ExtractionResult, Invoice
from extractor.parser import extract_invoice

app = FastAPI(
    title="Structured Document Extractor",
    version="0.1.0",
    description="Extracts defined fields from invoice documents (TXT, PDF, images) and returns Pydantic-validated JSON.",
)


class ExtractTextRequest(BaseModel):
    """Request body for extracting structured fields from raw invoice text."""

    text: str = Field(min_length=1, description="Raw invoice text content")

    @field_validator("text")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be empty or whitespace-only")
        return value


class BatchFileExtractionItem(BaseModel):
    """Per-file outcome returned by the multi-file extraction endpoint."""

    filename: str
    source_type: str | None = None
    error: str | None = None
    result: ExtractionResult | None = None


@app.get("/")
def root() -> dict[str, Any]:
    """Root landing response listing available API endpoints."""
    return {
        "name": "Structured Document Extractor",
        "docs": "/docs",
        "endpoints": {
            "health": "GET /health",
            "schema": "GET /schema",
            "extract_text": "POST /extract",
            "extract_file": "POST /extract/file",
            "extract_files": "POST /extract/files",
        },
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness endpoint for monitoring and local verification."""
    return {"status": "ok"}


@app.get("/schema")
def get_invoice_schema() -> dict[str, Any]:
    """Return the auto-generated JSON Schema for the Invoice output model."""
    return Invoice.model_json_schema()


@app.post("/extract", response_model=ExtractionResult)
def extract_from_text(payload: ExtractTextRequest) -> ExtractionResult:
    """Extract and validate structured invoice fields from raw text."""
    return extract_invoice(payload.text)


@app.post("/extract/file", response_model=ExtractionResult)
async def extract_from_file(file: UploadFile = File(...)) -> ExtractionResult:
    """Extract and validate structured invoice fields from a TXT, PDF, or image upload."""
    raw_bytes = await file.read()
    try:
        doc = read_document_bytes(raw_bytes, filename=file.filename)
    except DocumentReadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return extract_invoice(doc.text, extra_warnings=doc.warnings)


@app.post("/extract/files", response_model=list[BatchFileExtractionItem])
async def extract_from_files(files: list[UploadFile] = File(...)) -> list[BatchFileExtractionItem]:
    """Extract and validate structured invoice fields from multiple uploaded files."""
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")

    outcomes: list[BatchFileExtractionItem] = []
    for file in files:
        filename = file.filename or "unnamed"
        raw_bytes = await file.read()
        try:
            doc = read_document_bytes(raw_bytes, filename=filename)
            outcomes.append(
                BatchFileExtractionItem(
                    filename=filename,
                    source_type=doc.source_type,
                    result=extract_invoice(doc.text, extra_warnings=doc.warnings),
                )
            )
        except DocumentReadError as exc:
            outcomes.append(
                BatchFileExtractionItem(
                    filename=filename,
                    error=str(exc),
                )
            )
        except Exception as exc:
            outcomes.append(
                BatchFileExtractionItem(
                    filename=filename,
                    error=f"Unexpected error processing '{filename}': {exc}",
                )
            )
    return outcomes

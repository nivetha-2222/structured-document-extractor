"""Shared Pytest fixtures for extractor tests."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from extractor.api import app

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = PROJECT_ROOT / "samples"


@pytest.fixture
def sample_invoice_01_text() -> str:
    return (SAMPLES_DIR / "invoice_01.txt").read_text(encoding="utf-8")


@pytest.fixture
def sample_invoice_02_messy_text() -> str:
    return (SAMPLES_DIR / "invoice_02_messy.txt").read_text(encoding="utf-8")


@pytest.fixture
def valid_invoice_payload() -> dict:
    return {
        "invoice_number": "INV-100",
        "issue_date": "2026-11-15",
        "due_date": None,
        "is_paid": False,
        "currency": "USD",
        "vendor": {"name": "Acme Corp", "address": "1 Main St"},
        "customer_name": "Beta LLC",
        "line_items": [
            {
                "description": "Consulting",
                "quantity": 2,
                "unit_price": 150.0,
                "amount": 300.0,
            }
        ],
        "subtotal": 300.0,
        "tax": 30.0,
        "total": 330.0,
        "missing_fields": ["due_date"],
    }


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)

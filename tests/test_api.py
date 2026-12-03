"""Step 5: Pytest API integration tests using FastAPI TestClient."""

from fastapi.testclient import TestClient


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["docs"] == "/docs"
    assert "extract_text" in body["endpoints"]


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_schema_endpoint_returns_invoice_json_schema(client: TestClient) -> None:
    response = client.get("/schema")
    assert response.status_code == 200
    schema = response.json()
    assert schema["title"] == "Invoice"
    assert "invoice_number" in schema["properties"]
    assert "line_items" in schema["properties"]


def test_extract_endpoint_with_valid_invoice(
    client: TestClient,
    sample_invoice_01_text: str,
) -> None:
    response = client.post("/extract", json={"text": sample_invoice_01_text})
    assert response.status_code == 200
    body = response.json()
    assert body["is_valid"] is True
    assert body["data"]["invoice_number"] == "INV-2026-0042"
    assert body["missing_fields"] == ["due_date"]


def test_extract_endpoint_with_messy_invoice(
    client: TestClient,
    sample_invoice_02_messy_text: str,
) -> None:
    response = client.post("/extract", json={"text": sample_invoice_02_messy_text})
    assert response.status_code == 200
    body = response.json()
    assert body["is_valid"] is False
    assert body["data"] is None
    assert len(body["validation_errors"]) == 1


def test_extract_endpoint_rejects_blank_text(client: TestClient) -> None:
    response = client.post("/extract", json={"text": "   "})
    assert response.status_code == 422


def test_extract_file_endpoint(client: TestClient, sample_invoice_01_text: str) -> None:
    response = client.post(
        "/extract/file",
        files={"file": ("invoice_01.txt", sample_invoice_01_text.encode("utf-8"), "text/plain")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["is_valid"] is True
    assert body["data"]["total"] == 679.81


def test_extract_file_endpoint_rejects_empty_file(client: TestClient) -> None:
    response = client.post(
        "/extract/file",
        files={"file": ("empty.txt", b"   ", "text/plain")},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_extract_file_endpoint_rejects_non_utf8(client: TestClient) -> None:
    response = client.post(
        "/extract/file",
        files={"file": ("bad_text.txt", b"\xff\xfe\x00\x01", "text/plain")},
    )
    assert response.status_code == 400
    assert "utf-8" in response.json()["detail"].lower()


def test_extract_file_endpoint_rejects_unsupported_binary(client: TestClient) -> None:
    response = client.post(
        "/extract/file",
        files={"file": ("binary.bin", b"\xff\xfe\x00\x01", "application/octet-stream")},
    )
    assert response.status_code == 400
    assert "unsupported" in response.json()["detail"].lower()


def test_extract_files_batch_endpoint(
    client: TestClient,
    sample_invoice_01_text: str,
    sample_invoice_02_messy_text: str,
) -> None:
    response = client.post(
        "/extract/files",
        files=[
            ("files", ("invoice_01.txt", sample_invoice_01_text.encode("utf-8"), "text/plain")),
            ("files", ("invoice_02_messy.txt", sample_invoice_02_messy_text.encode("utf-8"), "text/plain")),
            ("files", ("empty.txt", b"  ", "text/plain")),
        ],
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 3
    assert body[0]["filename"] == "invoice_01.txt"
    assert body[0]["result"]["is_valid"] is True
    assert body[1]["filename"] == "invoice_02_messy.txt"
    assert body[1]["result"]["is_valid"] is False
    assert body[2]["filename"] == "empty.txt"
    assert body[2]["result"] is None
    assert "empty" in body[2]["error"].lower()

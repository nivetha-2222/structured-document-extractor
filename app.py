"""Streamlit dashboard for extracting validated JSON from single or multiple TXT, PDF, and image invoices."""

import os
from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
import sys
import zipfile

import pandas as pd
import streamlit as st

# Ensure src/ is importable when running `streamlit run app.py` directly.
PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from extractor.document_reader import DocumentReadError, get_ocr_engine, read_document_bytes
from extractor.models import ExtractionResult
from extractor.parser import extract_invoice

SAMPLES_DIR = PROJECT_ROOT / "samples"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}

st.set_page_config(
    page_title="Structured document extractor",
    page_icon=":material/description:",
    layout="wide",
)


@dataclass
class ProcessedDocument:
    """Result of reading and extracting a single uploaded or sample document."""

    filename: str
    stem: str
    ext: str
    raw_bytes: bytes
    status: str = "Completed"
    source_type: str = "text"
    raw_text: str | None = None
    read_error: str | None = None
    result: ExtractionResult | None = None
    json_filename: str = ""


@st.cache_resource
def load_ocr_engine():
    """Cache the RapidOCR engine across Streamlit reruns."""
    return get_ocr_engine()


def load_sample_files() -> dict[str, Path]:
    """Discover sample invoices in samples/."""
    if not SAMPLES_DIR.exists():
        return {}
    return {
        path.name: path
        for path in sorted(SAMPLES_DIR.iterdir())
        if path.suffix.lower() in {".txt", ".pdf", ".png", ".jpg", ".jpeg"}
    }


def process_file_bytes(filename: str, raw_bytes: bytes) -> ProcessedDocument:
    """Read document text (TXT/PDF/image) and extract validated invoice fields."""
    ext = Path(filename).suffix.lower()
    stem = Path(filename).stem
    try:
        if ext in IMAGE_EXTS or ext == ".pdf":
            load_ocr_engine()
        doc = read_document_bytes(raw_bytes, filename=filename)
        result = extract_invoice(doc.text, extra_warnings=doc.warnings)
    except DocumentReadError as exc:
        return ProcessedDocument(
            filename=filename,
            stem=stem,
            ext=ext,
            raw_bytes=raw_bytes,
            status="Failed",
            read_error=str(exc),
        )
    except Exception as exc:
        return ProcessedDocument(
            filename=filename,
            stem=stem,
            ext=ext,
            raw_bytes=raw_bytes,
            status="Failed",
            read_error=f"Unexpected error processing '{filename}': {exc}",
        )

    return ProcessedDocument(
        filename=filename,
        stem=stem,
        ext=ext,
        raw_bytes=raw_bytes,
        status="Completed",
        source_type=doc.source_type,
        raw_text=doc.text,
        result=result,
    )


def build_json_payload(item: ProcessedDocument, include_envelope: bool) -> dict:
    """Build exportable JSON dict for one processed document."""
    if item.read_error or item.result is None:
        return {
            "filename": item.filename,
            "is_valid": False,
            "error": item.read_error or "Unknown processing error",
        }
    if include_envelope:
        return item.result.model_dump(mode="json")
    return item.result.data.model_dump(mode="json") if item.result.data else item.result.raw_extracted


def sanitize_stem(stem: str) -> str:
    """Normalize a file stem into a safe filename base for JSON downloads."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stem).strip(" .")
    return cleaned or "document"


def build_separate_json_filenames(items: list[ProcessedDocument]) -> list[str]:
    """Generate unique `.json` filenames (case-insensitive) for each processed document."""
    seen: dict[str, int] = {}
    filenames: list[str] = []
    for item in items:
        safe_stem = sanitize_stem(item.stem)
        key = safe_stem.lower()
        count = seen.get(key, 0) + 1
        seen[key] = count
        filenames.append(f"{safe_stem}.json" if count == 1 else f"{safe_stem}_{count}.json")
    return filenames


def build_separate_json_zip(items: list[ProcessedDocument], include_envelope: bool) -> bytes:
    """Package each document's extracted JSON as a separate `.json` file inside a ZIP archive."""
    buffer = io.BytesIO()
    json_names = build_separate_json_filenames(items)
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item, json_name in zip(items, json_names):
            payload = build_json_payload(item, include_envelope)
            archive.writestr(json_name, json.dumps(payload, indent=2))
    return buffer.getvalue()


st.title("Structured document extractor", anchor=False)
st.caption(
    "Upload one or multiple invoices (TXT, PDF, or image) to extract Pydantic-validated JSON."
)

source_mode = st.segmented_control(
    "Input source",
    options=["Upload documents", "Sample or paste text"],
    default="Upload documents",
    key="input_mode",
)

processed_docs: list[ProcessedDocument] = []

if source_mode == "Upload documents":
    input_col, output_col = st.columns([1, 1.35], gap="large")
    with input_col:
        with st.container(border=True):
            st.subheader("Document upload", anchor=False)
            uploaded_files = st.file_uploader(
                "Upload one or more invoice files",
                type=["txt", "pdf", "png", "jpg", "jpeg", "webp"],
                accept_multiple_files=True,
                help="Select multiple PDFs, images, or TXT files at once.",
                key="invoice_uploader",
            )
            if uploaded_files:
                status_slot = st.empty()
                file_statuses = [
                    {"File": f.name, "Status": "Pending"} for f in uploaded_files
                ]
                status_slot.dataframe(
                    pd.DataFrame(file_statuses),
                    hide_index=True,
                    alt="Upload processing status list",
                )
                for idx, uploaded_file in enumerate(uploaded_files):
                    file_statuses[idx]["Status"] = "Processing"
                    status_slot.dataframe(
                        pd.DataFrame(file_statuses),
                        hide_index=True,
                        alt="Upload processing status list",
                    )
                    processed = process_file_bytes(
                        uploaded_file.name, uploaded_file.getvalue()
                    )
                    processed_docs.append(processed)
                    file_statuses[idx]["Status"] = processed.status
                    status_slot.dataframe(
                        pd.DataFrame(file_statuses),
                        hide_index=True,
                        alt="Upload processing status list",
                    )
                st.caption(f"{len(processed_docs)} file(s) processed.")
            else:
                st.info(
                    "Select one or multiple PDF, image, or TXT invoices above, or switch to Sample or paste text.",
                    title="Waiting for documents",
                    icon=":material/upload_file:",
                )
else:
    input_col, output_col = st.columns([1, 1.35], gap="large")
    with input_col:
        with st.container(border=True):
            st.subheader("Sample or pasted text", anchor=False)
            samples = load_sample_files()
            sample_names = ["Custom pasted text", *samples.keys()]
            selected_sample = st.selectbox(
                "Choose a sample or paste your own",
                options=sample_names,
                index=1 if "invoice_01.txt" in samples else 0,
                key="sample_selector",
            )

            if selected_sample == "Custom pasted text":
                pasted = st.text_area(
                    "Paste raw invoice text",
                    height=300,
                    placeholder="Paste invoice text here...",
                    key="pasted_text",
                )
                if pasted.strip():
                    result = extract_invoice(pasted)
                    processed_docs.append(
                        ProcessedDocument(
                            filename="pasted_invoice.txt",
                            stem="pasted_invoice",
                            ext=".txt",
                            raw_bytes=pasted.encode("utf-8"),
                            source_type="text",
                            raw_text=pasted,
                            result=result,
                        )
                    )
            else:
                sample_path = samples[selected_sample]
                processed_docs.append(
                    process_file_bytes(sample_path.name, sample_path.read_bytes())
                )

for doc_item, safe_json_name in zip(processed_docs, build_separate_json_filenames(processed_docs)):
    doc_item.json_filename = safe_json_name

# Select active document for detailed inspection (and show image preview if applicable).
active_doc: ProcessedDocument | None = None
if len(processed_docs) == 1:
    active_doc = processed_docs[0]
elif len(processed_docs) > 1:
    with input_col:
        selected_idx = st.selectbox(
            "Preview uploaded document",
            options=list(range(len(processed_docs))),
            format_func=lambda idx: processed_docs[idx].filename,
            key="active_doc_index",
        )
    active_doc = processed_docs[selected_idx]

if active_doc is not None and active_doc.ext in IMAGE_EXTS:
    with input_col:
        st.image(
            active_doc.raw_bytes,
            caption=active_doc.filename,
            alt=f"Preview of uploaded invoice {active_doc.filename}",
            width="stretch",
        )

with output_col:
    with st.container(border=True):
        st.subheader("Validated JSON output", anchor=False)

        if not processed_docs:
            st.info(
                "Extracted fields, validation checks, and downloadable JSON will appear here.",
                title="No document processed yet",
                icon=":material/data_object:",
            )
        else:
            if len(processed_docs) > 1:
                summary_rows = []
                for doc_item in processed_docs:
                    if doc_item.read_error or doc_item.result is None:
                        summary_rows.append(
                            {
                                "File": doc_item.filename,
                                "Status": doc_item.status,
                                "Source": doc_item.ext.lstrip(".") or "unknown",
                                "Invoice #": None,
                                "Total": None,
                                "Missing": None,
                                "Result": doc_item.read_error or "Error",
                            }
                        )
                    else:
                        inv = (
                            doc_item.result.data.model_dump(mode="json")
                            if doc_item.result.data
                            else doc_item.result.raw_extracted
                        )
                        summary_rows.append(
                            {
                                "File": doc_item.filename,
                                "Status": doc_item.status,
                                "Source": doc_item.source_type,
                                "Invoice #": inv.get("invoice_number"),
                                "Total": inv.get("total"),
                                "Missing": len(doc_item.result.missing_fields),
                                "Result": "Valid" if doc_item.result.is_valid else "Validation failed",
                            }
                        )

                st.markdown(f"**Batch summary ({len(processed_docs)} files)**")
                st.dataframe(
                    pd.DataFrame(summary_rows),
                    hide_index=True,
                    alt="Batch summary of uploaded invoice files",
                )

                include_batch_envelope = st.toggle(
                    "Include diagnostics wrapper in batch downloads",
                    value=False,
                    key="include_batch_envelope",
                )
                batch_payload = [
                    {
                        "filename": item.filename,
                        "source_type": item.source_type,
                        "document": build_json_payload(item, include_batch_envelope),
                    }
                    for item in processed_docs
                ]
                zip_bytes = build_separate_json_zip(processed_docs, include_batch_envelope)
                sep_filenames = build_separate_json_filenames(processed_docs)

                dl_col1, dl_col2 = st.columns(2)
                with dl_col1:
                    st.download_button(
                        f"Download combined JSON ({len(processed_docs)} files)",
                        data=json.dumps(batch_payload, indent=2),
                        file_name="batch_invoices.json",
                        mime="application/json",
                        icon=":material/download:",
                        type="primary",
                        width="stretch",
                        key="download_batch_json_btn",
                    )
                with dl_col2:
                    st.download_button(
                        f"Download separate JSONs (.zip, {len(processed_docs)} files)",
                        data=zip_bytes,
                        file_name="invoices_json.zip",
                        mime="application/zip",
                        icon=":material/folder_zip:",
                        type="primary",
                        width="stretch",
                        key="download_batch_zip_btn",
                    )

                with st.expander(
                    f"Download individual JSON files ({len(processed_docs)})",
                    expanded=True,
                ):
                    with st.container(horizontal=True):
                        for idx, (item, sep_name) in enumerate(zip(processed_docs, sep_filenames)):
                            item_payload = build_json_payload(item, include_batch_envelope)
                            st.download_button(
                                sep_name,
                                data=json.dumps(item_payload, indent=2),
                                file_name=sep_name,
                                mime="application/json",
                                icon=":material/download:",
                                key=f"download_sep_json_{idx}",
                            )
                st.divider()

            assert active_doc is not None
            if len(processed_docs) > 1:
                st.markdown(f"**Inspecting:** `{active_doc.filename}`")

            if active_doc.read_error or active_doc.result is None:
                st.error(
                    active_doc.read_error or "Failed to read document.",
                    title="Could not read document",
                    icon=":material/error:",
                )
            else:
                result = active_doc.result
                if result.is_valid:
                    st.success(
                        f"Extracted and validated against the Pydantic Invoice schema (source: {active_doc.source_type}).",
                        title="Valid structured JSON",
                        icon=":material/check_circle:",
                    )
                else:
                    st.error(
                        "Extraction completed, but Pydantic validation caught schema or math errors.",
                        title="Validation failed",
                        icon=":material/error:",
                    )

                invoice_data = (
                    result.data.model_dump(mode="json") if result.data else result.raw_extracted
                )

                with st.grid(4, gap="small"):
                    st.metric(
                        "Invoice #",
                        invoice_data.get("invoice_number") or "Missing",
                        border=True,
                        height="stretch",
                    )
                    st.metric(
                        "Issue date",
                        invoice_data.get("issue_date") or "Missing",
                        border=True,
                        height="stretch",
                    )
                    total_val = invoice_data.get("total")
                    currency = invoice_data.get("currency") or "USD"
                    st.metric(
                        "Total",
                        f"{total_val:,.2f} {currency}" if total_val is not None else "Missing",
                        border=True,
                        height="stretch",
                    )
                    st.metric(
                        "Missing fields",
                        str(len(result.missing_fields)),
                        border=True,
                        height="stretch",
                    )

                view_tab = st.segmented_control(
                    "Output view",
                    options=["JSON output", "Line items & vendor", "Diagnostics", "Extracted text"],
                    default="JSON output",
                    key="output_view",
                )

                if view_tab == "JSON output":
                    include_envelope = st.toggle(
                        "Include extraction diagnostics wrapper (warnings & validation errors)",
                        value=not result.is_valid,
                        key="include_envelope",
                    )
                    json_payload = build_json_payload(active_doc, include_envelope)
                    json_str = json.dumps(json_payload, indent=2)

                    download_name = active_doc.json_filename or f"{sanitize_stem(active_doc.stem)}.json"
                    st.download_button(
                        f"Download {download_name}",
                        data=json_str,
                        file_name=download_name,
                        mime="application/json",
                        icon=":material/download:",
                        type="secondary" if len(processed_docs) > 1 else "primary",
                        width="stretch",
                        key="download_json_btn",
                    )
                    st.json(json_payload)

                elif view_tab == "Line items & vendor":
                    vendor = invoice_data.get("vendor") or {}
                    st.markdown(
                        f"**Vendor:** {vendor.get('name') or 'Missing'}  \n"
                        f"**Address:** {vendor.get('address') or 'Missing'}  \n"
                        f"**Bill to:** {invoice_data.get('customer_name') or 'Missing'}"
                    )
                    items = invoice_data.get("line_items") or []
                    if items:
                        st.dataframe(
                            pd.DataFrame(items),
                            hide_index=True,
                            alt="Extracted invoice line items",
                            column_config={
                                "description": st.column_config.TextColumn("Description"),
                                "quantity": st.column_config.NumberColumn("Qty", format="%d"),
                                "unit_price": st.column_config.NumberColumn(
                                    "Unit price", format="%.2f"
                                ),
                                "amount": st.column_config.NumberColumn("Amount", format="%.2f"),
                            },
                        )
                    else:
                        st.warning(
                            "No line items matched in the document text.",
                            title="Empty line items",
                            icon=":material/warning:",
                        )

                elif view_tab == "Diagnostics":
                    st.markdown("**Missing fields**")
                    if result.missing_fields:
                        st.write(result.missing_fields)
                    else:
                        st.caption("None")

                    st.markdown("**Warnings**")
                    if result.warnings:
                        for warning_msg in result.warnings:
                            st.warning(warning_msg, icon=":material/warning:")
                    else:
                        st.caption("None")

                    st.markdown("**Pydantic validation errors**")
                    if result.validation_errors:
                        st.json(result.validation_errors)
                    else:
                        st.caption("None")

                else:
                    st.text_area(
                        "Raw text fed to extractor",
                        value=active_doc.raw_text or "",
                        height=300,
                        disabled=True,
                        key="extracted_raw_text_view",
                    )

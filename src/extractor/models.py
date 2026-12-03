"""Step 2: Pydantic models for structured invoice extraction and validation."""

from datetime import date
import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Vendor(BaseModel):
    """Details about the company issuing the invoice."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, description="Vendor legal name")
    address: str | None = Field(default=None, min_length=1, description="Vendor mailing address")


class LineItem(BaseModel):
    """Single billed item row on an invoice."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, description="Item or service description")
    quantity: int = Field(ge=1, description="Units billed (must be at least 1)")
    unit_price: float = Field(ge=0, description="Price per unit")
    amount: float = Field(ge=0, description="Line total (quantity * unit_price)")

    @model_validator(mode="after")
    def check_line_amount(self) -> "LineItem":
        expected = self.quantity * self.unit_price
        if not math.isclose(self.amount, expected, abs_tol=0.02):
            raise ValueError(
                f"amount ({self.amount}) does not match quantity * unit_price ({expected:.2f})"
            )
        return self


class Invoice(BaseModel):
    """Validated structured output for an extracted invoice."""

    model_config = ConfigDict(extra="forbid")

    invoice_number: str | None = Field(default=None, min_length=1)
    issue_date: date | None = Field(default=None, description="ISO-8601 date (YYYY-MM-DD)")
    due_date: date | None = Field(default=None, description="ISO-8601 due date, or null")
    is_paid: bool = False
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$", description="3-letter ISO code")
    vendor: Vendor = Field(default_factory=Vendor)
    customer_name: str | None = Field(default=None, min_length=1)
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: float | None = Field(default=None, ge=0)
    tax: float | None = Field(default=None, ge=0)
    total: float | None = Field(default=None, ge=0)
    missing_fields: list[str] = Field(default_factory=list)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @model_validator(mode="after")
    def check_totals_consistent(self) -> "Invoice":
        if self.subtotal is not None and self.tax is not None and self.total is not None:
            expected_total = self.subtotal + self.tax
            if not math.isclose(self.total, expected_total, abs_tol=0.02):
                raise ValueError(
                    f"total ({self.total}) does not match subtotal + tax ({expected_total:.2f})"
                )
        return self


class ExtractionResult(BaseModel):
    """Envelope returned by the extractor with validation status and diagnostics."""

    is_valid: bool
    data: Invoice | None = None
    raw_extracted: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    validation_errors: list[dict[str, Any]] = Field(default_factory=list)


from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.models.invoice import DocumentType, InvoiceStatus

BERLIN = ZoneInfo("Europe/Berlin")


def to_local(value: datetime | None) -> datetime | None:
    """Datenbank speichert UTC ohne Zeitzone -> fuer die Anzeige in deutsche Zeit umrechnen."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(BERLIN)


class InvoiceItemCreate(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0)


class InvoiceCreate(BaseModel):
    customer_id: int
    items: list[InvoiceItemCreate] = Field(min_length=1)
    language: str | None = Field(default=None, pattern="^(de|en|fr)$")   # None -> Sprache des Kunden
    delivery_date: date | None = None   # Leistungsdatum; None -> Rechnungsdatum beim Finalisieren


class InvoiceItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    position: int
    description: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    vat_rate: Decimal
    line_net: Decimal


class LogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    step: str
    level: str
    message: str
    created_at: datetime

    @field_serializer("created_at")
    def _local_time(self, value: datetime):
        return to_local(value).isoformat()          # z.B. 2026-12-09T12:10:32+01:00


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    invoice_number: str | None
    customer_id: int
    status: InvoiceStatus
    document_type: DocumentType
    reference_invoice_id: int | None
    issue_date: date | None
    due_date: date | None
    delivery_date: date | None
    language: str
    currency: str
    net_total: Decimal
    vat_total: Decimal
    gross_total: Decimal
    items: list[InvoiceItemRead]


class FindingRead(BaseModel):
    rule: str
    severity: str
    message: str


class ValidationRead(BaseModel):
    profile: str
    valid: bool
    summary: str
    findings: list[FindingRead]


class BatchResult(BaseModel):
    id: int
    invoice_number: str | None
    status: InvoiceStatus
    ok: bool
    error: str | None


class OverdueRead(BaseModel):
    id: int
    invoice_number: str
    customer: str
    due_date: date
    days_overdue: int
    gross_total: Decimal


class StatsRead(BaseModel):
    """Die Kennzahlen fuer die Statusuebersicht."""
    counts: dict[str, int]                 # Anzahl Rechnungen je Status
    open_amount: Decimal                   # verschickt, aber noch nicht bezahlt
    overdue_amount: Decimal                # davon schon ueberfaellig
    paid_amount: Decimal
    overdue: list[OverdueRead]
    errors_last_24h: int                   # ERROR-Eintraege im Protokoll der letzten 24 Stunden
    invoices_in_error: list[int]

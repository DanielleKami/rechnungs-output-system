import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class InvoiceStatus(enum.StrEnum):
    """Lebenszyklus einer Rechnung = Kern der Statusverfolgung."""
    DRAFT = "DRAFT"              # angelegt, noch aenderbar
    FINALIZED = "FINALIZED"      # Nummer vergeben, Betraege eingefroren
    PDF_CREATED = "PDF_CREATED"  # PDF (+ ZUGFeRD-XML) erzeugt
    SENT = "SENT"                # per E-Mail versendet
    PAID = "PAID"
    ERROR = "ERROR"              # ein Schritt ist fehlgeschlagen -> siehe ProcessingLog
    CANCELLED = "CANCELLED"


class DocumentType(enum.StrEnum):
    INVOICE = "INVOICE"          # normale Rechnung      (UNTDID 1001: 380)
    CREDIT_NOTE = "CREDIT_NOTE"  # Stornorechnung        (UNTDID 1001: 381)


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str | None] = mapped_column(String(30), unique=True)  # erst bei FINALIZED
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    status: Mapped[InvoiceStatus] = mapped_column(Enum(InvoiceStatus), default=InvoiceStatus.DRAFT)
    document_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType), default=DocumentType.INVOICE, server_default=DocumentType.INVOICE.value)
    # Bei einer Stornorechnung: welche Rechnung wird storniert? (BT-25 in der E-Rechnung)
    reference_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"))
    issue_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    delivery_date: Mapped[date | None] = mapped_column(Date)    # Leistungsdatum, Pflicht nach § 14 UStG
    language: Mapped[str] = mapped_column(String(2), default="de")
    currency: Mapped[str] = mapped_column(String(3), default="EUR")

    net_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    vat_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    gross_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))

    pdf_path: Mapped[str | None] = mapped_column(String(500))
    xml_path: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    customer = relationship("Customer", back_populates="invoices")
    reference_invoice = relationship("Invoice", remote_side=[id], foreign_keys=[reference_invoice_id])
    items = relationship("InvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    logs = relationship("ProcessingLog", back_populates="invoice", cascade="all, delete-orphan",
                        order_by="ProcessingLog.id")

    @property
    def is_credit_note(self) -> bool:
        return self.document_type == DocumentType.CREDIT_NOTE


class InvoiceItem(Base):
    """Rechnungsposition. Preis/Name werden KOPIERT (nicht nur Produkt-ID),
    damit spaetere Preisaenderungen alte Rechnungen nicht veraendern (GoBD)."""
    __tablename__ = "invoice_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    position: Mapped[int]
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit: Mapped[str] = mapped_column(String(10))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    line_net: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    invoice = relationship("Invoice", back_populates="items")

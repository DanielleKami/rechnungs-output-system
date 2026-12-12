"""Geschaeftslogik: Rechnung anlegen, finalisieren, PDF, Versand, Storno, Kennzahlen."""
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Customer,
    DocumentType,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    NumberSequence,
    ProcessingLog,
    Product,
)
from app.schemas.invoice import InvoiceCreate
from app.services import einvoice_service, email_service, pdf_service, validation_service
from app.services.calculation import calculate_totals, money
from app.services.logging_service import log_step

PAYMENT_TERM_DAYS = 14

# Aus welchen Zustaenden darf ein PDF (neu) erzeugt werden?
# Nicht aus DRAFT (keine Nummer), nicht nach SENT/PAID (verschickte Rechnung bleibt unveraendert).
PDF_ALLOWED = {InvoiceStatus.FINALIZED, InvoiceStatus.PDF_CREATED, InvoiceStatus.ERROR}


def create_draft(db: Session, data: InvoiceCreate) -> Invoice:
    customer = db.get(Customer, data.customer_id)
    if not customer:
        raise ValueError("Kunde existiert nicht")

    invoice = Invoice(
        customer=customer,
        language=data.language or customer.language,
        delivery_date=data.delivery_date,
    )
    db.add(invoice)
    for pos, item_in in enumerate(data.items, start=1):
        product = db.get(Product, item_in.product_id)
        if not product or not product.active:
            raise ValueError(f"Produkt {item_in.product_id} existiert nicht oder ist inaktiv")
        invoice.items.append(InvoiceItem(
            product_id=product.id, position=pos, description=product.name,
            quantity=item_in.quantity, unit=product.unit, unit_price=product.unit_price,
            vat_rate=product.vat_rate, line_net=money(item_in.quantity * product.unit_price),
        ))
    invoice.net_total, invoice.vat_total, invoice.gross_total = calculate_totals(invoice.items)

    db.commit()
    db.refresh(invoice)
    log_step(db, invoice.id, "CREATE", f"Entwurf angelegt, Brutto {invoice.gross_total} EUR")
    return invoice


def next_number(db: Session, prefix: str) -> str:
    """Naechste Nummer eines Nummernkreises, z.B. prefix "RE-2026-" -> "RE-2026-00006".

    SICHER BEI GLEICHZEITIGEN ZUGRIFFEN:
    """
    stmt = (update(NumberSequence)
            .where(NumberSequence.prefix == prefix)
            .values(last_value=NumberSequence.last_value + 1)
            .returning(NumberSequence.last_value))
    value = db.execute(stmt).scalar()
    if value is None:
        # Erster Aufruf fuer diesen Nummernkreis: nach der hoechsten vorhandenen Nummer weiterzaehlen
        numbers = db.scalars(select(Invoice.invoice_number).where(Invoice.invoice_number.like(f"{prefix}%")))
        existing = max((int(n[len(prefix):]) for n in numbers if n[len(prefix):].isdigit()), default=0)
        try:
            with db.begin_nested():                     # Sicherungspunkt, falls jemand gleichzeitig anlegt
                db.add(NumberSequence(prefix=prefix, last_value=existing + 1))
            value = existing + 1
        except IntegrityError:                          # war schneller -> ganz normal hochzaehlen
            value = db.execute(stmt).scalar()
    return f"{prefix}{value:05d}"


def next_invoice_number(db: Session, year: int) -> str:
    return next_number(db, f"RE-{year}-")


def finalize(db: Session, invoice: Invoice) -> Invoice:
    if invoice.status != InvoiceStatus.DRAFT:
        raise ValueError(f"Nur Entwuerfe koennen finalisiert werden (Status: {invoice.status.value})")
    today = date.today()
    if invoice.is_credit_note:
        invoice.invoice_number = next_number(db, f"ST-{today.year}-")   # eigener Nummernkreis fuer Storno
        invoice.due_date = today                                          # es wird nichts gefordert
    else:
        invoice.invoice_number = next_invoice_number(db, today.year)
        invoice.due_date = today + timedelta(days=PAYMENT_TERM_DAYS)
    invoice.issue_date = today
    if invoice.delivery_date is None:          # kein Leistungsdatum angegeben -> Rechnungsdatum
        invoice.delivery_date = today
    invoice.status = InvoiceStatus.FINALIZED
    db.commit()
    log_step(db, invoice.id, "FINALIZE", f"Nummer {invoice.invoice_number} vergeben")
    return invoice


def delete_draft(db: Session, invoice: Invoice) -> None:
    """Nur ENTWUERFE duerfen geloescht werden - sie haben noch keine Nummer und wurden nie verschickt.
    Alles andere wird storniert (GoBD: Rechnungen nicht loeschen, sondern korrigieren)."""
    if invoice.status != InvoiceStatus.DRAFT:
        raise ValueError("Nur Entwuerfe koennen geloescht werden - fertige Rechnungen bitte stornieren")
    db.delete(invoice)
    db.commit()


def _fail(db: Session, invoice: Invoice, step: str, message: str) -> None:
    """Gemeinsamer Fehlerweg: Status ERROR + Protokolleintrag mit Level ERROR."""
    invoice.status = InvoiceStatus.ERROR
    db.commit()
    log_step(db, invoice.id, step, message, level="ERROR")


def create_pdf(db: Session, invoice: Invoice) -> Invoice:
    """PDF + E-Rechnung erzeugen. Ablauf:
        1. PDF aus der Vorlage
        2. XML nach EN 16931 bauen
        3. XML gegen die offiziellen Regeln pruefen
        4. nur wenn gueltig: XML speichern und ins PDF einbetten (ZUGFeRD)
    Erfolg -> PDF_CREATED. Jeder Fehler -> ERROR + Protokolleintrag, Fehler wird weitergereicht."""
    if invoice.status not in PDF_ALLOWED:
        raise ValueError(f"PDF nur fuer finalisierte Rechnungen moeglich (Status: {invoice.status.value})")

    invoice.xml_path = None            # alte E-Rechnung gilt nicht mehr, bis die neue geprueft ist

    # 1. PDF
    try:
        pdf_path = pdf_service.render_invoice_pdf(invoice)
    except Exception as e:
        _fail(db, invoice, "PDF", f"PDF-Erzeugung fehlgeschlagen: {e}")
        raise pdf_service.PdfError(str(e)) from e
    invoice.pdf_path = str(pdf_path)
    db.commit()
    log_step(db, invoice.id, "PDF", f"PDF erstellt: {pdf_path.name}")

    # 2. + 3. XML bauen und pruefen
    xrechnung = einvoice_service.is_xrechnung(invoice)
    kind = "XRechnung" if xrechnung else "ZUGFeRD (EN 16931)"
    try:
        xml = einvoice_service.build_cii_xml(invoice)
        result = validation_service.validate_cii(xml, xrechnung)
    except Exception as e:
        _fail(db, invoice, "XML", f"E-Rechnung konnte nicht erzeugt werden: {e}")
        raise einvoice_service.EInvoiceError(str(e)) from e
    if not result.valid:
        details = "; ".join(f"{f.rule}: {f.message}" for f in result.errors[:5])
        _fail(db, invoice, "XML", f"{kind} ungueltig ({result.summary()}): {details}")
        raise einvoice_service.EInvoiceError(f"{kind} ungueltig: {details}")

    # 4. speichern + einbetten
    xml_path = einvoice_service.write_einvoice(invoice, pdf_path, xml)
    invoice.xml_path = str(xml_path)
    invoice.status = InvoiceStatus.PDF_CREATED
    db.commit()
    log_step(db, invoice.id, "XML", f"{kind} erstellt, geprueft ({result.summary()}) und ins PDF eingebettet")
    return invoice


# ======================================================================
# Versand, komplette Pipeline, Stapelverarbeitung
# ======================================================================

def _documents_ready(invoice: Invoice) -> bool:
    """PDF und gepruefte E-Rechnung liegen vor?"""
    return bool(invoice.pdf_path and invoice.xml_path
                and Path(invoice.pdf_path).is_file() and Path(invoice.xml_path).is_file())


def send(db: Session, invoice: Invoice) -> Invoice:
    """Rechnung per E-Mail verschicken. Erfolg -> SENT. Fehler -> ERROR + Protokoll."""
    if invoice.status not in (InvoiceStatus.PDF_CREATED, InvoiceStatus.ERROR) or not _documents_ready(invoice):
        raise ValueError(f"Versand erst nach PDF + E-Rechnung moeglich (Status: {invoice.status.value})")
    try:
        attempts = email_service.send_invoice(invoice)
    except Exception as e:
        _fail(db, invoice, "EMAIL", f"Versand an {invoice.customer.email} fehlgeschlagen: {e}")
        raise email_service.EmailError(str(e)) from e
    invoice.status = InvoiceStatus.SENT
    db.commit()
    note = "" if attempts == 1 else f" (im {attempts}. Versuch)"
    log_step(db, invoice.id, "EMAIL", f"Versendet an {invoice.customer.email}{note}")
    return invoice


def process(db: Session, invoice: Invoice) -> Invoice:
    """Die komplette Pipeline - und gleichzeitig der Retry:
    Es geht immer dort weiter, wo die Rechnung gerade steht.

        DRAFT ──finalize──▶ FINALIZED ──create_pdf──▶ PDF_CREATED ──send──▶ SENT
                                ▲                         ▲
        ERROR ─── fehlen PDF/XML? ┘     sonst ────────────┘ (nur noch Versand)
    """
    if invoice.status in (InvoiceStatus.SENT, InvoiceStatus.PAID, InvoiceStatus.CANCELLED):
        raise ValueError(f"Nichts zu tun (Status: {invoice.status.value})")
    if invoice.status == InvoiceStatus.DRAFT:
        finalize(db, invoice)
    if invoice.status == InvoiceStatus.FINALIZED or (
            invoice.status == InvoiceStatus.ERROR and not _documents_ready(invoice)):
        create_pdf(db, invoice)
    return send(db, invoice)


# Diese Zustaende nimmt die Stapelverarbeitung mit: alles, was noch nicht verschickt ist
BATCH_STATUSES = (InvoiceStatus.DRAFT, InvoiceStatus.FINALIZED, InvoiceStatus.PDF_CREATED, InvoiceStatus.ERROR)


def process_batch(db: Session) -> list[dict]:
    """Verarbeitet alle offenen Rechnungen nacheinander. Ein Fehler bei einer Rechnung
    haelt die anderen NICHT auf - er steht im Ergebnis und im Protokoll der Rechnung."""
    invoices = db.scalars(select(Invoice).where(Invoice.status.in_(BATCH_STATUSES)).order_by(Invoice.id)).all()
    results = []
    for invoice in invoices:
        try:
            process(db, invoice)
            results.append({"id": invoice.id, "invoice_number": invoice.invoice_number,
                            "status": invoice.status.value, "ok": True, "error": None})
        except Exception as e:
            db.rollback()
            results.append({"id": invoice.id, "invoice_number": invoice.invoice_number,
                            "status": invoice.status.value, "ok": False, "error": str(e)})
    log_step(db, None, "BATCH", f"Stapel: {sum(r['ok'] for r in results)} von {len(results)} erfolgreich")
    return results


def mark_paid(db: Session, invoice: Invoice) -> Invoice:
    if invoice.status != InvoiceStatus.SENT:
        raise ValueError(f"Nur versendete Rechnungen koennen bezahlt werden (Status: {invoice.status.value})")
    invoice.status = InvoiceStatus.PAID
    db.commit()
    log_step(db, invoice.id, "PAID", "Zahlungseingang verbucht")
    return invoice


# ======================================================================
# Stornorechnung und Kennzahlen
# ======================================================================

CANCELLABLE = {InvoiceStatus.FINALIZED, InvoiceStatus.PDF_CREATED, InvoiceStatus.SENT, InvoiceStatus.ERROR}


def cancel(db: Session, invoice: Invoice) -> Invoice:
    """Storniert eine Rechnung durch eine STORNORECHNUNG (GoBD: nie loeschen, sondern Gegenbuchung).

    - Die Stornorechnung ist ein eigenes Dokument mit eigener Nummer (ST-2026-00001),
      denselben Positionen und Betraegen und einem Verweis auf die Originalrechnung.
    - In der E-Rechnung wird daraus Typ 381 (Gutschrift) mit Bezug BT-25 auf die Original-Nummer.
    - Die Originalrechnung bekommt den Status CANCELLED.
    Rueckgabe: die neue Stornorechnung (Status FINALIZED - PDF/Versand wie bei jeder Rechnung)."""
    if invoice.is_credit_note:
        raise ValueError("Eine Stornorechnung kann nicht storniert werden")
    if invoice.status not in CANCELLABLE:
        raise ValueError(f"Stornieren nicht moeglich (Status: {invoice.status.value})"
                         + (" - Entwuerfe einfach loeschen" if invoice.status == InvoiceStatus.DRAFT else ""))

    credit = Invoice(
        customer=invoice.customer, language=invoice.language, currency=invoice.currency,
        document_type=DocumentType.CREDIT_NOTE, reference_invoice_id=invoice.id,
        delivery_date=invoice.delivery_date,
        net_total=invoice.net_total, vat_total=invoice.vat_total, gross_total=invoice.gross_total,
    )
    db.add(credit)                                 # zuerst der Sitzung bekannt machen, dann Positionen anhaengen
    for item in invoice.items:                     # Positionen 1:1 kopieren
        credit.items.append(InvoiceItem(
            product_id=item.product_id, position=item.position, description=item.description,
            quantity=item.quantity, unit=item.unit, unit_price=item.unit_price,
            vat_rate=item.vat_rate, line_net=item.line_net,
        ))
    db.commit()
    log_step(db, credit.id, "CREATE", f"Stornorechnung zu {invoice.invoice_number} angelegt")
    finalize(db, credit)

    invoice.status = InvoiceStatus.CANCELLED
    db.commit()
    log_step(db, invoice.id, "CANCEL", f"Storniert durch {credit.invoice_number}")
    return credit


def stats(db: Session, today: date | None = None) -> dict:
    """Kennzahlen fuer die Statusuebersicht."""
    today = today or date.today()
    counts = {s.value: 0 for s in InvoiceStatus}
    for status, n in db.execute(select(Invoice.status, func.count()).group_by(Invoice.status)):
        counts[status.value] = n

    def total(*statuses) -> Decimal:
        value = db.scalar(select(func.sum(Invoice.gross_total))
                          .where(Invoice.status.in_(statuses), Invoice.document_type == DocumentType.INVOICE))
        return money(Decimal(value or 0))

    overdue_invoices = db.scalars(
        select(Invoice).where(Invoice.status == InvoiceStatus.SENT, Invoice.due_date < today,
                              Invoice.document_type == DocumentType.INVOICE).order_by(Invoice.due_date)).all()
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=24)
    errors = db.scalar(select(func.count()).select_from(ProcessingLog)
                       .where(ProcessingLog.level == "ERROR", ProcessingLog.created_at >= since))
    in_error = db.scalars(select(Invoice.id).where(Invoice.status == InvoiceStatus.ERROR)).all()

    return {
        "counts": counts,
        "open_amount": total(InvoiceStatus.SENT),
        "overdue_amount": money(sum((i.gross_total for i in overdue_invoices), Decimal("0"))),
        "paid_amount": total(InvoiceStatus.PAID),
        "overdue": [{"id": i.id, "invoice_number": i.invoice_number, "customer": i.customer.name,
                     "due_date": i.due_date, "days_overdue": (today - i.due_date).days,
                     "gross_total": i.gross_total} for i in overdue_invoices],
        "errors_last_24h": errors,
        "invoices_in_error": list(in_error),
    }

"""Rechnungs-Endpunkte. Die Logik steckt in services/ der Router bleibt duenn."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Invoice
from app.schemas.invoice import BatchResult, InvoiceCreate, InvoiceRead, LogRead, ValidationRead
from app.services import einvoice_service, email_service, invoice_service, pdf_service, validation_service

router = APIRouter(prefix="/invoices", tags=["Rechnungen"])


def _run(action, db: Session, invoice: Invoice):
    """Fuehrt einen Arbeitsschritt aus und uebersetzt Fehler in passende HTTP-Antworten.
    409 = falscher Status  |  422 = E-Rechnung verletzt Regeln
    500 = PDF technisch kaputt  |  502 = Mailserver (ein fremdes System) hat versagt"""
    try:
        return action(db, invoice)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    except einvoice_service.EInvoiceError as e:
        raise HTTPException(422, f"E-Rechnung: {e}") from e
    except pdf_service.PdfError as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"PDF-Fehler: {e}") from e
    except email_service.EmailError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"E-Mail: {e}") from e


@router.post("/process-batch", response_model=list[BatchResult])
def process_batch(db: Session = Depends(get_db)):
    """STAPEL: alle offenen Rechnungen (Entwurf, finalisiert, PDF erstellt, Fehler) verarbeiten
    und verschicken. Ein Fehler bei einer Rechnung stoppt die anderen nicht."""
    return invoice_service.process_batch(db)


@router.post("", response_model=InvoiceRead, status_code=status.HTTP_201_CREATED)
def create_invoice(data: InvoiceCreate, db: Session = Depends(get_db)):
    try:
        return invoice_service.create_draft(db, data)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e


@router.get("", response_model=list[InvoiceRead])
def list_invoices(status_filter: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Invoice).order_by(Invoice.id)
    if status_filter:
        stmt = stmt.where(Invoice.status == status_filter)
    return db.scalars(stmt).all()


@router.get("/{invoice_id}", response_model=InvoiceRead)
def get_invoice(invoice_id: int, db: Session = Depends(get_db)):
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")
    return invoice


@router.get("/{invoice_id}/logs", response_model=list[LogRead])
def get_invoice_logs(invoice_id: int, db: Session = Depends(get_db)):
    return get_invoice(invoice_id, db).logs


@router.post("/{invoice_id}/finalize", response_model=InvoiceRead)
def finalize_invoice(invoice_id: int, db: Session = Depends(get_db)):
    try:
        return invoice_service.finalize(db, get_invoice(invoice_id, db))
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e


@router.get("/{invoice_id}/preview", response_class=HTMLResponse)
def preview_invoice(invoice_id: int, db: Session = Depends(get_db)):
    """HTML-Vorschau im Browser - auch fuer Entwuerfe. Ideal, um das Layout anzupassen."""
    return pdf_service.render_invoice_html(get_invoice(invoice_id, db))


@router.post("/{invoice_id}/pdf", response_model=InvoiceRead)
def create_invoice_pdf(invoice_id: int, db: Session = Depends(get_db)):
    """PDF + E-Rechnung (ZUGFeRD bzw. XRechnung) erzeugen und pruefen.
    Status -> PDF_CREATED, bei Fehler -> ERROR (Details unter /logs)."""
    return _run(invoice_service.create_pdf, db, get_invoice(invoice_id, db))


@router.get("/{invoice_id}/pdf")
def download_invoice_pdf(invoice_id: int, db: Session = Depends(get_db)):
    """Das erzeugte PDF herunterladen bzw. im Browser anzeigen."""
    invoice = get_invoice(invoice_id, db)
    if not invoice.pdf_path or not Path(invoice.pdf_path).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Noch kein PDF vorhanden - erst POST /pdf aufrufen")
    return FileResponse(invoice.pdf_path, media_type="application/pdf",
                        filename=Path(invoice.pdf_path).name, content_disposition_type="inline")


@router.get("/{invoice_id}/xml")
def download_invoice_xml(invoice_id: int, db: Session = Depends(get_db)):
    """Die E-Rechnung als XML (das liest die Buchhaltungssoftware des Kunden)."""
    invoice = get_invoice(invoice_id, db)
    if not invoice.xml_path or not Path(invoice.xml_path).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Noch keine E-Rechnung vorhanden - erst POST /pdf aufrufen")
    return FileResponse(invoice.xml_path, media_type="application/xml", filename=Path(invoice.xml_path).name)


@router.get("/{invoice_id}/validate", response_model=ValidationRead)
def validate_invoice(invoice_id: int, db: Session = Depends(get_db)):
    """Baut das XML neu und prueft es gegen EN 16931 (+ XRechnung). Aendert nichts."""
    invoice = get_invoice(invoice_id, db)
    if not invoice.invoice_number:
        raise HTTPException(status.HTTP_409_CONFLICT, "Entwurf hat noch keine Nummer - erst finalisieren")
    xrechnung = einvoice_service.is_xrechnung(invoice)
    result = validation_service.validate_cii(einvoice_service.build_cii_xml(invoice), xrechnung)
    return ValidationRead(
        profile="XRechnung 3.0" if xrechnung else "EN 16931 (ZUGFeRD)",
        valid=result.valid, summary=result.summary(),
        findings=[{"rule": f.rule, "severity": f.severity, "message": f.message} for f in result.findings],
    )


@router.post("/{invoice_id}/send", response_model=InvoiceRead)
def send_invoice(invoice_id: int, db: Session = Depends(get_db)):
    """Per E-Mail verschicken (PDF + E-Rechnung muessen vorliegen). Status -> SENT."""
    return _run(invoice_service.send, db, get_invoice(invoice_id, db))


@router.post("/{invoice_id}/process", response_model=InvoiceRead)
def process_invoice(invoice_id: int, db: Session = Depends(get_db)):
    """EIN KLICK: alle fehlenden Schritte bis zum Versand. Auch zum erneuten Versuch nach ERROR."""
    return _run(invoice_service.process, db, get_invoice(invoice_id, db))


@router.post("/{invoice_id}/cancel", response_model=InvoiceRead)
def cancel_invoice(invoice_id: int, db: Session = Depends(get_db)):
    """STORNIEREN: legt eine Stornorechnung (ST-...) an und setzt die Rechnung auf CANCELLED.
    Antwort ist die neue Stornorechnung - PDF/Versand dann wie gewohnt mit /process."""
    return _run(invoice_service.cancel, db, get_invoice(invoice_id, db))


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(invoice_id: int, db: Session = Depends(get_db)):
    """Nur Entwuerfe loeschen. Fertige Rechnungen werden storniert, nie geloescht (GoBD)."""
    _run(invoice_service.delete_draft, db, get_invoice(invoice_id, db))


@router.post("/{invoice_id}/paid", response_model=InvoiceRead)
def mark_invoice_paid(invoice_id: int, db: Session = Depends(get_db)):
    """Zahlungseingang verbuchen. Status SENT -> PAID."""
    return _run(invoice_service.mark_paid, db, get_invoice(invoice_id, db))

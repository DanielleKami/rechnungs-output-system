"""Statusuebersicht  als Daten (/stats) und als Weboberflaeche (/ui).

/stats            Kennzahlen als JSON 
/ui               Dashboard: Kennzahl-Kacheln + Rechnungsliste mit Status und Aktionen
/ui/invoices/{id} Detailseite einer Rechnung mit komplettem Protokoll
"""
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.i18n.formatting import Formatter
from app.i18n.translator import get_translator
from app.models import Invoice
from app.schemas.invoice import StatsRead, to_local
from app.services import invoice_service

router = APIRouter(tags=["Statusuebersicht"])
TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=select_autoescape())

# Status -> (deutscher Text, Symbol, Farbrolle). Farbe NIE allein: immer mit Symbol + Text.
STATUS_UI = {
    "DRAFT":       ("Entwurf",      "✎", "neutral"),
    "FINALIZED":   ("Finalisiert",  "•", "neutral"),
    "PDF_CREATED": ("PDF erstellt", "▤", "neutral"),
    "SENT":        ("Versendet",    "✉", "neutral"),
    "PAID":        ("Bezahlt",      "✓", "good"),
    "ERROR":       ("Fehler",       "⚠", "critical"),
    "CANCELLED":   ("Storniert",    "⊘", "muted"),
}


def unit_de(code: str) -> str:
    """'HUR' -> 'Std.', 'C62' -> 'Stk.' (unbekannte Codes bleiben stehen)."""
    text = get_translator("de")(f"unit_{code}")
    return code if text.startswith("unit_") else text


@router.get("/stats", response_model=StatsRead)
def get_stats(db: Session = Depends(get_db)):
    """Kennzahlen: Anzahl je Status, offene/ueberfaellige/bezahlte Betraege, Fehler der letzten 24 h."""
    return invoice_service.stats(db)


@router.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/ui")


@router.get("/ui", response_class=HTMLResponse, include_in_schema=False)
def dashboard(db: Session = Depends(get_db)):
    invoices = db.scalars(select(Invoice).order_by(Invoice.id.desc())).all()
    return env.get_template("dashboard.html").render(
        stats=invoice_service.stats(db), invoices=invoices, status_ui=STATUS_UI,
        fmt=Formatter("de"), company=get_settings(), today=date.today(),
    )


@router.get("/ui/invoices/{invoice_id}", response_class=HTMLResponse, include_in_schema=False)
def invoice_page(invoice_id: int, db: Session = Depends(get_db)):
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rechnung nicht gefunden")
    credit_notes = db.scalars(select(Invoice).where(Invoice.reference_invoice_id == invoice.id)).all()
    return env.get_template("invoice_detail.html").render(
        inv=invoice, credit_notes=credit_notes, status_ui=STATUS_UI, fmt=Formatter("de"), unit=unit_de,
        company=get_settings(), to_local=to_local, today=date.today(),
    )

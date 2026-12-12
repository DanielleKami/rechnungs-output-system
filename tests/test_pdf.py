"""Tests: Vorschau, PDF-Erzeugung, Status, Fehlerprotokoll, Formatierung."""
from datetime import date
from decimal import Decimal
from pathlib import Path

from app.i18n.formatting import Formatter
from app.models import InvoiceItem
from app.services import pdf_service
from app.services.calculation import vat_breakdown

# ---------- Rechnen & Formatieren (ohne Datenbank) ----------

def test_vat_breakdown_per_rate():
    items = [
        InvoiceItem(line_net=Decimal("100.00"), vat_rate=Decimal("19.00")),
        InvoiceItem(line_net=Decimal("50.00"), vat_rate=Decimal("7.00")),
        InvoiceItem(line_net=Decimal("200.00"), vat_rate=Decimal("19.00")),
    ]
    groups = vat_breakdown(items)
    assert [(g.rate, g.net, g.vat) for g in groups] == [
        (Decimal("19.00"), Decimal("300.00"), Decimal("57.00")),
        (Decimal("7.00"), Decimal("50.00"), Decimal("3.50")),
    ]


def test_formatter_per_language():
    de, en, fr = Formatter("de"), Formatter("en"), Formatter("fr")
    assert de.money(Decimal("1142.40")) == "1.142,40 €"
    assert en.money(Decimal("1142.40")) == "€1,142.40"
    assert fr.money(Decimal("1142.40")) == "1 142,40 €"     # kein schmales Leerzeichen
    assert de.date(date(2026, 12, 9)) == "09.12.2026"
    assert de.number(Decimal("12.500")) == "12,5"
    assert de.country("GB") == "Vereinigtes Königreich"


# ---------- Vorschau ----------

def test_preview_shows_formatted_values(client, finalized_invoice):
    html = client.get(f"/invoices/{finalized_invoice['id']}/preview").text
    assert "Rechnung RE-" in html
    assert "1.142,40" in html                    # deutsches Zahlenformat
    assert "Std." in html                        # Einheit HUR lesbar
    assert "USt. 19" in html                     # Aufschluesselung


def test_preview_in_english(client, customer, product):
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "language": "en",
        "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    html = client.get(f"/invoices/{inv['id']}/preview").text
    assert "Invoice" in html and "€120.00" in html
    assert "DRAFT" in html                       # Entwurf ist als solcher markiert


# ---------- PDF erzeugen ----------

def test_pdf_not_allowed_for_draft(client, customer, product):
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    assert client.post(f"/invoices/{inv['id']}/pdf").status_code == 409


def test_create_and_download_pdf(client, finalized_invoice, temp_output_dir):
    inv_id = finalized_invoice["id"]
    r = client.post(f"/invoices/{inv_id}/pdf")
    assert r.status_code == 200
    assert r.json()["status"] == "PDF_CREATED"
    assert r.json()["delivery_date"] == r.json()["issue_date"]   # Standard: Leistungsdatum = Rechnungsdatum

    pdf_file = Path(temp_output_dir) / f"{finalized_invoice['invoice_number']}.pdf"
    assert pdf_file.read_bytes().startswith(b"%PDF")             # echte PDF-Datei

    download = client.get(f"/invoices/{inv_id}/pdf")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"

    steps = [log["step"] for log in client.get(f"/invoices/{inv_id}/logs").json()]
    assert steps == ["CREATE", "FINALIZE", "PDF", "XML"]       # inkl. E-Rechnung


def test_download_without_pdf_gives_404(client, finalized_invoice):
    assert client.get(f"/invoices/{finalized_invoice['id']}/pdf").status_code == 404


def test_pdf_error_sets_status_error_and_logs(client, finalized_invoice, monkeypatch):
    """Wir simulieren einen Absturz der PDF-Erzeugung."""
    def kaputt(*args, **kwargs):
        raise RuntimeError("Festplatte voll")
    monkeypatch.setattr(pdf_service, "render_invoice_pdf", kaputt)

    inv_id = finalized_invoice["id"]
    r = client.post(f"/invoices/{inv_id}/pdf")
    assert r.status_code == 500
    assert client.get(f"/invoices/{inv_id}").json()["status"] == "ERROR"
    last_log = client.get(f"/invoices/{inv_id}/logs").json()[-1]
    assert last_log["level"] == "ERROR" and "Festplatte voll" in last_log["message"]


def test_retry_after_error_works(client, finalized_invoice, monkeypatch):
    """Nach einem Fehler darf man es nochmal versuchen (Status ERROR -> PDF_CREATED)."""
    def kaputt(*args, **kwargs):
        raise RuntimeError("kurzer Fehler")

    original = pdf_service.render_invoice_pdf
    monkeypatch.setattr(pdf_service, "render_invoice_pdf", kaputt)        # 1. Versuch scheitert
    client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    monkeypatch.setattr(pdf_service, "render_invoice_pdf", original)      # Fehler "behoben"
    r = client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    assert r.json()["status"] == "PDF_CREATED"


def test_explicit_delivery_date_is_kept(client, customer, product):
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "delivery_date": "2026-11-28",
        "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    inv = client.post(f"/invoices/{inv['id']}/finalize").json()
    assert inv["delivery_date"] == "2026-11-28"

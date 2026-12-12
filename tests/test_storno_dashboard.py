"""Tests: sichere Nummern, Storno, Entwuerfe loeschen, Kennzahlen, Weboberflaeche, Uhrzeiten."""
import threading
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Invoice, InvoiceStatus
from app.services import invoice_service


def _draft(client, customer, product, quantity="1"):
    return client.post("/invoices", json={"customer_id": customer["id"],
                                          "items": [{"product_id": product["id"], "quantity": quantity}]}).json()


def _finalized(client, customer, product, quantity="1"):
    inv = _draft(client, customer, product, quantity)
    return client.post(f"/invoices/{inv['id']}/finalize").json()


# ---------- Sichere Rechnungsnummern ----------

def test_numbers_are_sequential(client, customer, product):
    year = date.today().year
    numbers = [_finalized(client, customer, product)["invoice_number"] for _ in range(3)]
    assert numbers == [f"RE-{year}-00001", f"RE-{year}-00002", f"RE-{year}-00003"]


def test_numbering_continues_after_highest_existing_number(db_session, customer):
    """Umstieg auf die Zaehlertabelle: es geht nach der HOECHSTEN vorhandenen Nummer weiter."""
    year = date.today().year
    db_session.add(Invoice(customer_id=customer["id"], invoice_number=f"RE-{year}-00007",
                           status=InvoiceStatus.SENT))
    db_session.commit()
    assert invoice_service.next_invoice_number(db_session, year) == f"RE-{year}-00008"
    assert invoice_service.next_invoice_number(db_session, year) == f"RE-{year}-00009"


def test_no_duplicate_numbers_with_parallel_requests(tmp_path):
    """20 gleichzeitige Anfragen (Threads) auf eine echte Datenbankdatei -> 20 VERSCHIEDENE Nummern."""
    engine = create_engine(f"sqlite:///{tmp_path / 'parallel.db'}",
                           connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as s:                                   # Zaehler einmal anlegen
        invoice_service.next_number(s, "T-")
        s.commit()

    results, errors = [], []

    def worker():
        try:
            with Session() as s:
                number = invoice_service.next_number(s, "T-")
                s.commit()
                results.append(number)
        except Exception as e:                             # pragma: no cover - nur bei Fehlern
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    engine.dispose()                                       # Datenbankverbindungen sauber schliessen
    assert errors == []
    assert len(results) == 20 and len(set(results)) == 20  # keine doppelte Nummer
    assert sorted(results) == [f"T-{i:05d}" for i in range(2, 22)]


# ---------- Storno ----------

def test_cancel_creates_credit_note(client, customer, product, temp_output_dir):
    inv = _finalized(client, customer, product, "8")
    r = client.post(f"/invoices/{inv['id']}/cancel")
    assert r.status_code == 200
    credit = r.json()
    assert credit["document_type"] == "CREDIT_NOTE"
    assert credit["invoice_number"].startswith(f"ST-{date.today().year}-")
    assert credit["reference_invoice_id"] == inv["id"]
    assert credit["gross_total"] == inv["gross_total"]             # gleiche Betraege (positiv, Typ 381)
    assert client.get(f"/invoices/{inv['id']}").json()["status"] == "CANCELLED"

    # Stornorechnung bekommt PDF + gueltige E-Rechnung (Typ 381, Bezug auf Original)
    assert client.post(f"/invoices/{credit['id']}/pdf").status_code == 200
    xml = (Path(temp_output_dir) / f"{credit['invoice_number']}.xml").read_text(encoding="utf-8")
    assert "<ram:TypeCode>381</ram:TypeCode>" in xml
    assert f"<ram:IssuerAssignedID>{inv['invoice_number']}</ram:IssuerAssignedID>" in xml
    v = client.get(f"/invoices/{credit['id']}/validate").json()
    assert v["valid"] is True, v["findings"]

    html = client.get(f"/invoices/{credit['id']}/preview").text
    assert "Stornorechnung" in html and inv["invoice_number"] in html


def test_cancel_rules(client, customer, product):
    draft = _draft(client, customer, product)
    assert client.post(f"/invoices/{draft['id']}/cancel").status_code == 409      # Entwurf: loeschen
    inv = _finalized(client, customer, product)
    credit = client.post(f"/invoices/{inv['id']}/cancel").json()
    assert client.post(f"/invoices/{inv['id']}/cancel").status_code == 409        # schon storniert
    assert client.post(f"/invoices/{credit['id']}/cancel").status_code == 409     # Storno nicht stornieren
    steps = [log["step"] for log in client.get(f"/invoices/{inv['id']}/logs").json()]
    assert steps[-1] == "CANCEL"


def test_credit_note_email(client, customer, product, monkeypatch):
    from app.services import email_service
    sent = []
    monkeypatch.setattr(email_service, "send_message", lambda msg: sent.append(msg) or 1)
    inv = _finalized(client, customer, product)
    credit = client.post(f"/invoices/{inv['id']}/cancel").json()
    assert client.post(f"/invoices/{credit['id']}/process").json()["status"] == "SENT"
    assert sent[0]["Subject"].startswith(f"Ihre Stornorechnung {credit['invoice_number']}")
    assert inv["invoice_number"] in sent[0].get_body(preferencelist=("plain",)).get_content()


# ---------- Entwuerfe loeschen ----------

def test_delete_only_drafts(client, customer, product):
    draft = _draft(client, customer, product)
    assert client.delete(f"/invoices/{draft['id']}").status_code == 204
    assert client.get(f"/invoices/{draft['id']}").status_code == 404
    inv = _finalized(client, customer, product)
    assert client.delete(f"/invoices/{inv['id']}").status_code == 409             # GoBD: nie loeschen


# ---------- Kennzahlen ----------

def test_stats(client, db_session, customer, product):
    a = _finalized(client, customer, product)                  # 142,80 EUR
    b = _finalized(client, customer, product, "2")             # 285,60 EUR
    _draft(client, customer, product)
    for inv in (a, b):                                         # beide "versendet"
        db_session.get(Invoice, inv["id"]).status = InvoiceStatus.SENT
    db_session.commit()

    s = client.get("/stats").json()
    assert s["counts"]["SENT"] == 2 and s["counts"]["DRAFT"] == 1
    assert s["open_amount"] == "428.40"
    assert s["overdue"] == []                                  # heute noch nichts faellig

    in_30_days = date.today() + timedelta(days=30)             # 30 Tage spaeter: beide ueberfaellig
    later = invoice_service.stats(db_session, today=in_30_days)
    assert str(later["overdue_amount"]) == "428.40"
    assert [o["days_overdue"] for o in later["overdue"]] == [16, 16]


def test_stats_counts_errors(client, finalized_invoice, monkeypatch):
    from app.services import pdf_service

    def kaputt(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(pdf_service, "render_invoice_pdf", kaputt)
    client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    s = client.get("/stats").json()
    assert s["errors_last_24h"] == 1 and s["invoices_in_error"] == [finalized_invoice["id"]]


# ---------- Weboberflaeche & Uhrzeiten ----------

def test_dashboard_page(client, db_session, customer, product):
    inv = _finalized(client, customer, product)
    record = db_session.get(Invoice, inv["id"])
    record.status = InvoiceStatus.SENT
    record.due_date = date.today() - timedelta(days=3)         # ueberfaellig
    db_session.commit()
    html = client.get("/ui").text
    assert "Rechnungsübersicht" in html and inv["invoice_number"] in html
    assert "Überfällig" in html                                # Status-Marke mit Text, nicht nur Farbe
    assert client.get("/").status_code == 200                   # / leitet auf /ui weiter


def test_detail_page_shows_log(client, finalized_invoice):
    html = client.get(f"/ui/invoices/{finalized_invoice['id']}").text
    assert "Protokoll" in html and "FINALIZE" in html
    assert "8 Std." in html                                     # Einheit lesbar statt "HUR"
    assert client.get("/ui/invoices/999").status_code == 404


def test_log_times_in_german_time(client, finalized_invoice):
    created = client.get(f"/invoices/{finalized_invoice['id']}/logs").json()[0]["created_at"]
    assert created.endswith(("+01:00", "+02:00"))              # Winter- bzw. Sommerzeit

"""Tests: E-Mail-Versand, Wiederholungsversuche, Pipeline, Stapel, Zahlung."""
import socket
from email import message_from_bytes
from pathlib import Path

import pytest

from app.config import get_settings
from app.services import email_service


class FakeSMTP:
    """Falscher Brieftraeger: merkt sich jede Mail, statt sie zu verschicken.
    Mit FakeSMTP.fail_next = 2 scheitern die naechsten 2 Verbindungsversuche."""
    sent: list = []
    fail_next = 0
    attempts = 0

    def __init__(self, host, port, timeout=None):
        FakeSMTP.attempts += 1
        if FakeSMTP.fail_next > 0:
            FakeSMTP.fail_next -= 1
            raise ConnectionRefusedError("Mailserver gerade nicht erreichbar")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.fail_next, FakeSMTP.attempts = [], 0, 0
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


@pytest.fixture
def ready_invoice(client, finalized_invoice):
    """Rechnung mit PDF + E-Rechnung, bereit zum Versand."""
    return client.post(f"/invoices/{finalized_invoice['id']}/pdf").json()


def _steps(client, inv_id):
    return [log["step"] for log in client.get(f"/invoices/{inv_id}/logs").json()]


# ---------- Versand ----------

def test_send_invoice(client, ready_invoice, fake_smtp):
    r = client.post(f"/invoices/{ready_invoice['id']}/send")
    assert r.status_code == 200 and r.json()["status"] == "SENT"

    msg = fake_smtp.sent[0]
    assert msg["To"] == "Beispiel AG <einkauf@beispiel.de>"
    assert msg["Subject"].startswith(f"Ihre Rechnung {ready_invoice['invoice_number']}")
    body = msg.get_body(preferencelist=("plain",)).get_content()
    assert "1.142,40" in body                                    # Betrag im deutschen Format
    names = [p.get_filename() for p in msg.iter_attachments()]
    assert names == [f"{ready_invoice['invoice_number']}.pdf"]    # Firma: nur PDF (XML steckt drin)
    assert _steps(client, ready_invoice["id"])[-1] == "EMAIL"


def test_email_in_english(client, customer, product, fake_smtp):
    client.patch(f"/customers/{customer['id']}", json={"language": "en"})
    inv = client.post("/invoices", json={"customer_id": customer["id"],
                                         "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    client.post(f"/invoices/{inv['id']}/process")
    msg = fake_smtp.sent[0]
    assert msg["Subject"].startswith("Your invoice")
    assert "€142.80" in msg.get_body(preferencelist=("plain",)).get_content()


def test_xrechnung_gets_xml_attachment(client, product, fake_smtp):
    behoerde = client.post("/customers", json={
        "customer_number": "K-9001", "name": "Stadtverwaltung", "email": "rechnung@stadt.de",
        "street": "Rathausplatz 1", "zip_code": "35390", "city": "Giessen", "leitweg_id": "991-12345-67"}).json()
    inv = client.post("/invoices", json={"customer_id": behoerde["id"],
                                         "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    client.post(f"/invoices/{inv['id']}/process")
    msg = fake_smtp.sent[0]
    names = [p.get_filename() for p in msg.iter_attachments()]
    assert names[0].endswith(".pdf") and names[1].endswith(".xml")   # Behoerde: PDF + XML
    body = msg.get_body(preferencelist=("plain",)).get_content()
    assert "991-12345-67" in body
    assert body.index("991-12345-67") < body.index("Mit freundlichen")   # Hinweis steht vor dem Gruss


def test_send_draft_not_allowed(client, customer, product, fake_smtp):
    inv = client.post("/invoices", json={"customer_id": customer["id"],
                                         "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    assert client.post(f"/invoices/{inv['id']}/send").status_code == 409
    assert fake_smtp.sent == []


# ---------- Wiederholungsversuche & Fehler ----------

def test_retry_succeeds_on_third_attempt(client, ready_invoice, fake_smtp):
    fake_smtp.fail_next = 2                                   # 2x Fehler, dann klappt es
    r = client.post(f"/invoices/{ready_invoice['id']}/send")
    assert r.json()["status"] == "SENT"
    assert fake_smtp.attempts == 3
    last = client.get(f"/invoices/{ready_invoice['id']}/logs").json()[-1]
    assert "im 3. Versuch" in last["message"]


def test_mailserver_down_sets_error(client, ready_invoice, fake_smtp):
    fake_smtp.fail_next = 99                                  # Server bleibt weg
    r = client.post(f"/invoices/{ready_invoice['id']}/send")
    assert r.status_code == 502
    assert fake_smtp.attempts == 3                            # genau 3 Versuche, dann aufgeben
    assert client.get(f"/invoices/{ready_invoice['id']}").json()["status"] == "ERROR"
    last = client.get(f"/invoices/{ready_invoice['id']}/logs").json()[-1]
    assert last["step"] == "EMAIL" and last["level"] == "ERROR" and "3 Versuchen" in last["message"]


def test_process_resumes_after_email_error(client, ready_invoice, fake_smtp):
    """Retry: Nach einem Versandfehler macht /process nur noch den Versand - kein neues PDF."""
    fake_smtp.fail_next = 99
    client.post(f"/invoices/{ready_invoice['id']}/send")
    fake_smtp.fail_next = 0                                   # Server ist wieder da
    r = client.post(f"/invoices/{ready_invoice['id']}/process")
    assert r.json()["status"] == "SENT"
    assert _steps(client, ready_invoice["id"]).count("PDF") == 1


def test_real_smtp_connection_refused(client, ready_invoice):
    """Ohne Fake: echter Verbindungsversuch auf einen geschlossenen Port -> sauberer Fehler, kein Absturz."""
    r = client.post(f"/invoices/{ready_invoice['id']}/send")
    assert r.status_code == 502
    assert "nicht erreichbar" in r.json()["detail"]


# ---------- Ein Klick & Stapel ----------

def test_process_from_draft_to_sent(client, customer, product, fake_smtp):
    inv = client.post("/invoices", json={"customer_id": customer["id"],
                                         "items": [{"product_id": product["id"], "quantity": "2"}]}).json()
    r = client.post(f"/invoices/{inv['id']}/process")
    assert r.json()["status"] == "SENT"
    assert _steps(client, inv["id"]) == ["CREATE", "FINALIZE", "PDF", "XML", "EMAIL"]
    assert client.post(f"/invoices/{inv['id']}/process").status_code == 409   # schon versendet


def test_batch_processes_open_invoices_and_continues_after_error(client, customer, product, fake_smtp):
    ids = [client.post("/invoices", json={"customer_id": customer["id"],
                                          "items": [{"product_id": product["id"], "quantity": "1"}]}).json()["id"]
           for _ in range(3)]
    fake_smtp.fail_next = 3                                   # die 1. Rechnung scheitert (3 Versuche)
    results = client.post("/invoices/process-batch").json()
    assert [r["id"] for r in results] == ids
    assert [r["ok"] for r in results] == [False, True, True]  # Fehler stoppt die anderen nicht
    assert results[0]["status"] == "ERROR"

    results = client.post("/invoices/process-batch").json()   # 2. Lauf: nur noch die fehlerhafte
    assert [(r["id"], r["ok"], r["status"]) for r in results] == [(ids[0], True, "SENT")]


def test_mark_paid(client, ready_invoice, fake_smtp):
    assert client.post(f"/invoices/{ready_invoice['id']}/paid").status_code == 409   # noch nicht versendet
    client.post(f"/invoices/{ready_invoice['id']}/send")
    assert client.post(f"/invoices/{ready_invoice['id']}/paid").json()["status"] == "PAID"


# ---------- Echter SMTP-Weg mit dem Test-Briefkasten ----------

def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_end_to_end_with_mailcatcher(client, ready_invoice, monkeypatch, tmp_path):
    """Kein Fake: echter SMTP-Versand an den lokalen Test-Briefkasten, der die Mail als .eml speichert."""
    from scripts import mailcatcher
    port = _free_port()
    controller = mailcatcher.start(port=port, folder=tmp_path / "mails")
    monkeypatch.setattr(get_settings(), "smtp_port", port)
    try:
        assert client.post(f"/invoices/{ready_invoice['id']}/send").json()["status"] == "SENT"
    finally:
        controller.stop()

    eml = list((tmp_path / "mails").glob("*.eml"))
    assert len(eml) == 1
    msg = message_from_bytes(Path(eml[0]).read_bytes())
    assert msg["To"] == "Beispiel AG <einkauf@beispiel.de>"
    pdf = next(p for p in msg.walk() if p.get_filename())
    assert pdf.get_payload(decode=True).startswith(b"%PDF")


def test_scheduler_off_by_default():
    from app.scheduler import start_scheduler
    assert start_scheduler() is None


def test_scheduler_starts_with_cron(monkeypatch):
    from app.scheduler import start_scheduler
    monkeypatch.setattr(get_settings(), "auto_batch_cron", "0 6 * * 1-5")    # Mo-Fr 6:00
    scheduler = start_scheduler()
    try:
        job = scheduler.get_job("batch")
        assert job.next_run_time.hour == 6 and job.next_run_time.weekday() < 5
    finally:
        scheduler.shutdown(wait=False)

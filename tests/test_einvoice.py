"""Tests: E-Rechnung (XML), Pruefung gegen die offiziellen Regeln, Einbettung ins PDF."""
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from app.services import validation_service

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
}


@pytest.fixture
def behoerde(client):
    """Ein Kunde mit Leitweg-ID -> bekommt eine XRechnung."""
    return client.post("/customers", json={
        "customer_number": "K-9001", "name": "Stadtverwaltung Musterstadt", "email": "rechnung@musterstadt.de",
        "street": "Rathausplatz 1", "zip_code": "35390", "city": "Giessen", "leitweg_id": "991-12345-67",
    }).json()


def _finalized(client, customer, product, quantity="8"):
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": quantity}]}).json()
    return client.post(f"/invoices/{inv['id']}/finalize").json()


# ---------- Pruefung gegen die Regeln ----------

def test_zugferd_is_valid(client, finalized_invoice):
    v = client.get(f"/invoices/{finalized_invoice['id']}/validate").json()
    assert v["profile"] == "EN 16931 (ZUGFeRD)"
    assert v["valid"] is True, v["findings"]
    assert v["summary"].startswith("0 Fehler")


def test_xrechnung_is_valid(client, behoerde, product):
    inv = _finalized(client, behoerde, product)
    v = client.get(f"/invoices/{inv['id']}/validate").json()
    assert v["profile"] == "XRechnung 3.0"
    assert v["valid"] is True, v["findings"]
    assert v["findings"] == []                       # nicht einmal eine Warnung


def test_validator_detects_wrong_total(client, finalized_invoice, temp_output_dir):
    """Gegenprobe: Ein verfaelschtes XML MUSS als ungueltig erkannt werden."""
    client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    xml = (Path(temp_output_dir) / f"{finalized_invoice['invoice_number']}.xml").read_bytes()
    bad = xml.replace(b"<ram:GrandTotalAmount>", b"<ram:GrandTotalAmount>9")
    result = validation_service.validate_cii(bad, xrechnung=False)
    assert not result.valid
    assert "BR-CO-15" in [f.rule for f in result.errors]      # Brutto = Netto + USt.


def test_validator_detects_missing_leitweg_id(client, behoerde, product, temp_output_dir):
    inv = _finalized(client, behoerde, product)
    client.post(f"/invoices/{inv['id']}/pdf")
    xml = (Path(temp_output_dir) / f"{inv['invoice_number']}.xml").read_bytes()
    bad = xml.replace(b"<ram:BuyerReference>991-12345-67</ram:BuyerReference>", b"")
    result = validation_service.validate_cii(bad, xrechnung=True)
    assert "BR-DE-15" in [f.rule for f in result.errors]      # Leitweg-ID fehlt


# ---------- Inhalt des XML ----------

def test_xml_contains_key_fields(client, behoerde, product, temp_output_dir):
    from lxml import etree
    inv = _finalized(client, behoerde, product)
    client.post(f"/invoices/{inv['id']}/pdf")
    root = etree.parse(str(Path(temp_output_dir) / f"{inv['invoice_number']}.xml"))
    assert root.findtext(".//rsm:ExchangedDocument/ram:ID", namespaces=NS) == inv["invoice_number"]   # BT-1
    assert root.findtext(".//ram:BuyerReference", namespaces=NS) == "991-12345-67"                    # BT-10
    assert root.findtext(".//ram:GrandTotalAmount", namespaces=NS) == "1142.40"                        # BT-112
    assert "xrechnung" in root.findtext(".//ram:GuidelineSpecifiedDocumentContextParameter/ram:ID",
                                        namespaces=NS)                                                 # BT-24


# ---------- Ablauf ueber die API ----------

def test_pdf_contains_embedded_xml(client, finalized_invoice, temp_output_dir):
    r = client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    assert r.status_code == 200 and r.json()["status"] == "PDF_CREATED"
    pdf = (Path(temp_output_dir) / f"{finalized_invoice['invoice_number']}.pdf").read_bytes()
    attachments = PdfReader(BytesIO(pdf)).attachments
    assert "factur-x.xml" in attachments                      # ZUGFeRD: XML steckt im PDF

    steps = [log["step"] for log in client.get(f"/invoices/{finalized_invoice['id']}/logs").json()]
    assert steps == ["CREATE", "FINALIZE", "PDF", "XML"]


def test_download_xml(client, finalized_invoice):
    assert client.get(f"/invoices/{finalized_invoice['id']}/xml").status_code == 404   # noch keins
    client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    r = client.get(f"/invoices/{finalized_invoice['id']}/xml")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert b"CrossIndustryInvoice" in r.content


def test_invalid_einvoice_sets_error(client, finalized_invoice, monkeypatch):
    """Meldet die Pruefung Fehler, darf nichts eingebettet werden: Status ERROR + Protokoll."""
    fake = validation_service.ValidationResult(
        [validation_service.Finding("BR-TEST-1", "fatal", "absichtlich kaputt")])
    monkeypatch.setattr(validation_service, "validate_cii", lambda xml, xrechnung: fake)

    r = client.post(f"/invoices/{finalized_invoice['id']}/pdf")
    assert r.status_code == 422
    assert client.get(f"/invoices/{finalized_invoice['id']}").json()["status"] == "ERROR"
    last = client.get(f"/invoices/{finalized_invoice['id']}/logs").json()[-1]
    assert last["step"] == "XML" and last["level"] == "ERROR" and "BR-TEST-1" in last["message"]


def test_validate_draft_not_possible(client, customer, product):
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    assert client.get(f"/invoices/{inv['id']}/validate").status_code == 409

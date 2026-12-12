from decimal import Decimal

from app.models import InvoiceItem
from app.services.invoice_service import calculate_totals, money


def test_money_rounding():
    assert money(Decimal("2.345")) == Decimal("2.35")   # kaufmaennisch, nicht "banker's rounding"


def test_totals_multiple_vat_rates():
    items = [
        InvoiceItem(line_net=Decimal("100.00"), vat_rate=Decimal("19.00")),
        InvoiceItem(line_net=Decimal("50.00"), vat_rate=Decimal("7.00")),
    ]
    assert calculate_totals(items) == (Decimal("150.00"), Decimal("22.50"), Decimal("172.50"))


def test_create_and_finalize_invoice(client, customer, product):
    r = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": "8"}]})
    assert r.status_code == 201
    inv = r.json()
    assert inv["status"] == "DRAFT"
    assert inv["gross_total"] == "1142.40"          # 8 x 120 = 960 + 19 % = 1142.40

    r = client.post(f"/invoices/{inv['id']}/finalize")
    assert r.json()["status"] == "FINALIZED"
    assert r.json()["invoice_number"].endswith("-00001")

    # zweimal finalisieren darf nicht gehen
    assert client.post(f"/invoices/{inv['id']}/finalize").status_code == 409
    assert len(client.get(f"/invoices/{inv['id']}/logs").json()) == 2

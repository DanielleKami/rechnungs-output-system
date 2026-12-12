"""Tests fuer die Produktverwaltung .
Die Fixtures `client` und `product` kommen aus conftest.py."""


def test_create_product(product):
    assert product["id"] == 1
    assert product["sku"] == "BER-01"
    assert product["unit_price"] == "120.00"
    assert product["active"] is True


def test_duplicate_sku(client, product):
    r = client.post("/products", json={"sku": "BER-01", "name": "Doppelt", "unit_price": "1.00"})
    assert r.status_code == 409


def test_negative_price_rejected(client):
    r = client.post("/products", json={"sku": "X-1", "name": "Falsch", "unit_price": "-5.00"})
    assert r.status_code == 422


def test_get_product_and_404(client, product):
    assert client.get(f"/products/{product['id']}").json()["name"] == "SAP-Beratung"
    assert client.get("/products/999").status_code == 404


def test_update_price(client, product):
    r = client.patch(f"/products/{product['id']}", json={"unit_price": "135.00"})
    assert r.status_code == 200
    assert r.json()["unit_price"] == "135.00"
    assert r.json()["name"] == "SAP-Beratung"      # nicht geschickte Felder bleiben gleich


def test_update_null_for_required_field_rejected(client, product):
    r = client.patch(f"/products/{product['id']}", json={"name": None})
    assert r.status_code == 422


def test_deactivate_product(client, product):
    assert client.delete(f"/products/{product['id']}").status_code == 204
    # nicht mehr in der normalen Liste ...
    assert client.get("/products").json() == []
    # ... aber noch vorhanden und mit include_inactive sichtbar
    assert client.get(f"/products/{product['id']}").json()["active"] is False
    assert len(client.get("/products?include_inactive=true").json()) == 1
    # und wieder aktivierbar
    client.patch(f"/products/{product['id']}", json={"active": True})
    assert len(client.get("/products").json()) == 1


def test_inactive_product_cannot_be_invoiced(client, customer, product):
    client.delete(f"/products/{product['id']}")
    r = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": "1"}]})
    assert r.status_code == 400


def test_price_change_does_not_change_old_invoice(client, customer, product):
    """GoBD: Eine bestehende Rechnung darf sich durch Preisaenderungen nicht veraendern."""
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": "1"}]}).json()
    client.patch(f"/products/{product['id']}", json={"unit_price": "999.00"})
    again = client.get(f"/invoices/{inv['id']}").json()
    assert again["items"][0]["unit_price"] == "120.00"
    assert again["gross_total"] == "142.80"

def test_create_and_get_customer(client, customer):
    assert customer["id"] == 1
    r = client.get(f"/customers/{customer['id']}")
    assert r.status_code == 200
    assert r.json()["name"] == "Beispiel AG"


def test_duplicate_customer_number(client, customer):
    payload = {**customer}
    payload.pop("id")
    assert client.post("/customers", json=payload).status_code == 409


def test_update_customer(client, customer):
    r = client.patch(f"/customers/{customer['id']}", json={"city": "Hamburg"})
    assert r.json()["city"] == "Hamburg"


def test_search_customers(client, customer):
    client.post("/customers", json={
        "customer_number": "K-0002", "name": "Atelier Lumière SARL", "email": "compta@lumiere.fr",
        "street": "Rue de la République 12", "zip_code": "69002", "city": "Lyon",
        "country": "FR", "language": "fr",
    })
    assert len(client.get("/customers").json()) == 2
    # Suche im Namen, Gross-/Kleinschreibung egal
    hits = client.get("/customers", params={"q": "beispiel"}).json()
    assert [c["customer_number"] for c in hits] == ["K-0001"]
    # Suche in der Kundennummer
    hits = client.get("/customers", params={"q": "0002"}).json()
    assert [c["name"] for c in hits] == ["Atelier Lumière SARL"]
    # kein Treffer
    assert client.get("/customers", params={"q": "gibtsnicht"}).json() == []


def test_update_null_for_required_field_rejected(client, customer):
    assert client.patch(f"/customers/{customer['id']}", json={"email": None}).status_code == 422

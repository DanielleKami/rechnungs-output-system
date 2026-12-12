"""Legt 5 Testkunden (de/en/fr) und 5 Produkte in der echten Datenbank an.

Start (im Projektordner, mit aktivierter .venv):
    python -m scripts.testdaten_anlegen

Das Skript geht ueber die API (wie Swagger), damit alle Pruefungen greifen.
Es braucht dafuer keinen laufenden Server: der TestClient ruft die App direkt auf.
Mehrfach starten ist harmlos - Vorhandenes wird uebersprungen (409).
"""
import logging
import warnings

warnings.filterwarnings("ignore", message=".*httpx.*")   # harmloser Hinweis aus der Bibliothek

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

logging.getLogger("httpx").setLevel(logging.WARNING)       # keine Zeile pro Anfrage

KUNDEN = [
    {"customer_number": "K-1001", "name": "Beispiel AG", "email": "einkauf@beispiel-ag.de",
     "street": "Hauptstraße 5", "zip_code": "80331", "city": "München", "country": "DE",
     "language": "de", "vat_id": "DE811111111"},
    {"customer_number": "K-1002", "name": "Nordlicht Logistik GmbH", "email": "buchhaltung@nordlicht-logistik.de",
     "street": "Am Hafen 22", "zip_code": "20457", "city": "Hamburg", "country": "DE",
     "language": "de", "vat_id": "DE822222222"},
    {"customer_number": "K-1003", "name": "Stadtverwaltung Musterstadt", "email": "rechnungseingang@musterstadt.de",
     "street": "Rathausplatz 1", "zip_code": "35390", "city": "Gießen", "country": "DE",
     "language": "de", "leitweg_id": "991-12345-67"},          # Behoerde -> XRechnung mit Leitweg-ID
    {"customer_number": "K-2001", "name": "Thames Consulting Ltd", "email": "accounts@thames-consulting.co.uk",
     "street": "12 Baker Street", "zip_code": "NW1 6XE", "city": "London", "country": "GB",
     "language": "en"},
    {"customer_number": "K-3001", "name": "Atelier Lumière SARL", "email": "compta@atelier-lumiere.fr",
     "street": "Rue de la République 12", "zip_code": "69002", "city": "Lyon", "country": "FR",
     "language": "fr", "vat_id": "FR12345678901"},
]

PRODUKTE = [
    {"sku": "BER-SAP", "name": "SAP-Beratung", "unit": "HUR", "unit_price": "120.00", "vat_rate": "19.00",
     "description": "Beratung SAP FI/CO, Abrechnung je Stunde"},
    {"sku": "DEV-ABAP", "name": "ABAP-Entwicklung", "unit": "HUR", "unit_price": "110.00", "vat_rate": "19.00",
     "description": "Entwicklung von Erweiterungen und Formularen"},
    {"sku": "SCH-TAG", "name": "Schulung E-Rechnung (Tagessatz)", "unit": "DAY", "unit_price": "950.00",
     "vat_rate": "19.00", "description": "Inhouse-Schulung XRechnung/ZUGFeRD"},
    {"sku": "LIZ-OUT", "name": "Lizenz Output-Management (jährlich)", "unit": "C62", "unit_price": "1500.00",
     "vat_rate": "19.00"},
    {"sku": "BUCH-ER", "name": "Fachbuch E-Rechnung", "unit": "C62", "unit_price": "49.90", "vat_rate": "7.00",
     "description": "Ermäßigter Steuersatz 7 %"},
]


def anlegen(client: TestClient, pfad: str, daten: list[dict], schluessel: str) -> None:
    for eintrag in daten:
        r = client.post(pfad, json=eintrag)
        if r.status_code == 201:
            print(f"  angelegt:      {eintrag[schluessel]}  {eintrag['name']}")
        elif r.status_code == 409:
            print(f"  existiert schon: {eintrag[schluessel]}  {eintrag['name']}")
        else:
            print(f"  FEHLER {r.status_code}: {eintrag[schluessel]} -> {r.text}")


def main() -> None:
    with TestClient(app) as client:          # "with" startet die App inkl. Tabellen-Anlage
        print("Kunden:")
        anlegen(client, "/customers", KUNDEN, "customer_number")
        print("Produkte:")
        anlegen(client, "/products", PRODUKTE, "sku")
        print(f"\nIn der Datenbank: {len(client.get('/customers').json())} Kunden, "
              f"{len(client.get('/products').json())} aktive Produkte")


if __name__ == "__main__":
    main()

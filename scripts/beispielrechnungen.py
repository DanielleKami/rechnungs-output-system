"""Erzeugt vier Beispielrechnungen (DE, EN, FR + XRechnung fuer eine Behoerde) inkl. PDF und E-Rechnung.

Voraussetzung: Testdaten sind angelegt (python -m scripts.testdaten_anlegen).
Start:         python -m scripts.beispielrechnungen

Nur bestimmte Kunden:  python -m scripts.beispielrechnungen K-1003

Achtung: Jeder Start erzeugt NEUE Rechnungen mit neuen Nummern - genau wie im echten Leben.
"""
import logging
import sys
import warnings

warnings.filterwarnings("ignore", message=".*httpx.*")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

logging.getLogger("httpx").setLevel(logging.WARNING)

# (Kundennummer, [(SKU, Menge), ...], Leistungsdatum)
BEISPIELE = [
    ("K-1001", [("BER-SAP", "8"), ("DEV-ABAP", "12.5"), ("BUCH-ER", "3")], "2026-11-28"),   # 19 % und 7 %
    ("K-2001", [("SCH-TAG", "2"), ("BER-SAP", "4")], None),
    ("K-3001", [("LIZ-OUT", "1"), ("BER-SAP", "6")], None),
    ("K-1003", [("SCH-TAG", "1"), ("BUCH-ER", "10")], None),                                   # Behoerde -> XRechnung
]


def main() -> None:
    with TestClient(app) as c:
        kunden = {k["customer_number"]: k["id"] for k in c.get("/customers", params={"limit": 500}).json()}
        produkte = {p["sku"]: p["id"] for p in c.get("/products").json()}

        nur = set(sys.argv[1:])                          # z.B. {"K-1003"}; leer = alle
        for kundennr, positionen, leistungsdatum in BEISPIELE:
            if nur and kundennr not in nur:
                continue
            if kundennr not in kunden:
                print(f"Kunde {kundennr} fehlt - zuerst scripts.testdaten_anlegen starten")
                continue
            body = {"customer_id": kunden[kundennr],
                    "items": [{"product_id": produkte[sku], "quantity": menge} for sku, menge in positionen]}
            if leistungsdatum:
                body["delivery_date"] = leistungsdatum

            inv = c.post("/invoices", json=body).json()                 # 1. Entwurf
            inv = c.post(f"/invoices/{inv['id']}/finalize").json()      # 2. Nummer vergeben
            r = c.post(f"/invoices/{inv['id']}/pdf")                    # 3. PDF + E-Rechnung
            if r.status_code == 200:
                v = c.get(f"/invoices/{inv['id']}/validate").json()    # 4. Pruefergebnis anzeigen
                ergebnis = "GUELTIG" if v["valid"] else "UNGUELTIG"
                print(f"  {inv['invoice_number']}  {kundennr}  ({inv['language']})  {inv['gross_total']} EUR  "
                      f"->  .pdf + .xml  |  {v['profile']}: {ergebnis} ({v['summary']})")
            else:
                print(f"  FEHLER bei {kundennr}: {r.status_code} {r.text}")


if __name__ == "__main__":
    main()

"""Fuellt eine eigene DEMO-Datenbank mit Rechnungen in allen Zustaenden - fuer Vorfuehrung und Bildschirmfotos.

Start (PowerShell), mit eigener Demo-Datenbank:
    $env:DATABASE_URL="sqlite:///./demo.db"; $env:OUTPUT_DIR="output/demo"
    python -m scripts.demo_daten
    uvicorn app.main:app --port 8001          # danach: http://127.0.0.1:8001/ui

Sicherheit: Das Skript bricht ab, wenn die Datenbank-Adresse nicht "demo" enthaelt.
Die normale rechnungen.db wird also nie angefasst.

Ergebnis (7 Belege):
  Beispiel AG               -> versendet und bezahlt                 (Bezahlt)
  Thames Consulting (EN)    -> versendet                             (Versendet)
  Atelier Lumiere (FR)      -> versendet                             (Versendet)
  Stadtverwaltung           -> XRechnung mit Leitweg-ID, versendet   (Versendet)
  Nordlicht Logistik        -> versendet, dann storniert             (Storniert) + Stornorechnung ST-... (Versendet)
  Nordlicht Logistik        -> nur Entwurf                           (Entwurf)
  Beispiel AG               -> Mailserver-Ausfall simuliert          (Fehler)
"""
import logging
import socket
import sys
import time
import warnings

warnings.filterwarnings("ignore", message=".*httpx.*")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services import email_service  # noqa: E402
from scripts import mailcatcher  # noqa: E402
from scripts.testdaten_anlegen import KUNDEN, PRODUKTE, anlegen  # noqa: E402

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("mail.log").setLevel(logging.WARNING)     # Briefkasten nicht jede SMTP-Zeile melden lassen


def port_offen(host: str, port: int, warten: float = 5) -> bool:
    """Lauscht dort schon jemand? (z.B. der Test-Briefkasten in einem eigenen Fenster).
    Wartet bis zu `warten` Sekunden, weil das Fenster einen Moment zum Starten braucht."""
    ende = time.monotonic() + warten
    while True:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex((host, port)) == 0:
                return True
        if time.monotonic() >= ende:
            return False
        time.sleep(0.25)


def rechnung(c: TestClient, kunden: dict, produkte: dict, kundennr: str, positionen: list) -> dict:
    body = {"customer_id": kunden[kundennr],
            "items": [{"product_id": produkte[sku], "quantity": menge} for sku, menge in positionen]}
    r = c.post("/invoices", json=body)
    r.raise_for_status()
    return r.json()


def zeige(inv: dict, text: str) -> None:
    print(f"  {inv.get('invoice_number') or '(Entwurf)':<16} {inv['status']:<10} {text}")


def main() -> None:
    s = get_settings()
    if "demo" not in s.database_url:
        sys.exit(f"Abbruch: DATABASE_URL ist '{s.database_url}'. Das Demo-Skript braucht eine eigene "
                 "Demo-Datenbank, z.B. sqlite:///./demo.db - die echte Datenbank wird nicht veraendert.")

    briefkasten = None
    if not port_offen(s.smtp_host, s.smtp_port):           # kein Briefkasten da -> kurz einen eigenen starten
        briefkasten = mailcatcher.start(port=s.smtp_port)

    try:
        with TestClient(app) as c:
            print("Stammdaten:")
            anlegen(c, "/customers", KUNDEN, "customer_number")
            anlegen(c, "/products", PRODUKTE, "sku")
            kunden = {k["customer_number"]: k["id"] for k in c.get("/customers").json()}
            produkte = {p["sku"]: p["id"] for p in c.get("/products").json()}

            print("\nBelege:")
            # 1) bezahlt
            inv = rechnung(c, kunden, produkte, "K-1001", [("BER-SAP", "8"), ("DEV-ABAP", "12.5"), ("BUCH-ER", "3")])
            c.post(f"/invoices/{inv['id']}/process").raise_for_status()
            zeige(c.post(f"/invoices/{inv['id']}/paid").json(), "Beispiel AG - bezahlt")

            # 2-4) versendet in drei Sprachen, eine davon als XRechnung an eine Behoerde
            for nr, pos, text in [
                ("K-2001", [("SCH-TAG", "2"), ("BER-SAP", "4")], "Thames Consulting - englisch"),
                ("K-3001", [("LIZ-OUT", "1"), ("BER-SAP", "6")], "Atelier Lumiere - franzoesisch"),
                ("K-1003", [("SCH-TAG", "1"), ("BUCH-ER", "10")], "Stadtverwaltung - XRechnung"),
            ]:
                inv = rechnung(c, kunden, produkte, nr, pos)
                zeige(c.post(f"/invoices/{inv['id']}/process").json(), text)

            # 5) versendet, dann storniert -> Stornorechnung wird ebenfalls verschickt
            inv = rechnung(c, kunden, produkte, "K-1002", [("BER-SAP", "3")])
            c.post(f"/invoices/{inv['id']}/process").raise_for_status()
            credit = c.post(f"/invoices/{inv['id']}/cancel").json()
            zeige(c.get(f"/invoices/{inv['id']}").json(), "Nordlicht - storniert")
            zeige(c.post(f"/invoices/{credit['id']}/process").json(), "Stornorechnung dazu")

            # 6) Entwurf
            zeige(rechnung(c, kunden, produkte, "K-1002", [("DEV-ABAP", "20")]), "Nordlicht - Entwurf")

            # 7) Fehler: Mailserver-Ausfall simulieren (Port 1 = dort lauscht nie jemand)
            inv = rechnung(c, kunden, produkte, "K-1001", [("LIZ-OUT", "2")])
            alter_port, alte_pausen = s.smtp_port, email_service.RETRY_DELAYS
            s.smtp_port, email_service.RETRY_DELAYS = 1, (0, 0)
            try:
                c.post(f"/invoices/{inv['id']}/process")          # -> 502, Status ERROR
            finally:
                s.smtp_port, email_service.RETRY_DELAYS = alter_port, alte_pausen
            zeige(c.get(f"/invoices/{inv['id']}").json(), "Beispiel AG - Mailserver war weg (Fehler)")

            st = c.get("/stats").json()
            print(f"\nOffen: {st['open_amount']} EUR | Bezahlt: {st['paid_amount']} EUR | "
                  f"Fehler (24 h): {st['errors_last_24h']}")
    finally:
        if briefkasten:
            briefkasten.stop()


if __name__ == "__main__":
    main()

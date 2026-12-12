"""Startet die Stapelverarbeitung: alle offenen Rechnungen werden fertiggestellt und verschickt.

Start:  python -m scripts.versand_demo

SICHERHEIT: Das Skript verschickt nur, wenn SMTP_HOST auf den eigenen Rechner zeigt
(localhost / 127.0.0.1). Die Testkunden haben erfundene Adressen - an einen echten
Mailserver duerfen diese Mails nicht gehen.
"""
import logging
import sys
import warnings

warnings.filterwarnings("ignore", message=".*httpx.*")

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402

logging.getLogger("httpx").setLevel(logging.WARNING)
LOKAL = {"localhost", "127.0.0.1", "::1"}


def main() -> None:
    s = get_settings()
    if s.smtp_host not in LOKAL:
        print(f"ABBRUCH: SMTP_HOST ist '{s.smtp_host}'. Die Demo verschickt nur an den lokalen Test-Briefkasten.")
        sys.exit(1)
    print(f"Absender: {s.company_name} <{s.mail_from}>  |  Mailserver: {s.smtp_host}:{s.smtp_port}")
    with TestClient(app) as c:
        results = c.post("/invoices/process-batch").json()
        if not results:
            print("Keine offenen Rechnungen.")
        for r in results:
            ergebnis = "OK     " if r["ok"] else "FEHLER "
            print(f"  {ergebnis} {r['invoice_number'] or ('Entwurf ' + str(r['id']))}  -> {r['status']}"
                  + (f"  ({r['error'][:110]})" if r["error"] else ""))


if __name__ == "__main__":
    main()

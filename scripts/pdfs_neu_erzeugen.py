"""Erzeugt PDF + E-Rechnung fuer ALLE Rechnungen neu, bei denen das erlaubt ist
(Status FINALIZED, PDF_CREATED oder ERROR). Praktisch nach Aenderungen an Layout, Logo
oder Firmendaten - und um alte Rechnungen nachtraeglich mit E-Rechnung zu versehen.

Start:  python -m scripts.pdfs_neu_erzeugen
"""
import logging
import warnings

warnings.filterwarnings("ignore", message=".*httpx.*")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

logging.getLogger("httpx").setLevel(logging.WARNING)
ERLAUBT = {"FINALIZED", "PDF_CREATED", "ERROR"}


def main() -> None:
    with TestClient(app) as c:
        rechnungen = [r for r in c.get("/invoices").json() if r["status"] in ERLAUBT]
        print(f"{len(rechnungen)} Rechnung(en) werden neu erzeugt:")
        for inv in rechnungen:
            r = c.post(f"/invoices/{inv['id']}/pdf")
            if r.status_code == 200:
                v = c.get(f"/invoices/{inv['id']}/validate").json()
                ergebnis = "GUELTIG" if v["valid"] else "UNGUELTIG"
                print(f"  {inv['invoice_number']}  ->  {v['profile']}: {ergebnis} ({v['summary']})")
            else:
                print(f"  {inv['invoice_number']}  FEHLER {r.status_code}: {r.text}")


if __name__ == "__main__":
    main()

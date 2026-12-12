"""Datenbank-Migration: Stornorechnungen und Nummernkreise.

Neu:
  - Spalte invoices.document_type        (INVOICE oder CREDIT_NOTE = Stornorechnung)
  - Spalte invoices.reference_invoice_id (welche Rechnung storniert eine Stornorechnung?)
  - Tabelle number_sequences             (sichere Rechnungsnummern) -> legt create_all an

Start:  python -m scripts.migration_storno     (mehrfach starten ist harmlos)
"""
from sqlalchemy import inspect, text

from app import models  # noqa: F401  (Tabellen registrieren)
from app.database import Base, engine

NEW_COLUMNS = {
    "document_type": "VARCHAR(11) NOT NULL DEFAULT 'INVOICE'",
    "reference_invoice_id": "INTEGER REFERENCES invoices(id)",
}


def main() -> None:
    Base.metadata.create_all(bind=engine)                 # fehlende Tabellen (number_sequences)
    existing = {c["name"] for c in inspect(engine).get_columns("invoices")}
    with engine.begin() as conn:
        for name, definition in NEW_COLUMNS.items():
            if name in existing:
                print(f"Spalte invoices.{name} existiert bereits.")
            else:
                conn.execute(text(f"ALTER TABLE invoices ADD COLUMN {name} {definition}"))
                print(f"Spalte invoices.{name} angelegt.")
    print("Tabelle number_sequences:", "vorhanden" if inspect(engine).has_table("number_sequences") else "FEHLT")


if __name__ == "__main__":
    main()

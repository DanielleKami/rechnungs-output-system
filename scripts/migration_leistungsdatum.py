"""Datenbank-Migration: neue Spalte invoices.delivery_date (Leistungsdatum).

Warum ist das noetig?
  `Base.metadata.create_all()` legt nur FEHLENDE TABELLEN an. Eine neue SPALTE in einer
  schon vorhandenen Tabelle fuegt es nicht hinzu. Die bestehende rechnungen.db kennt
  delivery_date also noch nicht -> wir ergaenzen sie hier von Hand.
  (In einem groesseren Projekt uebernimmt das Werkzeug Alembic solche Aenderungen.)

Start:  python -m scripts.migration_leistungsdatum     (mehrfach starten ist harmlos)
"""
from sqlalchemy import inspect, text

from app import models  # noqa: F401  (Tabellen registrieren)
from app.database import Base, engine


def main() -> None:
    Base.metadata.create_all(bind=engine)                      # fehlende Tabellen anlegen
    columns = [c["name"] for c in inspect(engine).get_columns("invoices")]
    if "delivery_date" in columns:
        print("Spalte invoices.delivery_date existiert bereits - nichts zu tun.")
        return
    with engine.begin() as conn:                               # begin() = automatisch speichern
        conn.execute(text("ALTER TABLE invoices ADD COLUMN delivery_date DATE"))
    print("Spalte invoices.delivery_date angelegt.")


if __name__ == "__main__":
    main()

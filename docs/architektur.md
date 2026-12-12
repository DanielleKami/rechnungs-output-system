# Architektur

```
            ┌──────────────┐
 Client ───▶│ FastAPI      │  routers/   (duenn: nur HTTP, Validierung)
 (Swagger)  │  /customers  │
            │  /products   │
            │  /invoices   │
            └──────┬───────┘
                   ▼
            ┌──────────────┐
            │ services/    │  Geschaeftslogik
            │ invoice ─────┼─▶ Berechnung, Nummernkreis, Status
            │ pdf     ─────┼─▶ Jinja2-HTML ─▶ xhtml2pdf  ─▶ PDF
            │ einvoice ────┼─▶ drafthorse ─▶ CII-XML ─▶ Prüfung (Saxon) ─▶ ZUGFeRD-PDF / XRechnung
            │ email   ─────┼─▶ SMTP, 3 Versuche (lokal: scripts/mailcatcher.py)
            │ logging ─────┼─▶ ProcessingLog (Fehlerprotokoll)
            └──────┬───────┘
                   ▼
            ┌──────────────┐
            │ SQLAlchemy   │  models/  ─▶ SQLite (dev) / PostgreSQL
            └──────────────┘
```

## Status-Automat einer Rechnung

```
DRAFT ─finalize─▶ FINALIZED ─pdf─▶ PDF_CREATED ─send─▶ SENT ─▶ PAID
   │                  │                 │               
   └────────▶ CANCELLED                 └── jeder Fehler ─▶ ERROR (Log-Eintrag) ─retry─▶ vorheriger Schritt
```

## Regeln
- Router rufen Services auf, Services nie Router.
- Geld immer `Decimal`, nie `float`.
- Eine finalisierte Rechnung wird nie geaendert, nur storniert (GoBD).
- Jeder Schritt schreibt einen `ProcessingLog`-Eintrag (INFO oder ERROR).

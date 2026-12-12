# Automatisiertes Rechnungs- und Output-Management-System für das **fiktive Unternehmen** *Danielle_KAMI GmbH*

Erstellt, prüft und versendet Rechnungen automatisch: **PDF mit Firmenlogo** in **drei Sprachen**,
mit eingebetteter **E-Rechnung (ZUGFeRD / XRechnung nach EN 16931)**, **E-Mail-Versand** mit
Wiederholungsversuchen, **Fehlerprotokoll** und **Statusübersicht**.

> **Hinweis: Alle Firmen- und Kundendaten sind frei erfunden.**
> Die **Danielle_KAMI GmbH** ist ein **fiktives Unternehmen**, das es nicht gibt. Es dient nur als
> Beispiel-Absender für dieses Lern- und Demonstrationsprojekt. Anschrift, USt-IdNr., IBAN,
> Telefonnummer, E-Mail-Adressen, Kunden, Produkte und alle Rechnungen in diesem Repository sind
> **Beispieldaten ohne realen Bezug**. Die IBAN ist eine öffentlich bekannte Beispiel-IBAN und gehört
> zu keinem echten Konto. E-Mails werden standardmäßig nur an einen lokalen Test-Briefkasten
> zugestellt und verlassen den Rechner nicht.

![Rechnungsübersicht](docs/bilder/dashboard.png)

**Stack:** Python · FastAPI · SQLAlchemy 2 (SQLite, PostgreSQL-fähig) · Jinja2 + xhtml2pdf · Babel ·
drafthorse (CII-XML) · Saxon (offizielle Schematron-Prüfregeln) · SMTP · APScheduler · pytest · optional ABAP

---

##  Starten 

Voraussetzung: Python 3.11 oder neuer.

| Schritt | Was | Ergebnis |
|---|---|---|
| 1 | `setup.bat` doppelklicken (nur einmal) | Python-Umgebung `.venv`, Pakete, `.env` |
| 2 | **`start.bat`** doppelklicken | Test-Briefkasten + Server starten, Browser öffnet die Übersicht |
| oder | **`demo.bat`** doppelklicken | eigene Demo-Datenbank mit Beispiel-Belegen in allen Zuständen, Port 8001 |

Danach:

- Übersicht: <http://127.0.0.1:8000/ui>
- API mit Swagger zum Ausprobieren: <http://127.0.0.1:8000/docs>
- Verschickte Mails: Ordner `output\mails` (der Test-Briefkasten fängt alles ab, nichts verlässt den Rechner)

<details>
<summary>Ohne .bat-Dateien (PowerShell, macOS, Linux)</summary>

```powershell
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp
python -m scripts.mailcatcher     # eigenes Fenster: Test-Briefkasten auf Port 1025
uvicorn app.main:app --reload     # http://127.0.0.1:8000/ui
pytest --cov=app                  # Tests mit Abdeckung
```
</details>

---

## Was das System kann

| Funktion | Umsetzung |
|---|---|
| **Kunden & Produkte** | CRUD-API mit Suche; Produkte werden nur deaktiviert, nie gelöscht (alte Rechnungen bleiben gültig) |
| **Rechnungserstellung** | Preise werden in die Position **kopiert** (GoBD), Rundung mit `Decimal`, USt. je Steuersatz getrennt |
| **Nummernkreise** | `RE-2026-00001` / `ST-2026-00001`, lückenlos und sicher bei gleichzeitigen Zugriffen (`UPDATE … RETURNING`) |
| **PDF mit Logo** | DIN-5008-Briefbogen, alle Pflichtangaben nach § 14 UStG, Seitenzahlen, Vorschau im Browser |
| **Mehrsprachig** | Deutsch, Englisch, Französisch: Texte, Datums-, Zahlen- und Währungsformat (Babel) |
| **E-Rechnung** | ZUGFeRD (Profil EN 16931) im PDF eingebettet; **XRechnung 3.0** automatisch für Behörden mit Leitweg-ID |
| **Prüfung** | jede E-Rechnung wird vor dem Versand gegen die **offiziellen Schematron-Regeln** (CEN EN 16931, KoSIT XRechnung) geprüft |
| **E-Mail-Versand** | Text in Kundensprache, PDF als Anhang (Behörden: XML zusätzlich); 3 Versuche bei vorübergehenden Fehlern |
| **Automatik** | `POST /invoices/{id}/process` erledigt alle Schritte; Stapellauf für alle offenen; optional per Zeitplan (cron) |
| **Fehlerprotokoll & Status** | jeder Schritt mit Zeit und Ergebnis; Status von *Entwurf* bis *Bezahlt*; *Erneut versuchen* macht nur den fehlenden Schritt |
| **Storno** | Stornorechnung (Typ 381) mit Verweis auf das Original statt Löschen |
| **Übersicht** | Kennzahlen (offen, überfällig, bezahlt, Fehler), Aktionen per Klick, Detailseite mit Protokoll, Dunkelmodus |
| **SAP** | Beispiel-Report in ABAP, der eine Faktura an die API übergibt, und Feld-Mapping VBRK/VBRP → EN 16931 |

## Bilder

| Rechnung (PDF, DIN 5008) | Stornorechnung | Englische Rechnung |
|---|---|---|
| ![Rechnung](docs/bilder/rechnung_pdf.png) | ![Stornorechnung](docs/bilder/stornorechnung_pdf.png) | ![Englisch](docs/bilder/rechnung_pdf_englisch.png) |

**Fehler sichtbar machen:** Hier war der Mailserver nicht erreichbar. PDF und E-Rechnung sind fertig und geprüft,
nur der Versand fehlt. *Erneut versuchen* holt genau diesen Schritt nach.

![Detailseite mit Protokoll](docs/bilder/detail_fehler.png)

<details>
<summary>Übersicht im Dunkelmodus</summary>

![Dunkelmodus](docs/bilder/dashboard_dunkel.png)
</details>

---

## Wie eine Rechnung durchs System läuft

```
 Entwurf ──finalize──► Finalisiert ──PDF + XML + Prüfung──► PDF erstellt ──Mail──► Versendet ──► Bezahlt
    │                       │                                    │                    │
 löschen               (Fehler) ◄────────────── jeder Schritt kann scheitern ─────────┘
 erlaubt                   │                                                   stornieren
                   Erneut versuchen                                                │
                                                                     Storniert + Stornorechnung ST-…
```



## Wichtige API-Endpunkte

| Methode | Pfad | Zweck |
|---|---|---|
| `POST` | `/customers`, `/products` | Stammdaten anlegen (Suche: `GET /customers?q=…`) |
| `POST` | `/invoices` | Entwurf anlegen |
| `POST` | `/invoices/{id}/process` | **alles in einem**: Nummer → PDF → E-Rechnung → Prüfung → Mail |
| `POST` | `/invoices/process-batch` | alle offenen und fehlerhaften Rechnungen abarbeiten |
| `GET` | `/invoices/{id}/pdf` · `/xml` · `/validate` · `/logs` | Dokumente, Prüfergebnis, Protokoll |
| `POST` | `/invoices/{id}/cancel` · `/paid` | stornieren · als bezahlt markieren |
| `GET` | `/stats` | Kennzahlen für die Übersicht |


## Projektstruktur

```
├── start.bat / demo.bat      Doppelklick-Start (normal / Vorführung)
├── app/
│   ├── main.py               FastAPI-App, Router, Zeitplan
│   ├── config.py             Einstellungen aus .env (Firmendaten, SMTP, …)
│   ├── models/               Tabellen: Kunde, Produkt, Rechnung + Positionen, Protokoll, Nummernkreis
│   ├── schemas/              Ein-/Ausgabeformate der API (Pydantic)
│   ├── routers/              Endpunkte: customers, products, invoices, dashboard (/ui, /stats)
│   ├── services/             Geschäftslogik
│   │   ├── invoice_service.py     Ablauf, Nummernkreise, Storno, Kennzahlen
│   │   ├── calculation.py         Runden, USt-Aufschlüsselung
│   │   ├── pdf_service.py         HTML → PDF
│   │   ├── einvoice_service.py    CII-XML nach EN 16931, ZUGFeRD/XRechnung
│   │   ├── validation_service.py  Prüfung mit den offiziellen Regeln (eigener Prozess)
│   │   └── email_service.py       Versand mit Wiederholungsversuchen
│   ├── templates/            PDF-Layout und Weboberfläche (Jinja2)
│   ├── i18n/                 Texte de/en/fr + Formatierung
│   └── validation/           offizielle Prüfregeln (EN 16931 v1.3.x, XRechnung)
├── scripts/                  Testdaten, Demo-Daten, Migrationen, Test-Briefkasten
├── tests/                    68 Tests (pytest), > 90 % Abdeckung
├── docs/                     Architektur, Datenmodell, SAP-Mapping, Bilder
└── sap_abap/                 ABAP-Beispiel: Faktura API
```

## Qualität

- **68 automatische Tests**, über 90 % Zeilenabdeckung (`pytest --cov=app`)
- jeder Test mit eigener Datenbank im Arbeitsspeicher; Mailversand in Tests technisch ausgeschlossen
- Nebenläufigkeit getestet: 20 gleichzeitige Anfragen → 20 verschiedene, lückenlose Nummern
- alle erzeugten E-Rechnungen: **0 Fehler, 0 Warnungen** nach EN 16931 und XRechnung
- Code-Prüfung mit `ruff`


## Lizenzen der Prüfregeln

Die Dateien in `app/validation/` stammen aus den offiziellen Projekten (CEN/ConnectingEurope: EUPL 1.2,
KoSIT XRechnung: Apache 2.0). Details: [`app/validation/README.md`](app/validation/README.md).

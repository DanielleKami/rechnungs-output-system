

Ziel: zeigen, wie ein SAP-System und das Python-Rechnungssystem zusammenarbeiten.
SAP bleibt das **führende System** (Kunden, Material, Faktura). Das Python-System übernimmt den
**Output**: PDF, E-Rechnung, Prüfung, Versand, Protokoll.

```
 SAP (SD-Faktura)                         Rechnungssystem (FastAPI)
 ┌──────────────────┐   JSON über HTTP   ┌────────────────────────────────┐
 │ VBRK / VBRP      │ ─────────────────► │ POST /invoices                 │
 │ ZRE_RECHNUNG_    │                    │ POST /invoices/{id}/process    │
 │   AN_API         │ ◄───────────────── │  → Nummer, PDF, ZUGFeRD/XRech.,│
 │ (Nummer, Status) │  Nummer + Status   │    Prüfung, Mail, Protokoll    │
 └──────────────────┘                    └────────────────────────────────┘
```

## Dateien

| Datei | Inhalt |
|---|---|
| `zre_rechnung_an_api.abap` | Report: liest eine Faktura, ruft die API auf, zeigt Rechnungsnummer + Status |
| `../docs/sap_mapping.md` | Welches SAP-Feld landet in welchem API-Feld und welchem EN-16931-Feld (BT-…) |

## Ehrlicher Hinweis

Der ABAP-Code wurde **nicht in einem SAP-System ausgeführt**, weil kein Systemzugang vorhanden war.
Er nutzt nur Standardklassen (`CL_HTTP_CLIENT`, `/UI2/CL_JSON`) und Syntax ab Release 7.40.
Zum Ausprobieren eignet sich das kostenlose **ABAP Cloud Developer Trial** (Docker) oder
**SAP BTP ABAP Environment Trial**. Dort heißt der HTTP-Client `CL_WEB_HTTP_CLIENT_MANAGER`.

## Was im echten Projekt noch dazukäme

- Verbindung über eine **RFC-Destination (SM59)** statt fester URL, Zertifikat in **STRUST** (HTTPS)
- Anmeldung an der API (z. B. API-Schlüssel oder OAuth), die API hat aktuell keine
- Rechnungsnummer und Status in einer **Z-Tabelle** zur Faktura speichern
- Hintergrundjob (SM36) statt Einzelaufruf, oder Auslösung über die **Nachrichtenfindung** (NAST/BRF+)

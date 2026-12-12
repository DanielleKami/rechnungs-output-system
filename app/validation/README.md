# Offizielle Prüfregeln für E-Rechnungen

Diese Dateien sind **von den offiziellen Regeln der Normgeber geschrieben**.
Sie werden mit Saxon (`saxonche`) ausgeführt, siehe `app/services/validation_service.py`.

| Datei | Inhalt | Quelle | Version | Lizenz |
|---|---|---|---|---|
| `EN16931-CII-validation.xslt` | Geschäftsregeln der EU-Norm EN 16931 (z. B. BR-CO-15: Brutto = Netto + USt.) | EU-Kommission, github.com/ConnectingEurope/eInvoicing-EN16931 | 1.3.17 (Stand 26.10.2026, Commit b17b269) | EUPL 1.2 |
| `XRechnung-CII-validation.xsl` | Deutsche Zusatzregeln (BR-DE-..., z. B. Leitweg-ID Pflicht) | KoSIT, github.com/itplr-kosit/xrechnung-schematron | 2.6.0 (Stand 04.09.2026, Commit 7e3ddbe) | Apache 2.0 |

Die XRechnung-Regeln liegen im Original als Schematron (`.sch`) vor. Sie wurden mit dem
ISO-Schematron-Referenzwerkzeug (github.com/Schematron/schematron: `iso_dsdl_include.xsl` →
`iso_abstract_expand.xsl` → `iso_svrl_for_xslt2.xsl`) in XSLT übersetzt.

Dieselben Regelwerke verwendet auch der offizielle KoSIT-Validator. Zusätzlich prüft
drafthorse beim Erzeugen das XML gegen das XSD-Schema (Factur-X EN 16931).

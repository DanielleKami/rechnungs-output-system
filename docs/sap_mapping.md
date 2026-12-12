# Feld-Mapping SAP → Rechnungssystem → E-Rechnung

Welche Information kommt aus welcher SAP-Tabelle, wo landet sie in der API und
in welchem Feld der E-Rechnung (EN 16931, „BT“ = Business Term) erscheint sie.

## Rechnungskopf

| Bedeutung | SAP (SD) | API / Datenbank | EN 16931 |
|---|---|---|---|
| Rechnungsnummer | `VBRK-VBELN` (bzw. eigener Nummernkreis) | `invoice_number` (vom System vergeben) | BT-1 |
| Rechnungsdatum | `VBRK-FKDAT` | `issue_date` | BT-2 |
| Rechnungsart | `VBRK-FKART` (F2 / S1 Storno / G2 Gutschrift) | `document_type` INVOICE / CREDIT_NOTE | BT-3 (380 / 381) |
| Währung | `VBRK-WAERK` | `currency` | BT-5 |
| Leistungsdatum | `VBRK-FKDAT` oder Lieferdatum `LIKP-WADAT_IST` | `delivery_date` | BT-72 |
| Fälligkeit | aus Zahlungsbedingung `VBRK-ZTERM` (T052) | `due_date` (+14 Tage) | BT-9 |
| Bezug auf Originalrechnung | `VBRK-SFAKN` (stornierte Faktura) | `reference_invoice_id` | BT-25 / BT-26 |
| Leitweg-ID (Behörde) | Kundenstamm, oft Z-Feld oder `KNVV`-Zusatz | `customer.leitweg_id` | BT-10 |

## Verkäufer (eigene Firma)

| Bedeutung | SAP | API / `.env` | EN 16931 |
|---|---|---|---|
| Firmenname, Anschrift | Buchungskreis `T001` / Adresse `ADRC` | `COMPANY_NAME`, `COMPANY_STREET`, … | BT-27, BG-5 |
| USt-IdNr. | `T001-STCEG` | `COMPANY_VAT_ID` | BT-31 |
| IBAN | Hausbank `T012K` / `TIBAN` | `COMPANY_IBAN` | BT-84 |
| Kontakt | Sachbearbeiter, Kommunikationsdaten | `COMPANY_CONTACT_NAME`, `COMPANY_PHONE`, `COMPANY_EMAIL` | BT-41, BT-42, BT-43 |

## Käufer (Kunde)

| Bedeutung | SAP | API | EN 16931 |
|---|---|---|---|
| Kundennummer | `VBRK-KUNAG` (Auftraggeber) bzw. `KUNRG` (Regulierer) | `customer_number` | BT-46 |
| Name, Anschrift | `KNA1` / `ADRC` | `name`, `street`, `zip_code`, `city`, `country` | BT-44, BG-8 |
| USt-IdNr. | `KNA1-STCEG` | `vat_id` | BT-48 |
| E-Mail für Rechnungen | `ADR6-SMTP_ADDR` | `email` | BT-49 |
| Sprache | `KNA1-SPRAS` | `language` (de/en/fr) | – (steuert PDF und Mail) |

## Positionen

| Bedeutung | SAP | API | EN 16931 |
|---|---|---|---|
| Positionsnummer | `VBRP-POSNR` | Reihenfolge der `items` | BT-126 |
| Material | `VBRP-MATNR` | `product.sku` | BT-155 |
| Bezeichnung | `VBRP-ARKTX` | `product.name` (wird kopiert) | BT-153 |
| Menge | `VBRP-FKIMG` | `quantity` | BT-129 |
| Mengeneinheit | `VBRP-VRKME` → ISO-Code (`T006-ISOCODE`) | `unit` (C62, HUR, DAY) | BT-130 |
| Nettopreis | `VBRP-NETWR` / `FKIMG` bzw. Konditionen (`PRCD_ELEMENTS`) | `unit_price` (wird kopiert) | BT-146 |
| Steuersatz | Steuerkennzeichen `VBRP-MWSKZ` → Satz (`T007A`/`FTXP`) | `vat_rate` (wird kopiert) | BT-152 |

## Stolpersteine aus der Praxis

- **Mengeneinheiten:** SAP intern „ST“ / „H“, die E-Rechnung verlangt UN/ECE-Codes („C62“, „HUR“). Die Umsetzung steht in `T006-ISOCODE`, ist aber nicht immer gepflegt.
- **Führende Nullen:** `KUNNR` und `MATNR` sind intern mit Nullen aufgefüllt (`0000001001`). Vor der Übergabe `ALPHA = OUT`.
- **Storno:** In SAP ist ein Storno eine eigene Faktura (`S1`) mit Bezug `SFAKN`. Das entspricht genau der Stornorechnung Typ 381 mit BT-25 hier.
- **Rundung:** SAP rechnet die Steuer je Kondition, hier wird je Steuersatz gerundet (EN 16931, BR-CO-17). Kleine Cent-Differenzen sind möglich und müssen abgestimmt werden.

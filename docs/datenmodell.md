# Datenmodell

| Tabelle | Zweck | Wichtige Felder |
|---|---|---|
| customers | Kundenstamm | customer_number, email, language, vat_id, leitweg_id |
| products | Artikelstamm | sku, unit (UN/ECE-Code), unit_price, vat_rate |
| invoices | Rechnungskopf | invoice_number, status, document_type (Rechnung/Storno), reference_invoice_id, Daten, Summen, pdf_path, xml_path |
| invoice_items | Positionen | Kopie von Name/Preis/Steuersatz (Historie bleibt stabil) |
| processing_logs | Fehlerprotokoll / Audit | invoice_id, step, level, message, created_at (UTC) |
| number_sequences | Zähler je Nummernkreis | prefix (RE-2026-, ST-2026-), last_value |

Beziehungen: Customer 1─n Invoice 1─n InvoiceItem; Invoice 1─n ProcessingLog.

## Mapping auf EN 16931 (Auszug)
| Feld | BT-Nummer |
|---|---|
| invoice_number | BT-1 |
| issue_date | BT-2 |
| currency | BT-5 |
| due_date | BT-9 |
| customer.leitweg_id | BT-10 (Buyer reference) |
| company_vat_id | BT-31 |
| net_total | BT-109 |
| vat_total | BT-110 |
| gross_total | BT-112 |

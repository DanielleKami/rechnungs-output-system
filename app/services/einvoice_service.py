"""E-Rechnung nach EN 16931 (ZUGFeRD / Factur-X und XRechnung), Format CII.
Bibliothek: drafthorse (https://github.com/pretix/python-drafthorse)
"""
from decimal import Decimal
from pathlib import Path

from drafthorse.models.accounting import ApplicableTradeTax
from drafthorse.models.document import Document
from drafthorse.models.note import IncludedNote
from drafthorse.models.party import TaxRegistration
from drafthorse.models.payment import PaymentMeans, PaymentTerms
from drafthorse.models.tradelines import LineItem
from drafthorse.pdf import attach_xml

from app.config import get_settings
from app.models import Invoice
from app.services.calculation import vat_breakdown

# Kennungen, die im XML stehen und sagen, nach welchen Regeln die Rechnung gebaut ist
PROFILE_EN16931 = "urn:cen.eu:en16931:2017"
PROFILE_XRECHNUNG = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
BUSINESS_PROCESS = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"   # BT-23, Pflicht bei XRechnung

TYPE_INVOICE = "380"          # UNTDID 1001: 380 = Handelsrechnung
TYPE_CREDIT_NOTE = "381"      # UNTDID 1001: 381 = Gutschrift/Storno (Betraege bleiben positiv!)
PAYMENT_SEPA_TRANSFER = "58"  # UNTDID 4461: 58 = SEPA-Ueberweisung
VAT_STANDARD = "S"            # UNCL 5305: S = normaler Steuersatz (19 % / 7 %)


class EInvoiceError(Exception):
    """Die E-Rechnung konnte nicht erzeugt werden."""


def is_xrechnung(invoice: Invoice) -> bool:
    """Kunden mit Leitweg-ID (Behoerden) bekommen eine XRechnung, alle anderen ZUGFeRD EN 16931."""
    return bool(invoice.customer.leitweg_id)


def build_cii_xml(invoice: Invoice) -> bytes:
    """Baut das XML (Cross Industry Invoice) aus den Rechnungsdaten.
    Die Kommentare BT-.. / BG-.. nennen das Feld in der Norm EN 16931."""
    if not invoice.invoice_number:
        raise EInvoiceError("Rechnung hat noch keine Nummer - erst finalisieren")

    s = get_settings()
    customer = invoice.customer
    xrechnung = is_xrechnung(invoice)
    doc = Document()

    # ---------- Kontext: nach welchen Regeln? ----------
    doc.context.business_parameter.id = BUSINESS_PROCESS                                     # BT-23
    doc.context.guideline_parameter.id = PROFILE_XRECHNUNG if xrechnung else PROFILE_EN16931  # BT-24

    # ---------- Kopf ----------
    doc.header.id = invoice.invoice_number                                     # BT-1  Rechnungsnummer
    doc.header.type_code = TYPE_CREDIT_NOTE if invoice.is_credit_note else TYPE_INVOICE   # BT-3
    doc.header.issue_date_time = invoice.issue_date                            # BT-2  Rechnungsdatum
    note = IncludedNote()
    if invoice.is_credit_note:
        note.content = (f"Stornorechnung {invoice.invoice_number} zu Rechnung "
                        f"{invoice.reference_invoice.invoice_number} - {s.company_name}")       # BT-22
    else:
        note.content = f"Rechnung {invoice.invoice_number} - {s.company_name}"  # BT-22 Bemerkung
    doc.header.notes.add(note)

    # ---------- Verkaeufer (BG-4) ----------
    seller = doc.trade.agreement.seller
    seller.name = s.company_name                                               # BT-27
    seller.address.line_one = s.company_street                                 # BT-35
    seller.address.postcode = s.company_zip                                    # BT-38
    seller.address.city_name = s.company_city                                  # BT-37
    seller.address.country_id = s.company_country                              # BT-40
    seller.electronic_address.uri_ID = ("EM", s.company_email)                 # BT-34 (EM = E-Mail)
    seller.contact.person_name = s.company_contact_name                        # BT-41
    seller.contact.telephone.number = s.company_phone                          # BT-42
    seller.contact.email.address = s.company_email                             # BT-43
    seller.tax_registrations.add(TaxRegistration(id=("VA", s.company_vat_id)))  # BT-31 USt-IdNr.

    # ---------- Kaeufer (BG-7) ----------
    buyer = doc.trade.agreement.buyer
    buyer.id = customer.customer_number                                        # BT-46
    buyer.name = customer.name                                                 # BT-44
    buyer.address.line_one = customer.street                                   # BT-50
    buyer.address.postcode = customer.zip_code                                 # BT-53
    buyer.address.city_name = customer.city                                    # BT-52
    buyer.address.country_id = customer.country                                # BT-55
    buyer.electronic_address.uri_ID = ("EM", customer.email)                   # BT-49
    if customer.vat_id:
        buyer.tax_registrations.add(TaxRegistration(id=("VA", customer.vat_id)))   # BT-48
    # BT-10 Kaeuferreferenz: bei Behoerden die Leitweg-ID, sonst die Kundennummer
    doc.trade.agreement.buyer_reference = customer.leitweg_id or customer.customer_number

    # ---------- Lieferung ----------
    doc.trade.delivery.event.occurrence = invoice.delivery_date or invoice.issue_date   # BT-72

    # ---------- Positionen (BG-25) ----------
    for item in invoice.items:
        li = LineItem()
        li.document.line_id = str(item.position)                               # BT-126
        li.product.name = item.description                                     # BT-153
        li.agreement.net.amount = item.unit_price                              # BT-146 Einzelpreis netto
        li.delivery.billed_quantity = (item.quantity, item.unit)               # BT-129/130 Menge, Einheit
        li.settlement.trade_tax.type_code = "VAT"
        li.settlement.trade_tax.category_code = VAT_STANDARD                   # BT-151
        li.settlement.trade_tax.rate_applicable_percent = item.vat_rate        # BT-152
        li.settlement.monetary_summation.total_amount = item.line_net          # BT-131 Zeilensumme
        doc.trade.items.add(li)

    # ---------- Zahlung ----------
    settlement = doc.trade.settlement
    settlement.currency_code = invoice.currency                                # BT-5
    settlement.payment_reference = invoice.invoice_number                      # BT-83 Verwendungszweck
    means = PaymentMeans()
    means.type_code = PAYMENT_SEPA_TRANSFER                                    # BT-81
    means.payee_account.iban = s.company_iban                                  # BT-84
    settlement.payment_means.add(means)
    terms = PaymentTerms()
    if invoice.is_credit_note:
        terms.description = "Stornorechnung - der Betrag wird gutgeschrieben bzw. erstattet"   # BT-20
        ref = invoice.reference_invoice
        settlement.invoice_referenced_document.issuer_assigned_id = ref.invoice_number  # BT-25 storniert ...
        settlement.invoice_referenced_document.issue_date_time = ref.issue_date         # BT-26 ... vom
    else:
        terms.description = f"Zahlbar ohne Abzug bis {invoice.due_date:%d.%m.%Y}"  # BT-20
    terms.due = invoice.due_date                                               # BT-9
    settlement.terms.add(terms)

    # ---------- USt-Aufschluesselung (BG-23), eine Gruppe pro Steuersatz ----------
    for g in vat_breakdown(invoice.items):
        tax = ApplicableTradeTax()
        tax.calculated_amount = g.vat                                          # BT-117
        tax.type_code = "VAT"
        tax.basis_amount = g.net                                               # BT-116
        tax.category_code = VAT_STANDARD                                       # BT-118
        tax.rate_applicable_percent = g.rate                                   # BT-119
        settlement.trade_tax.add(tax)

    # ---------- Summen (BG-22) ----------
    total = settlement.monetary_summation
    total.line_total = invoice.net_total                                       # BT-106
    total.charge_total = Decimal("0.00")                                       # BT-108
    total.allowance_total = Decimal("0.00")                                    # BT-107
    total.tax_basis_total = invoice.net_total                                  # BT-109
    total.tax_total = (invoice.vat_total, invoice.currency)                    # BT-110
    total.grand_total = invoice.gross_total                                    # BT-112
    total.due_amount = invoice.gross_total                                     # BT-115

    try:
        # serialize() prueft das XML gleich gegen das offizielle XSD-Schema
        return doc.serialize(schema="FACTUR-X_EN16931")
    except Exception as e:
        raise EInvoiceError(f"XML ungueltig: {e}") from e


def write_einvoice(invoice: Invoice, pdf_path: str | Path, xml: bytes,
                   output_dir: str | Path | None = None) -> Path:
    """Schreibt <Nummer>.xml und bettet dasselbe XML ins PDF ein (ZUGFeRD).
    Gibt den Pfad der XML-Datei zurueck."""
    out = Path(output_dir or get_settings().output_dir)
    out.mkdir(parents=True, exist_ok=True)

    xml_path = out / f"{invoice.invoice_number}.xml"
    xml_path.write_bytes(xml)

    level = "XRECHNUNG" if is_xrechnung(invoice) else "EN 16931"
    lang = {"de": "de-DE", "en": "en-GB", "fr": "fr-FR"}.get(invoice.language, "de-DE")
    pdf_with_xml = attach_xml(Path(pdf_path).read_bytes(), xml, level=level, lang=lang)
    Path(pdf_path).write_bytes(pdf_with_xml)
    return xml_path

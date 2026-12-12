"""Rechnung -> HTML (Jinja2) -> PDF (xhtml2pdf).

"""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from xhtml2pdf import pisa

from app.config import get_settings
from app.i18n.formatting import Formatter
from app.i18n.translator import get_translator
from app.models import Invoice, InvoiceStatus
from app.services.calculation import vat_breakdown

APP_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"
env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=select_autoescape())


class PdfError(Exception):
    """Die PDF-Erzeugung ist fehlgeschlagen."""


def _logo_src(for_pdf: bool) -> str | None:
    """Fuers PDF: Dateipfad auf der Festplatte. Fuer die Browser-Vorschau: Web-Adresse /static/..."""
    logo = Path(get_settings().company_logo_path)
    if not logo.is_absolute():
        logo = APP_DIR.parent / logo                  # relativ zum Projektordner
    if not logo.is_file():
        return None
    if for_pdf:
        return str(logo)
    if logo.parent == STATIC_DIR:
        return f"/static/{logo.name}"
    return None


def format_iban(iban: str) -> str:
    """DE89370400440532013000 -> DE89 3704 0044 0532 0130 00 (Viererbloecke, besser lesbar - DIN 5008).
    Nur fuer den Ausdruck; im XML steht die IBAN ohne Leerzeichen."""
    compact = iban.replace(" ", "").upper()
    return " ".join(compact[i:i + 4] for i in range(0, len(compact), 4))


def render_invoice_html(invoice: Invoice, for_pdf: bool = False) -> str:
    t = get_translator(invoice.language)

    def unit(code: str) -> str:
        """UN/ECE-Code -> lesbarer Text ('HUR' -> 'Std.'); unbekannte Codes bleiben stehen."""
        text = t(f"unit_{code}")
        return code if text == f"unit_{code}" else text

    return env.get_template("invoice.html").render(
        invoice=invoice,
        customer=invoice.customer,
        company=get_settings(),
        t=t,
        unit=unit,
        fmt=Formatter(invoice.language, invoice.currency),
        vat_groups=vat_breakdown(invoice.items),
        logo_src=_logo_src(for_pdf),
        css=(TEMPLATE_DIR / "invoice.css").read_text(encoding="utf-8"),
        is_draft=invoice.status == InvoiceStatus.DRAFT,
        doc_title=t("credit_note") if invoice.is_credit_note else t("invoice"),
        for_pdf=for_pdf,
        iban=format_iban(get_settings().company_iban),
    )


def render_invoice_pdf(invoice: Invoice, output_dir: str | Path | None = None) -> Path:
    if not invoice.invoice_number:
        raise PdfError("Rechnung hat noch keine Nummer - erst finalisieren")

    html = render_invoice_html(invoice, for_pdf=True)
    out = Path(output_dir or get_settings().output_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{invoice.invoice_number}.pdf"

    with open(target, "wb") as fh:
        result = pisa.CreatePDF(html, dest=fh, encoding="utf-8")
    if result.err:
        target.unlink(missing_ok=True)                 # kein halbfertiges PDF liegen lassen
        raise PdfError(f"xhtml2pdf meldet {result.err} Fehler")
    return target

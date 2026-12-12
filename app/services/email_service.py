"""Rechnung per E-Mail verschicken (SMTP).

"""
import smtplib
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

from app.config import get_settings
from app.i18n.formatting import Formatter
from app.i18n.translator import get_translator
from app.models import Invoice

# Wartezeit vor dem 2. und 3. Versuch (Sekunden). Tests setzen das auf (0, 0).
RETRY_DELAYS = (2, 5)

# Fehler, bei denen sich ein neuer Versuch lohnt (Server kurz weg, Netz wackelt).
TEMPORARY_ERRORS = (
    smtplib.SMTPServerDisconnected,  # Verbindung waehrend des Sendens abgebrochen
    smtplib.SMTPConnectError,        # Server hat die Verbindung abgelehnt
    OSError,                         # Netzwerkfehler, z.B. ConnectionRefusedError (Server laeuft nicht), Timeout
)


class EmailError(Exception):
    """Die Rechnung konnte nicht verschickt werden."""


def build_message(invoice: Invoice) -> EmailMessage:
    s = get_settings()
    t = get_translator(invoice.language)
    fmt = Formatter(invoice.language, invoice.currency)
    customer = invoice.customer

    values = {
        "number": invoice.invoice_number,
        "company": s.company_name,
        "amount": fmt.money(invoice.gross_total),
        "due": fmt.date(invoice.due_date),
        "leitweg": customer.leitweg_id or "",
        "reference": invoice.reference_invoice.invoice_number if invoice.is_credit_note else "",
    }
    kind = "_credit" if invoice.is_credit_note else ""          # Stornorechnung 
    body = t(f"email_body{kind}").format(**values)
    if customer.leitweg_id:                     # Hinweis auf die XRechnung VOR dem Gruss 
        paragraphs = body.split("\n\n")
        paragraphs.insert(-1, t("email_body_xrechnung").format(**values))
        body = "\n\n".join(paragraphs)

    msg = EmailMessage()
    msg["Subject"] = t(f"email_subject{kind}").format(**values)
    msg["From"] = formataddr((s.company_name, s.mail_from))      # "Danielle_KAMI GmbH <rechnung@dk.de>"
    msg["To"] = formataddr((customer.name, customer.email))
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=s.mail_from.split("@")[-1])
    msg.set_content(body)

    pdf = Path(invoice.pdf_path)
    msg.add_attachment(pdf.read_bytes(), maintype="application", subtype="pdf", filename=pdf.name)
    if customer.leitweg_id and invoice.xml_path:                   # Behoerde: XRechnung extra als XML
        xml = Path(invoice.xml_path)
        msg.add_attachment(xml.read_bytes(), maintype="application", subtype="xml", filename=xml.name)
    return msg


def send_message(msg: EmailMessage) -> int:
    """Liefert die Mail aus. Gibt die Anzahl der benoetigten Versuche zurueck.
    Voruebergehende Fehler -> bis zu 3 Versuche. Dauerhafte Fehler (z.B. falsches Passwort,
    Empfaenger abgelehnt) -> sofort abbrechen, ein neuer Versuch wuerde nichts aendern."""
    s = get_settings()
    attempts = len(RETRY_DELAYS) + 1
    for attempt in range(1, attempts + 1):
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout) as smtp:
                if s.smtp_use_tls:
                    smtp.starttls()                                  # Verbindung verschluesseln
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
            return attempt
        except TEMPORARY_ERRORS as e:
            if attempt == attempts:
                raise EmailError(f"Mailserver {s.smtp_host}:{s.smtp_port} nach {attempts} Versuchen "
                                 f"nicht erreichbar ({type(e).__name__}: {e})") from e
            time.sleep(RETRY_DELAYS[attempt - 1])
        except smtplib.SMTPException as e:
            raise EmailError(f"Mailserver hat abgelehnt ({type(e).__name__}: {e})") from e
    raise EmailError("unerreichbar")   # nur zur Sicherheit, wird nie erreicht


def send_invoice(invoice: Invoice) -> int:
    return send_message(build_message(invoice))

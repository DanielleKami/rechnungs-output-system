"""Tests: IBAN-Darstellung, Demo-Skript-Schutz, Startseite."""
import pytest

from app.services.pdf_service import format_iban, render_invoice_html


def test_iban_in_four_blocks():
    assert format_iban("DE89370400440532013000") == "DE89 3704 0044 0532 0130 00"
    assert format_iban("de89 3704 0044 0532 0130 00") == "DE89 3704 0044 0532 0130 00"   # schon formatiert


def test_pdf_shows_grouped_iban_but_xml_keeps_it_compact(finalized_invoice, db_session):
    from app.config import get_settings
    from app.models import Invoice
    from app.services.einvoice_service import build_cii_xml

    iban = get_settings().company_iban.replace(" ", "")
    invoice = db_session.get(Invoice, finalized_invoice["id"])
    assert format_iban(iban) in render_invoice_html(invoice)          # PDF: Viererbloecke
    assert f"<ram:IBANID>{iban}</ram:IBANID>" in build_cii_xml(invoice).decode()   # XML: ohne Leerzeichen


def test_demo_script_refuses_real_database(monkeypatch):
    from app.config import get_settings
    from scripts import demo_daten

    monkeypatch.setattr(get_settings(), "database_url", "sqlite:///./rechnungen.db")
    with pytest.raises(SystemExit, match="Demo-Datenbank"):
        demo_daten.main()


def test_start_page_redirects_to_dashboard(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/ui"


def test_start_helper_detects_ports():
    import socket

    from scripts import bereit

    with socket.socket() as server:                 # ein einfacher "Dienst", der auf einem freien Port lauscht
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert bereit.main(["offen", str(port)]) == 0
    assert bereit.main(["offen", str(port)]) == 1   # Dienst beendet -> Port frei
    assert bereit.warte_auf_server(port, sekunden=0.3, pause=0.1) is False
    assert bereit.main(["falsch"]) == 2


def test_demo_script_creates_all_states(client, db_session, monkeypatch, tmp_path):
    """Der Demo-Lauf komplett: eigener Briefkasten auf einem freien Port, Mails in einen Wegwerf-Ordner.
    Die Datenbank kommt aus der Test-Fixture (client), die echte wird nie beruehrt."""
    import socket

    from app.config import get_settings
    from scripts import demo_daten, mailcatcher

    with socket.socket() as s:                       # freien Port suchen
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    settings = get_settings()
    monkeypatch.setattr(settings, "database_url", "sqlite:///./demo.db")    # nur fuer die Sicherheitspruefung
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", port)
    monkeypatch.setattr(demo_daten, "port_offen", lambda host, port: False)
    monkeypatch.setattr("app.main.engine", db_session.get_bind())   # Programmstart legt Tabellen nur in der Test-DB an
    real_start = mailcatcher.start
    monkeypatch.setattr(mailcatcher, "start",
                        lambda port: real_start(host="127.0.0.1", port=port, folder=tmp_path / "mails"))

    demo_daten.main()

    states = sorted(i["status"] for i in client.get("/invoices").json())
    assert states == sorted(["PAID", "SENT", "SENT", "SENT", "CANCELLED", "SENT", "DRAFT", "ERROR"])
    assert len(list((tmp_path / "mails").glob("*.eml"))) == 6          # 5 Rechnungen + 1 Stornorechnung
    assert settings.smtp_port == port                                    # simulierte Stoerung wieder aufgehoben

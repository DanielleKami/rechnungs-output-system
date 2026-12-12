"""Jeder Test bekommt eine frische In-Memory-Datenbank."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()          # Verbindung zur Test-Datenbank wirklich schliessen


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def customer(client):
    return client.post("/customers", json={
        "customer_number": "K-0001", "name": "Beispiel AG", "email": "einkauf@beispiel.de",
        "street": "Hauptstr. 5", "zip_code": "80331", "city": "Muenchen", "language": "de",
    }).json()


@pytest.fixture
def product(client):
    return client.post("/products", json={
        "sku": "BER-01", "name": "SAP-Beratung", "unit": "HUR", "unit_price": "120.00", "vat_rate": "19.00",
    }).json()


@pytest.fixture(autouse=True)
def temp_output_dir(tmp_path, monkeypatch):
    """autouse = fuer JEDEN Test automatisch: PDFs landen in einem Wegwerf-Ordner,
    nie im echten output/-Ordner."""
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "output_dir", str(tmp_path))
    return tmp_path


@pytest.fixture
def finalized_invoice(client, customer, product):
    """Eine finalisierte Rechnung: 8 Std. SAP-Beratung a 120 EUR."""
    inv = client.post("/invoices", json={
        "customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": "8"}]}).json()
    return client.post(f"/invoices/{inv['id']}/finalize").json()


@pytest.fixture(autouse=True)
def no_real_email(monkeypatch):
    """SICHERHEIT fuer JEDEN Test: Der Mailserver zeigt auf einen geschlossenen Port auf dem
    eigenen Rechner. Selbst wenn ein Test vergisst, den Versand zu ersetzen, geht nie eine echte Mail raus.
    Ausserdem keine Wartezeiten zwischen den Versuchen."""
    from app.config import get_settings
    from app.services import email_service
    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(s, "smtp_port", 1)
    monkeypatch.setattr(s, "smtp_user", "")
    monkeypatch.setattr(s, "smtp_use_tls", False)
    monkeypatch.setattr(s, "smtp_timeout", 2)
    monkeypatch.setattr(email_service, "RETRY_DELAYS", (0, 0))

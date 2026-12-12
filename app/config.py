"""Zentrale Konfiguration. Liest Werte aus .env (siehe .env.example)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Rechnungssystem"
    database_url: str = "sqlite:///./rechnungen.db"

    company_name: str = "Muster GmbH"
    company_street: str = "Musterstrasse 1"
    company_zip: str = "10115"
    company_city: str = "Berlin"
    company_country: str = "DE"
    company_vat_id: str = "DE123456789"
    company_iban: str = "DE02120300000000202051"
    company_email: str = "rechnung@muster.de"
    # Ansprechpartner - fuer XRechnung Pflicht (BT-41, BT-42, BT-43)
    company_contact_name: str = "Danielle Kami"
    company_phone: str = "+49 641 0000000"
    company_logo_path: str = "app/static/logo.svg"

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    mail_from: str = "rechnung@muster.de"
    smtp_timeout: int = 15                 # Sekunden, bis ein Verbindungsversuch aufgegeben wird

    # Automatische Stapelverarbeitung. Leer = aus.
    # Format wie bei cron: "Minute Stunde Tag Monat Wochentag", z.B. "0 6 * * 1-5" = Mo-Fr um 6:00
    auto_batch_cron: str = ""

    output_dir: str = "output"


@lru_cache
def get_settings() -> Settings:
    return Settings()

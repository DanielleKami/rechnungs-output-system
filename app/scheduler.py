"""Automatische Stapelverarbeitung nach Zeitplan.

Ist in .env z.B.  AUTO_BATCH_CRON=0 6 * * 1-5  gesetzt, verarbeitet und verschickt der Server
jeden Werktag um 6:00 Uhr alle offenen Rechnungen - ohne dass jemand etwas anklicken muss.
Leer (Standard) = aus.
"""
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import get_settings
from app.database import SessionLocal

logger = logging.getLogger("rechnung")
TIMEZONE = "Europe/Berlin"


def run_batch() -> None:
    """Wird vom Zeitplan aufgerufen. Eigene Datenbank-Session, weil keine HTTP-Anfrage dahintersteht."""
    from app.services.invoice_service import process_batch  # spaet importieren: vermeidet Kreis-Importe
    db = SessionLocal()
    try:
        results = process_batch(db)
        logger.info("Zeitplan-Stapel fertig: %s von %s erfolgreich", sum(r["ok"] for r in results), len(results))
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler | None:
    cron = get_settings().auto_batch_cron.strip()
    if not cron:
        return None
    scheduler = BackgroundScheduler(timezone=TIMEZONE)
    scheduler.add_job(run_batch, CronTrigger.from_crontab(cron, timezone=TIMEZONE), id="batch",
                      max_instances=1, coalesce=True)          # nie zwei Stapel gleichzeitig
    scheduler.start()
    logger.info("Automatischer Stapel aktiv: '%s' (%s)", cron, TIMEZONE)
    return scheduler

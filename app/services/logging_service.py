"""Einheitliches Fehlerprotokoll: in die DB UND in die Konsole schreiben."""
import logging

from sqlalchemy.orm import Session

from app.models import ProcessingLog

logger = logging.getLogger("rechnung")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def log_step(db: Session, invoice_id: int | None, step: str, message: str, level: str = "INFO") -> None:
    getattr(logger, level.lower(), logger.info)(f"[invoice={invoice_id}] {step}: {message}")
    db.add(ProcessingLog(invoice_id=invoice_id, step=step, level=level, message=message))
    db.commit()

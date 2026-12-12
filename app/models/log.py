from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ProcessingLog(Base):
    """Fehlerprotokoll + Audit-Trail: jeder Verarbeitungsschritt schreibt hier einen Eintrag."""
    __tablename__ = "processing_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"))
    step: Mapped[str] = mapped_column(String(50))     # z.B. FINALIZE, PDF, XML, EMAIL
    level: Mapped[str] = mapped_column(String(10))    # INFO | WARNING | ERROR
    message: Mapped[str] = mapped_column(Text)
    # Gespeichert wird immer UTC (Weltzeit) - so wie SQLite es auch vorher schon getan hat.
    # Fuer die Anzeige rechnet schemas/invoice.py in deutsche Zeit um.
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

    invoice = relationship("Invoice", back_populates="logs")

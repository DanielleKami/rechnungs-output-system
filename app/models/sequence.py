from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class NumberSequence(Base):
    """Zaehler fuer Rechnungsnummern - eine Zeile pro Nummernkreis.

        prefix          last_value
        RE-2026-        5             -> naechste Rechnung: RE-2026-00006
        ST-2026-        1             -> naechste Stornorechnung: ST-2026-00002

    Warum eine eigene Tabelle? Siehe invoice_service.next_number()."""
    __tablename__ = "number_sequences"

    prefix: Mapped[str] = mapped_column(String(20), primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0)

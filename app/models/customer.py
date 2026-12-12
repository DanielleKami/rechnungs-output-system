from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_number: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(200))
    street: Mapped[str] = mapped_column(String(200))
    zip_code: Mapped[str] = mapped_column(String(20))
    city: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2), default="DE")       # ISO 3166-1
    language: Mapped[str] = mapped_column(String(2), default="de")      # Rechnungssprache
    vat_id: Mapped[str | None] = mapped_column(String(30))              # USt-IdNr.
    leitweg_id: Mapped[str | None] = mapped_column(String(50))          # Pflicht fuer XRechnung an Behoerden

    invoices = relationship("Invoice", back_populates="customer")

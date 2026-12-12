from decimal import Decimal

from sqlalchemy import Boolean, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(1000))
    unit: Mapped[str] = mapped_column(String(10), default="C62")   # UN/ECE-Code: C62=Stueck, HUR=Stunde
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))     # Netto. Geld IMMER als Decimal!
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("19.00"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

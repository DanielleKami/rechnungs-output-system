"""Formulare (Pydantic-Schemas) fuer Produkte."""
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductBase(BaseModel):
    sku: str = Field(min_length=1, max_length=50)          # Artikelnummer, eindeutig
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    unit: str = Field(default="C62", max_length=10)        # UN/ECE-Code: C62=Stueck, HUR=Stunde, DAY=Tag
    unit_price: Decimal = Field(ge=0, decimal_places=2)    # Nettopreis, nie negativ
    vat_rate: Decimal = Field(default=Decimal("19.00"), ge=0, le=100)
    active: bool = True


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    """Alle Felder optional -> nur das Geschickte wird geaendert (PATCH).
    Die SKU fehlt absichtlich: eine Artikelnummer aendert man nicht, sonst
    passen alte Rechnungen und Fremdsysteme (z.B. SAP) nicht mehr zusammen."""
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    unit: str | None = Field(default=None, max_length=10)
    unit_price: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    vat_rate: Decimal | None = Field(default=None, ge=0, le=100)
    active: bool | None = None

    @field_validator("name", "unit", "unit_price", "vat_rate", "active")
    @classmethod
    def not_null(cls, value):
        # "Feld weglassen" ist erlaubt, aber {"name": null} nicht -
        # sonst wuerde ein Pflichtfeld in der Datenbank leer.
        if value is None:
            raise ValueError("darf nicht null sein - Feld einfach weglassen")
        return value


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)
    id: int

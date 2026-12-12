"""Pydantic-Schemas."""
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CustomerBase(BaseModel):
    customer_number: str = Field(max_length=20)
    name: str
    email: EmailStr
    street: str
    zip_code: str
    city: str
    country: str = Field(default="DE", min_length=2, max_length=2)
    language: str = Field(default="de", pattern="^(de|en|fr)$")
    vat_id: str | None = None
    leitweg_id: str | None = None


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    """Alle Felder optional -> PATCH-Semantik."""
    name: str | None = None
    email: EmailStr | None = None
    street: str | None = None
    zip_code: str | None = None
    city: str | None = None
    country: str | None = None
    language: str | None = Field(default=None, pattern="^(de|en|fr)$")
    vat_id: str | None = None
    leitweg_id: str | None = None

    @field_validator("name", "email", "street", "zip_code", "city", "country", "language")
    @classmethod
    def not_null(cls, value):
        # Pflichtfelder duerfen weggelassen, aber nicht auf null gesetzt werden.
        if value is None:
            raise ValueError("darf nicht null sein - Feld einfach weglassen")
        return value


class CustomerRead(CustomerBase):
    model_config = ConfigDict(from_attributes=True)
    id: int

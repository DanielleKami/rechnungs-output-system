
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Customer
from app.schemas.customer import CustomerCreate, CustomerRead, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["Kunden"])


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(data: CustomerCreate, db: Session = Depends(get_db)):
    exists = db.scalar(select(Customer).where(Customer.customer_number == data.customer_number))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "Kundennummer existiert bereits")
    customer = Customer(**data.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


@router.get("", response_model=list[CustomerRead])
def list_customers(q: str | None = None, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    """Alle Kunden. Mit ?q=beispiel nur die, deren Name oder Kundennummer den Text enthaelt
    (Gross-/Kleinschreibung egal)."""
    stmt = select(Customer).order_by(Customer.customer_number)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(or_(Customer.name.ilike(pattern), Customer.customer_number.ilike(pattern)))
    return db.scalars(stmt.offset(skip).limit(limit)).all()


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kunde nicht gefunden")
    return customer


@router.patch("/{customer_id}", response_model=CustomerRead)
def update_customer(customer_id: int, data: CustomerUpdate, db: Session = Depends(get_db)):
    customer = get_customer(customer_id, db)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    db.commit()
    db.refresh(customer)
    return customer


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(customer_id: int, db: Session = Depends(get_db)):
    customer = get_customer(customer_id, db)
    if customer.invoices:
        raise HTTPException(status.HTTP_409_CONFLICT, "Kunde hat Rechnungen und kann nicht geloescht werden")
    db.delete(customer)
    db.commit()

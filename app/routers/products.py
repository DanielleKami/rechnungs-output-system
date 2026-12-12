"""Empfang fuer Produkte. """
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Product
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate

router = APIRouter(prefix="/products", tags=["Produkte"])


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Product).where(Product.sku == data.sku)):
        raise HTTPException(status.HTTP_409_CONFLICT, "SKU existiert bereits")
    product = Product(**data.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.get("", response_model=list[ProductRead])
def list_products(include_inactive: bool = False, db: Session = Depends(get_db)):
    """Standard: nur aktive Produkte. Mit ?include_inactive=true auch die deaktivierten."""
    stmt = select(Product).order_by(Product.sku)
    if not include_inactive:
        stmt = stmt.where(Product.active.is_(True))
    return db.scalars(stmt).all()


@router.get("/{product_id}", response_model=ProductRead)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Produkt nicht gefunden")
    return product


@router.patch("/{product_id}", response_model=ProductRead)
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db)):
    product = get_product(product_id, db)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_product(product_id: int, db: Session = Depends(get_db)):
    """Soft-Delete: Das Produkt wird nur deaktiviert, nicht geloescht.
    So bleiben alte Rechnungen vollstaendig, und es kann wieder aktiviert werden
    (PATCH mit {"active": true})."""
    product = get_product(product_id, db)
    product.active = False
    db.commit()

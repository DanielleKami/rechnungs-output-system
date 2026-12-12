"""Einstiegspunkt. Start: uvicorn app.main:app --reload  ->  http://127.0.0.1:8000/docs"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (registriert alle Tabellen)
from app.config import get_settings
from app.database import Base, engine
from app.routers import customers, dashboard, invoices, products
from app.scheduler import start_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    # create_all legt fehlende Tabellen an; neue Spalten kommen ueber scripts/migration_*.py.
    Base.metadata.create_all(bind=engine)
    scheduler = start_scheduler()          # nur aktiv, wenn AUTO_BATCH_CRON gesetzt ist
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title=get_settings().app_name, version="1.0.0", lifespan=lifespan)
app.include_router(customers.router)
app.include_router(products.router)
app.include_router(invoices.router)
app.include_router(dashboard.router)
# Logo & Co. fuer die HTML-Vorschau unter /static/... erreichbar machen
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok"}

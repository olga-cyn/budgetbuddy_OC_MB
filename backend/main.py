from typing import List, Optional
from datetime import date
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import models
import schemas
from database import engine, get_db, SessionLocal

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="BudgetBuddy API",
    description="API aplikacji do zarządzania budżetem osobistym (Etap 1 - szkielet)",
    version="0.1.0",
)

# Umożliwia bezpośrednie odpytywanie API z plików HTML/JS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def seed_default_categories():
    db = SessionLocal()
    try:
        if db.query(models.Category).count() == 0:
            defaults = [
                models.Category(name="Jedzenie", type="expense"),
                models.Category(name="Transport", type="expense"),
                models.Category(name="Mieszkanie", type="expense"),
                models.Category(name="Rozrywka", type="expense"),
                models.Category(name="Zdrowie", type="expense"),
                models.Category(name="Wynagrodzenie", type="income"),
                models.Category(name="Inne", type="expense"),
            ]
            db.add_all(defaults)
            db.commit()
    finally:
        db.close()


seed_default_categories()


@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok", "project": "BudgetBuddy", "stage": 1}


@app.get("/api/categories", response_model=List[schemas.CategoryResponse], tags=["Categories"])
def list_categories(db: Session = Depends(get_db)):
    return db.query(models.Category).all()


@app.get("/api/transactions", response_model=List[schemas.TransactionResponse], tags=["Transactions"])
def list_transactions(
    category_id: Optional[int] = None,
    type: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    db: Session = Depends(get_db),
):
    query = db.query(models.Transaction)
    if category_id:
        query = query.filter(models.Transaction.category_id == category_id)
    if type:
        query = query.filter(models.Transaction.type == type)
    if date_from:
        query = query.filter(models.Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(models.Transaction.transaction_date <= date_to)
    return query.order_by(models.Transaction.transaction_date.desc()).all()


@app.post(
    "/api/transactions",
    response_model=schemas.TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Transactions"],
)
def create_transaction(payload: schemas.TransactionCreate, db: Session = Depends(get_db)):
    # W Etapie 2 user_id=1 zostanie zastąpione ID zalogowanego użytkownika z JWT
    tx = models.Transaction(user_id=1, **payload.model_dump())
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


@app.get("/api/analytics/forecast", tags=["Data Science (Etap 5)"])
def forecast_stub():
    return {"message": "Endpoint prognozy wydatków - do implementacji w Etapie 5"}


@app.get("/api/analytics/anomalies", tags=["Data Science (Etap 5)"])
def anomalies_stub():
    return {"message": "Endpoint wykrywania anomalii - do implementacji w Etapie 5"}
from typing import List, Optional
from datetime import date
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_
from sqlalchemy.orm import Session

import models
import schemas
from auth import hash_password, verify_password, create_access_token, get_current_user
from database import engine, get_db, SessionLocal

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="BudgetBuddy API",
    description="API aplikacji do zarządzania budżetem osobistym (Etap 2)",
    version="0.2.0",
)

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


# --- SYSTEM ---
@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok", "project": "BudgetBuddy", "stage": 2}


# --- AUTORYZACJA ---
@app.post("/api/auth/register", response_model=schemas.TokenResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(
        or_(models.User.email == payload.email, models.User.username == payload.username)
    ).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Użytkownik o podanym e-mailu lub nazwie już istnieje")

    user = models.User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/api/auth/login", response_model=schemas.TokenResponse, tags=["Auth"])
def login(payload: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Błędny e-mail lub hasło")

    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.get("/api/auth/me", response_model=schemas.UserResponse, tags=["Auth"])
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user


# --- KATEGORIE ---
@app.get("/api/categories", response_model=List[schemas.CategoryResponse], tags=["Categories"])
def list_categories(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(models.Category).filter(
        or_(models.Category.user_id.is_(None), models.Category.user_id == current_user.id)
    ).all()


@app.post("/api/categories", response_model=schemas.CategoryResponse, status_code=status.HTTP_201_CREATED, tags=["Categories"])
def create_category(
    payload: schemas.CategoryCreate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = models.Category(name=payload.name, type=payload.type, user_id=current_user.id)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


# --- TRANSAKCJE (podstawowe odczyt + dodawanie; pełny CRUD w Etapie 3) ---
@app.get("/api/transactions", response_model=List[schemas.TransactionResponse], tags=["Transactions"])
def list_transactions(
    category_id: Optional[int] = None,
    type: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Transaction).filter(models.Transaction.user_id == current_user.id)
    if category_id:
        query = query.filter(models.Transaction.category_id == category_id)
    if type:
        query = query.filter(models.Transaction.type == type)
    if date_from:
        query = query.filter(models.Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(models.Transaction.transaction_date <= date_to)
    return query.order_by(models.Transaction.transaction_date.desc()).all()


@app.post("/api/transactions", response_model=schemas.TransactionResponse, status_code=status.HTTP_201_CREATED, tags=["Transactions"])
def create_transaction(
    payload: schemas.TransactionCreate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = db.query(models.Category).filter(models.Category.id == payload.category_id).first()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wybrana kategoria nie istnieje")

    tx = models.Transaction(user_id=current_user.id, **payload.model_dump())
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


# --- BUDŻETY MIESIĘCZNE ---
@app.get("/api/budgets", response_model=List[schemas.BudgetLimitResponse], tags=["Budgets"])
def list_budgets(
    month: Optional[str] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.BudgetLimit).filter(models.BudgetLimit.user_id == current_user.id)
    if month:
        query = query.filter(models.BudgetLimit.month == month)
    return query.all()


@app.post("/api/budgets", response_model=schemas.BudgetLimitResponse, status_code=status.HTTP_201_CREATED, tags=["Budgets"])
def set_budget(
    payload: schemas.BudgetLimitCreate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Jeśli limit dla danego miesiąca i kategorii już istnieje, nadpisujemy kwotę
    existing = db.query(models.BudgetLimit).filter(
        models.BudgetLimit.user_id == current_user.id,
        models.BudgetLimit.month == payload.month,
        models.BudgetLimit.category_id == payload.category_id,
    ).first()

    if existing:
        existing.limit_amount = payload.limit_amount
        db.commit()
        db.refresh(existing)
        return existing

    budget = models.BudgetLimit(user_id=current_user.id, **payload.model_dump())
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget
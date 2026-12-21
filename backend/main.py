import csv
import io
from datetime import date
from typing import List, Optional, Literal

from fastapi import FastAPI, Depends, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

import models
import schemas
from auth import hash_password, verify_password, create_access_token, get_current_user
from database import engine, get_db, SessionLocal

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="BudgetBuddy API",
    description="API aplikacji do zarządzania budżetem osobistym (Etap 3)",
    version="0.3.0",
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


def get_valid_category(db: Session, category_id: int, user_id: int) -> models.Category:
    category = db.query(models.Category).filter(
        models.Category.id == category_id,
        or_(models.Category.user_id.is_(None), models.Category.user_id == user_id),
    ).first()
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wybrana kategoria nie istnieje",
        )
    return category


# --- SYSTEM ---
@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok", "project": "BudgetBuddy", "stage": 3}


# --- AUTORYZACJA ---
@app.post("/api/auth/register", response_model=schemas.TokenResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(
        or_(models.User.email == payload.email, models.User.username == payload.username)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Użytkownik o podanym e-mailu lub nazwie już istnieje",
        )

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
    type: Optional[Literal["income", "expense"]] = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Category).filter(
        or_(models.Category.user_id.is_(None), models.Category.user_id == current_user.id)
    )
    if type:
        query = query.filter(models.Category.type == type)
    return query.all()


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


@app.delete("/api/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Categories"])
def delete_category(
    category_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = db.query(models.Category).filter(
        models.Category.id == category_id,
        models.Category.user_id == current_user.id,
    ).first()
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nie znaleziono własnej kategorii o podanym ID",
        )
    used = db.query(models.Transaction).filter(models.Transaction.category_id == category_id).first()
    if used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nie można usunąć kategorii przypisanej do istniejących transakcji",
        )
    db.delete(category)
    db.commit()
    return None


# --- TRANSAKCJE (PEŁNY CRUD + FILTROWANIE + WYSZUKIWANIE + SORTOWANIE + CSV) ---
@app.get("/api/transactions", response_model=List[schemas.TransactionResponse], tags=["Transactions"])
def list_transactions(
    search: Optional[str] = Query(default=None, description="Szukaj po opisie transakcji"),
    category_id: Optional[int] = None,
    type: Optional[Literal["income", "expense"]] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort_by: Literal["date_desc", "date_asc", "amount_desc", "amount_asc"] = "date_desc",
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Transaction).filter(models.Transaction.user_id == current_user.id)

    if search:
        query = query.filter(models.Transaction.description.ilike(f"%{search}%"))
    if category_id:
        query = query.filter(models.Transaction.category_id == category_id)
    if type:
        query = query.filter(models.Transaction.type == type)
    if date_from:
        query = query.filter(models.Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(models.Transaction.transaction_date <= date_to)

    sort_map = {
        "date_desc": models.Transaction.transaction_date.desc(),
        "date_asc": models.Transaction.transaction_date.asc(),
        "amount_desc": models.Transaction.amount.desc(),
        "amount_asc": models.Transaction.amount.asc(),
    }
    return query.order_by(sort_map[sort_by], models.Transaction.id.desc()).all()


@app.get("/api/transactions/export", tags=["Transactions"])
def export_transactions_csv(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    transactions = db.query(models.Transaction).filter(
        models.Transaction.user_id == current_user.id
    ).order_by(models.Transaction.transaction_date.desc()).all()

    categories = {c.id: c.name for c in db.query(models.Category).all()}

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["ID", "Data", "Typ", "Kategoria", "Kwota", "Opis"])
    for tx in transactions:
        writer.writerow([
            tx.id,
            tx.transaction_date.isoformat(),
            tx.type,
            categories.get(tx.category_id, "Nieznana"),
            f"{tx.amount:.2f}",
            tx.description or "",
        ])

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=budgetbuddy_transactions.csv"},
    )


@app.get("/api/transactions/{transaction_id}", response_model=schemas.TransactionResponse, tags=["Transactions"])
def get_transaction(
    transaction_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id,
        models.Transaction.user_id == current_user.id,
    ).first()
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nie znaleziono transakcji o podanym ID",
        )
    return tx


@app.post("/api/transactions", response_model=schemas.TransactionResponse, status_code=status.HTTP_201_CREATED, tags=["Transactions"])
def create_transaction(
    payload: schemas.TransactionCreate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = get_valid_category(db, payload.category_id, current_user.id)
    if category.type != payload.type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Kategoria '{category.name}' ma typ '{category.type}', a podano '{payload.type}'",
        )

    tx = models.Transaction(user_id=current_user.id, **payload.model_dump())
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


@app.put("/api/transactions/{transaction_id}", response_model=schemas.TransactionResponse, tags=["Transactions"])
def update_transaction(
    transaction_id: int,
    payload: schemas.TransactionUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id,
        models.Transaction.user_id == current_user.id,
    ).first()
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nie znaleziono transakcji o podanym ID",
        )

    updates = payload.model_dump(exclude_unset=True)
    new_category_id = updates.get("category_id", tx.category_id)
    new_type = updates.get("type", tx.type)

    category = get_valid_category(db, new_category_id, current_user.id)
    if category.type != new_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Kategoria '{category.name}' ma typ '{category.type}', a podano '{new_type}'",
        )

    for field, value in updates.items():
        setattr(tx, field, value)

    db.commit()
    db.refresh(tx)
    return tx


@app.delete("/api/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Transactions"])
def delete_transaction(
    transaction_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id,
        models.Transaction.user_id == current_user.id,
    ).first()
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nie znaleziono transakcji o podanym ID",
        )
    db.delete(tx)
    db.commit()
    return None


# --- BUDŻETY MIESIĘCZNE ---
@app.get("/api/budgets", response_model=List[schemas.BudgetLimitResponse], tags=["Budgets"])
def list_budgets(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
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
    if payload.category_id is not None:
        get_valid_category(db, payload.category_id, current_user.id)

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


@app.delete("/api/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Budgets"])
def delete_budget(
    budget_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = db.query(models.BudgetLimit).filter(
        models.BudgetLimit.id == budget_id,
        models.BudgetLimit.user_id == current_user.id,
    ).first()
    if not budget:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Nie znaleziono limitu o podanym ID")
    db.delete(budget)
    db.commit()
    return None


# --- LOGIKA BIZNESOWA: PODSUMOWANIE FINANSOWE I ALERTY BUDŻETOWE ---
@app.get("/api/summary", response_model=schemas.SummaryResponse, tags=["Business Logic"])
def get_monthly_summary(
    month: str = Query(
        default_factory=lambda: date.today().strftime("%Y-%m"),
        pattern=r"^\d{4}-\d{2}$",
        description="Miesiąc w formacie YYYY-MM",
    ),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    year, mon = map(int, month.split("-"))
    start_date = date(year, mon, 1)
    end_date = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)

    transactions = db.query(models.Transaction).filter(
        models.Transaction.user_id == current_user.id,
        models.Transaction.transaction_date >= start_date,
        models.Transaction.transaction_date < end_date,
    ).all()

    total_income = round(sum(t.amount for t in transactions if t.type == "income"), 2)
    total_expense = round(sum(t.amount for t in transactions if t.type == "expense"), 2)
    balance = round(total_income - total_expense, 2)

    limits = db.query(models.BudgetLimit).filter(
        models.BudgetLimit.user_id == current_user.id,
        models.BudgetLimit.month == month,
    ).all()
    categories = {c.id: c.name for c in db.query(models.Category).all()}

    alerts = []
    for lim in limits:
        if lim.category_id is None:
            spent = total_expense
            scope = "Budżet ogólny"
        else:
            spent = round(
                sum(t.amount for t in transactions if t.type == "expense" and t.category_id == lim.category_id),
                2,
            )
            scope = f"Kategoria: {categories.get(lim.category_id, 'Nieznana')}"

        percent = round((spent / lim.limit_amount) * 100, 1)
        alerts.append(
            schemas.BudgetAlert(
                scope=scope,
                limit_amount=lim.limit_amount,
                spent_amount=spent,
                percent_used=percent,
                exceeded=spent > lim.limit_amount,
            )
        )

    return schemas.SummaryResponse(
        month=month,
        total_income=total_income,
        total_expense=total_expense,
        balance=balance,
        transactions_count=len(transactions),
        alerts=alerts,
    )
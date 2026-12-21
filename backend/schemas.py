from datetime import date
from typing import Optional, Literal, List
from pydantic import BaseModel, EmailStr, Field, ConfigDict


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=6)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)
    type: Literal["income", "expense"]


class CategoryResponse(BaseModel):
    id: int
    name: str
    type: Literal["income", "expense"]
    user_id: Optional[int] = None
    model_config = ConfigDict(from_attributes=True)


class TransactionCreate(BaseModel):
    category_id: int
    amount: float = Field(..., gt=0, description="Kwota musi być większa od 0")
    type: Literal["income", "expense"]
    description: Optional[str] = Field(default="", max_length=255)
    transaction_date: date


class TransactionUpdate(BaseModel):
    category_id: Optional[int] = None
    amount: Optional[float] = Field(default=None, gt=0)
    type: Optional[Literal["income", "expense"]] = None
    description: Optional[str] = Field(default=None, max_length=255)
    transaction_date: Optional[date] = None


class TransactionResponse(TransactionCreate):
    id: int
    user_id: int
    model_config = ConfigDict(from_attributes=True)


class BudgetLimitCreate(BaseModel):
    category_id: Optional[int] = None  # None = limit ogólny na cały miesiąc
    month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    limit_amount: float = Field(..., gt=0)


class BudgetLimitResponse(BudgetLimitCreate):
    id: int
    user_id: int
    model_config = ConfigDict(from_attributes=True)


class BudgetAlert(BaseModel):
    scope: str
    limit_amount: float
    spent_amount: float
    percent_used: float
    exceeded: bool


class SummaryResponse(BaseModel):
    month: str
    total_income: float
    total_expense: float
    balance: float
    transactions_count: int
    alerts: List[BudgetAlert]
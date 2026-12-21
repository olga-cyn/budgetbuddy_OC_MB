# BudgetBuddy

Aplikacja webowa do zarządzania budżetem osobistym z systemem alertów budżetowych oraz podstawową analityką finansową. Projekt realizowany w ramach przedmiotu **Programowanie aplikacji webowych w Pythonie**.

## Główne funkcjonalności
- **Autoryzacja użytkowników:** rejestracja i logowanie oparte na tokenach JWT (bezpieczne haszowanie haseł PBKDF2-SHA256).
- **Zarządzanie transakcjami (CRUD):** dodawanie, edycja, usuwanie i przeglądanie przychodów oraz wydatków przypisanych do zalogowanego użytkownika.
- **Wyszukiwanie, filtrowanie i sortowanie:** filtrowanie po kategorii, typie (`income`/`expense`), zakresie dat, wyszukiwanie po opisie oraz sortowanie po dacie lub kwocie.
- **Kategorie i limity budżetowe:** obsługa domyślnych oraz własnych kategorii, definiowanie miesięcznych limitów wydatków (ogólnych i per kategoria).
- **Logika biznesowa:** miesięczne podsumowanie salda (`GET /api/summary`) z automatycznymi alertami przekroczenia limitu oraz eksport historii transakcji do pliku CSV (`GET /api/transactions/export`).
- **Walidacja i obsługa błędów:** spójne kody HTTP (`200`, `201`, `204`, `400`, `401`, `404`, `422`).

## Technologie
- **Backend:** Python, FastAPI, SQLAlchemy, SQLite, PyJWT, Pydantic
- **Frontend:** HTML5, CSS3, Bootstrap 5, JavaScript (Docelowo: Chart.js)
- **Narzędzia:** Git, GitHub, Swagger UI (OpenAPI)

## Struktura repozytorium
```text
budgetbuddy_OC_MB/
├── backend/        # API FastAPI, modele bazy danych, autoryzacja JWT
├── frontend/       # Interfejs użytkownika (Bootstrap 5 + JS)
├── docs/           # Dokumentacja projektowa z kolejnych etapów
├── .gitignore
└── README.md
```

## Jak uruchomić projekt lokalnie

```python
cd backend
python -m venv venv

# Aktywacja środowiska (Windows):
venv\Scripts\activate
# Aktywacja środowiska (macOS/Linux):
source venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --reload
```

## Zespół i podział ról

- olga-cyn (Backend / Data Science) - architektura API, baza danych, autoryzacja JWT, logika biznesowa i analityka

- Gosia67 (Frontend) - interfejs użytkownika, komunikacja z API, formularze i wizualizacje danych
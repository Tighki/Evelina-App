# ИС планирования производственных заданий и учёта их выполнения (АО «Прибой»)

Учебный проект по производственной практике (ПМ.05 МДК 05.02 «Разработка кода информационных систем», ПИ (филиал) ДГТУ в г. Таганроге).

## Стек
- **Frontend:** HTML5 + CSS3 + JavaScript
- **Backend:** Python 3.12 + FastAPI + Uvicorn
- **БД:** PostgreSQL 16 (`production_tasks_db`) + SQLAlchemy 2.0 + `psycopg`
- **Веб-администрирование БД:** `pgweb` (http://127.0.0.1:8081)
- **Аутентификация:** `bcrypt` (хеширование паролей) + `PyJWT` (JWT-токены) + RBAC (`user`, `manager`, `admin`)
- **AI API:** GigaChat API от Сбера (OAuth 2.0 + `https://api.giga.chat/v1/chat/completions`, модель `GigaChat-2`)

## Быстрый запуск всего стека (Windows PowerShell)

```powershell
cd C:\Users\Tighki\.gemini\antigravity\scratch\production-tasks-is
.\start_all.ps1
```

После запуска доступны:
- **Веб-приложение:** http://127.0.0.1:8000
- **Swagger API (`/docs`):** http://127.0.0.1:8000/docs
- **Веб-интерфейс PostgreSQL (`pgweb`):** http://127.0.0.1:8081

Тестовые учётные записи:
- `admin` / `admin123` (роль `admin`)
- `master` / `master123` (роль `manager`)

## Материалы отчёта
- `docs/Отчет_практика_Поковба_ЭВ_584_ИС-4.docx` — готовый ГОСТ-отчёт в Word с рамкой, штампами, схемами, кодом и живыми скриншотами.
- `docs/diagrams/architecture.png` и `er_diagram.png` (и исходники `.drawio`).
- `postman_collection.json` — готовая коллекция запросов для Postman.

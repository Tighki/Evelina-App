"""Главный модуль FastAPI: эндпоинты авторизации, производственных заданий и ИИ-анализа."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import List

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai_adapter import analyze, build_prompt
from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.database import Base, SessionLocal, engine, get_db
from app.models import AILog, Task, User
from app.schemas import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AILogOut,
    LoginRequest,
    RegisterRequest,
    RoleUpdateRequest,
    TaskCreateRequest,
    TaskOut,
    TaskStatusUpdateRequest,
    TokenResponse,
    UserOut,
)


def seed_initial_data() -> None:
    """Создаёт стартовые учётные записи (admin, manager) и пример задания при первом запуске."""
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.login == "admin").first()
        if not admin:
            admin = User(
                login="admin",
                password_hash=hash_password("admin123"),
                role="admin",
            )
            db.add(admin)

        manager = db.query(User).filter(User.login == "master").first()
        if not manager:
            manager = User(
                login="master",
                password_hash=hash_password("master123"),
                role="manager",
            )
            db.add(manager)

        db.commit()
        db.refresh(manager)

        if db.query(Task).count() == 0:
            demo_task = Task(
                title="Изготовление корпуса гидроакустического датчика ГА-14",
                description="Партия 50 шт., токарный станок с ЧПУ 16К20Ф3, контроль пьезокерамического узла к концу смены.",
                status="planned",
                user_id=manager.id,
            )
            db.add(demo_task)
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_initial_data()
    yield


app = FastAPI(
    title="ИС планирования производственных заданий АО «Прибой»",
    description="Учебная ИС с PostgreSQL, JWT-авторизацией, ролевым доступом (RBAC) и ИИ-модулем через GigaChat-2 API.",
    version="1.0.0",
    lifespan=lifespan,
)

STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


@app.get("/", include_in_schema=False)
def serve_frontend():
    """Отдаёт веб-интерфейс информационной системы."""
    return FileResponse(STATIC_INDEX)


# =====================================================================
# Пункт 5: Аутентификация и авторизация
# =====================================================================

@app.post("/api/register", response_model=UserOut, tags=["Аутентификация"])
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Регистрация нового пользователя (роль по умолчанию — user)."""
    existing = db.query(User).filter(User.login == payload.login).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Пользователь с таким логином уже существует",
        )

    user = User(
        login=payload.login,
        password_hash=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post("/api/login", response_model=TokenResponse, tags=["Аутентификация"])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Вход в систему и выдача JWT-токена."""
    user = db.query(User).filter(User.login == payload.login).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )

    token = create_access_token(user_id=user.id, role=user.role)
    return TokenResponse(access_token=token, user_id=user.id, role=user.role)


@app.get("/api/me", response_model=UserOut, tags=["Аутентификация"])
def get_me(current_user: User = Depends(get_current_user)):
    """Защищённый эндпоинт: возвращает профиль текущего авторизованного пользователя."""
    return current_user


@app.get("/api/users", response_model=List[UserOut], tags=["Администрирование"])
def list_users(
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Список всех пользователей (только для роли admin)."""
    return db.query(User).order_by(User.id).all()


@app.patch("/api/users/{user_id}/role", response_model=UserOut, tags=["Администрирование"])
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Изменение роли пользователя (только для роли admin)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    user.role = payload.role
    db.commit()
    db.refresh(user)
    return user


@app.delete("/api/users/{user_id}", tags=["Администрирование"])
def delete_user(
    user_id: int,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Удаление пользователя (доступно только роли admin, иначе 403)."""
    if user_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя удалить собственную учётную запись администратора",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    db.delete(user)
    db.commit()
    return {"message": f"Пользователь '{user.login}' (id={user_id}) успешно удалён"}


# =====================================================================
# Производственные задания (основная сущность tasks)
# =====================================================================

@app.post("/api/tasks", response_model=TaskOut, tags=["Производственные задания"])
def create_task(
    payload: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Создание производственного задания."""
    task = Task(
        title=payload.title,
        description=payload.description,
        status="planned",
        user_id=current_user.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@app.get("/api/tasks", response_model=List[TaskOut], tags=["Производственные задания"])
def list_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Просмотр заданий: рабочий (user) видит свои, мастер (manager) и admin — все."""
    if current_user.role in ("manager", "admin"):
        return db.query(Task).order_by(Task.id.desc()).all()
    return (
        db.query(Task)
        .filter(Task.user_id == current_user.id)
        .order_by(Task.id.desc())
        .all()
    )


@app.patch("/api/tasks/{task_id}/status", response_model=TaskOut, tags=["Производственные задания"])
def update_task_status(
    task_id: int,
    payload: TaskStatusUpdateRequest,
    _manager: User = Depends(require_roles("manager", "admin")),
    db: Session = Depends(get_db),
):
    """Изменение статуса выполнения задания (доступно ролям manager и admin)."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")

    task.status = payload.status
    db.commit()
    db.refresh(task)
    return task


# =====================================================================
# Пункт 6: Модуль-адаптер для AI API (GigaChat)
# =====================================================================

@app.post("/api/ai/analyze", response_model=AIAnalyzeResponse, tags=["ИИ-анализ"])
def analyze_production_text(
    payload: AIAnalyzeRequest,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Отправляет текст производственного задания в GigaChat API и логирует результат в ai_logs."""
    if not payload.text or not payload.text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Поле 'text' не может быть пустым",
        )

    if payload.task_id is not None:
        task_exists = db.query(Task).filter(Task.id == payload.task_id).first()
        if not task_exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Производственное задание с id={payload.task_id} не найдено",
            )

    prompt = build_prompt(payload.text)
    result = analyze(payload.text)

    log_entry = AILog(
        task_id=payload.task_id,
        prompt=prompt,
        response=result,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)

    return AIAnalyzeResponse(result=result, log_id=log_entry.id)


@app.get("/api/ai/logs", response_model=List[AILogOut], tags=["ИИ-анализ"])
def get_ai_logs(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Просмотр истории обращений к ИИ-модулю."""
    return db.query(AILog).order_by(AILog.id.desc()).all()

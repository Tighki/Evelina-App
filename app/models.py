"""ORM-модели таблиц базы данных: users, tasks, ai_logs."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Пользователь системы (рабочий/исполнитель, мастер/плановик, администратор)."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    login = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="user")  # user | manager | admin

    tasks = relationship("Task", back_populates="assignee", cascade="all, delete-orphan")


class Task(Base):
    """Производственное задание и статус его выполнения."""

    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="planned")  # planned | in_progress | completed | delayed
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    assignee = relationship("User", back_populates="tasks")
    ai_logs = relationship("AILog", back_populates="task")


class AILog(Base):
    """Журнал обращений к модулю ИИ (GigaChat API)."""

    __tablename__ = "ai_logs"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    prompt = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    task = relationship("Task", back_populates="ai_logs")

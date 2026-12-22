"""Pydantic-схемы входящих запросов и ответов API."""

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


# --- Аутентификация и пользователи ---

class RegisterRequest(BaseModel):
    login: str = Field(..., min_length=3, max_length=100, examples=["worker1"])
    password: str = Field(..., min_length=4, max_length=128, examples=["worker123"])


class LoginRequest(BaseModel):
    login: str = Field(..., examples=["worker1"])
    password: str = Field(..., examples=["worker123"])


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    login: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    role: str


class RoleUpdateRequest(BaseModel):
    role: Literal["user", "manager", "admin"]


# --- Производственные задания ---

class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200, examples=["Изготовление корпуса гидроакустического датчика ГА-14"])
    description: str = Field(..., min_length=3, examples=["Партия 50 шт., станок с ЧПУ 16К20Ф3, контроль пьезокерамического узла к пятнице"])


class TaskStatusUpdateRequest(BaseModel):
    status: Literal["planned", "in_progress", "completed", "delayed"]


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    status: str
    user_id: int
    created_at: datetime


# --- Модуль ИИ ---

class AIAnalyzeRequest(BaseModel):
    text: Optional[str] = Field(
        default="",
        examples=["Изготовить 50 корпусов гидроакустического датчика ГА-14 на токарном станке с ЧПУ к пятнице. В четверг с 10:00 до 14:00 запланировано ТО станка, пьезокерамических элементов на складе пока 35 шт."],
    )
    task_id: Optional[int] = Field(default=None, examples=[1])


class AIAnalyzeResponse(BaseModel):
    result: str
    log_id: int


class AILogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: Optional[int]
    prompt: str
    response: str
    created_at: datetime

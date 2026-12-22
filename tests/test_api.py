"""Автоматические тесты для проверки всех требований п.5 и п.6 практики."""

import os
import tempfile
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

# Используем временную БД SQLite для изоляции тестов
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["JWT_SECRET"] = "test-secret-key"

from app.main import app  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import AILog  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_point5_auth_and_rbac_flow(client: TestClient):
    # 1. Регистрация -> 200
    reg = client.post("/api/register", json={"login": "worker1", "password": "password123"})
    assert reg.status_code == 200
    user_data = reg.json()
    assert user_data["login"] == "worker1"
    assert user_data["role"] == "user"
    assert "password_hash" not in user_data

    # Повторная регистрация тем же логином -> 400
    dup = client.post("/api/register", json={"login": "worker1", "password": "password123"})
    assert dup.status_code == 400

    # 2. Вход -> получение JWT-токена
    login_resp = client.post("/api/login", json={"login": "worker1", "password": "password123"})
    assert login_resp.status_code == 200
    token_data = login_resp.json()
    assert "access_token" in token_data
    assert token_data["role"] == "user"
    user_token = token_data["access_token"]

    # 3. Защищённый эндпоинт без токена -> 401
    no_token = client.get("/api/me")
    assert no_token.status_code == 401

    # 4. Защищённый эндпоинт с токеном -> 200
    with_token = client.get("/api/me", headers={"Authorization": f"Bearer {user_token}"})
    assert with_token.status_code == 200
    assert with_token.json()["login"] == "worker1"

    # 5. Запрос с токеном роли user к админскому эндпоинту -> 403
    forbidden = client.delete(
        "/api/users/1",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert forbidden.status_code == 403

    # Проверка, что admin имеет доступ к списку пользователей -> 200
    admin_login = client.post("/api/login", json={"login": "admin", "password": "admin123"})
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]
    users_list = client.get("/api/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert users_list.status_code == 200
    assert len(users_list.json()) >= 3


def test_point6_ai_adapter_and_logging(client: TestClient):
    # Вход под рабочим
    login_resp = client.post("/api/login", json={"login": "worker1", "password": "password123"})
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Запрос к AI без токена -> 401
    unauth = client.post("/api/ai/analyze", json={"text": "Тестовое задание"})
    assert unauth.status_code == 401

    # Запрос к AI с пустым текстом -> 400
    empty_resp = client.post("/api/ai/analyze", json={"text": "   "}, headers=headers)
    assert empty_resp.status_code == 400

    # Запрос к AI с корректным текстом (мок OpenRouter ответа) -> 200 + запись в ai_logs
    mock_ai_reply = (
        "1) Суть: токарная обработка 50 валов В-14.\n"
        "2) Риски: плановое ТО станка в четверг может сместить срок.\n"
        "3) Рекомендации: начать партию в понедельник, подготовить резервный станок."
    )
    with patch("app.main.analyze", return_value=mock_ai_reply):
        ai_resp = client.post(
            "/api/ai/analyze",
            json={
                "text": "Изготовить 50 валов В-14 на станке 16К20 к пятнице, в четверг ТО.",
                "task_id": 1,
            },
            headers=headers,
        )

    assert ai_resp.status_code == 200
    body = ai_resp.json()
    assert body["result"] == mock_ai_reply
    assert isinstance(body["log_id"], int)

    # Проверяем, что запись реально сохранена в таблице ai_logs
    db = SessionLocal()
    try:
        log = db.query(AILog).filter(AILog.id == body["log_id"]).first()
        assert log is not None
        assert log.task_id == 1
        assert "50 валов В-14" in log.prompt
        assert log.response == mock_ai_reply
    finally:
        db.close()


def test_ai_adapter_error_handling():
    """Проверка, что адаптер GigaChat не падает на сетевых ошибках и HTTP 401/429/500."""
    import httpx
    from unittest.mock import MagicMock
    from app.ai_adapter import _token_cache, analyze

    _token_cache["access_token"] = ""
    _token_cache["expires_at"] = 0.0

    # Нет ключа
    with patch.dict(os.environ, {"AI_API_KEY": ""}, clear=False):
        assert "Ошибка конфигурации" in analyze("тест")

    # Таймаут на этапе OAuth
    with patch.dict(os.environ, {"AI_API_KEY": "dGVzdDp0ZXN0"}, clear=False):
        with patch("app.ai_adapter.httpx.post", side_effect=httpx.TimeoutException("timeout")):
            assert "таймаут" in analyze("тест").lower()

        # Успешный OAuth + ошибки 401 / 429 / 500 при вызове chat/completions
        oauth_ok = MagicMock(status_code=200)
        oauth_ok.json.return_value = {"access_token": "fake-token", "expires_at": 9999999999000}

        for code in (401, 429, 500):
            _token_cache["access_token"] = ""
            chat_err = MagicMock(status_code=code, text="error")
            with patch("app.ai_adapter.httpx.post", side_effect=[oauth_ok, chat_err]):
                assert f"({code})" in analyze("тест")



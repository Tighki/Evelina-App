"""Модуль-адаптер для взаимодействия с внешним AI API через GigaChat (Сбер)."""

import os
import time
import uuid
import httpx
from dotenv import load_dotenv

load_dotenv()

GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_CHAT_URL = "https://api.giga.chat/v1/chat/completions"

# Кэш OAuth-токена в памяти (действует ~30 минут)
_token_cache = {
    "access_token": "",
    "expires_at": 0.0,
}


def _get_verify_ssl() -> bool:
    """Читает настройку проверки SSL-сертификата (Минцифры РФ)."""
    raw = os.getenv("GIGACHAT_VERIFY_SSL", "false").strip().lower()
    return raw in ("1", "true", "yes")


def build_prompt(text: str) -> str:
    """Формирует промпт для анализа производственного задания или отчёта о выполнении."""
    return (
        "Ты — ассистент мастера и плановика производственного участка. "
        "Проанализируй описание производственного задания или отчёт о его выполнении:\n"
        "1) Кратко сформулируй суть задания;\n"
        "2) Оцени приоритет и возможные производственные риски (сроки, загрузка оборудования, дефицит);\n"
        "3) Дай 2–3 конкретные рекомендации по планированию и контролю выполнения.\n"
        "Отвечай кратко и структурированно на русском языке.\n\n"
        f"Текст задания/отчёта:\n{text.strip()}"
    )


def _get_access_token(auth_key: str, scope: str, timeout: float, verify_ssl: bool) -> tuple[str | None, str | None]:
    """Получает (или возвращает из кэша) OAuth Bearer-токен GigaChat.

    Возвращает кортеж (access_token, error_message).
    """
    now = time.time()
    if _token_cache["access_token"] and now < _token_cache["expires_at"] - 60:
        return _token_cache["access_token"], None

    clean_key = auth_key.removeprefix("Basic ").strip()
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": str(uuid.uuid4()),
        "Authorization": f"Basic {clean_key}",
    }

    try:
        response = httpx.post(
            GIGACHAT_OAUTH_URL,
            headers=headers,
            data={"scope": scope},
            timeout=timeout,
            verify=verify_ssl,
        )
    except httpx.TimeoutException:
        return None, "Ошибка AI API: превышено время ожидания при получении OAuth-токена GigaChat (таймаут)."
    except httpx.RequestError as exc:
        return None, f"Ошибка сети при авторизации в GigaChat API: {exc}"

    if response.status_code in (400, 401):
        return None, f"Ошибка AI API ({response.status_code}): неверный ключ авторизации (AI_API_KEY) или scope GigaChat."
    if response.status_code == 403:
        return None, "Ошибка AI API (403): доступ к OAuth GigaChat запрещён."
    if response.status_code == 429:
        return None, "Ошибка AI API (429): превышен лимит запросов к OAuth GigaChat."
    if response.status_code >= 500:
        return None, f"Ошибка AI API ({response.status_code}): временная недоступность сервера авторизации GigaChat."
    if response.status_code != 200:
        return None, f"Ошибка авторизации GigaChat ({response.status_code}): {response.text[:300]}"

    try:
        data = response.json()
        token = data["access_token"]
        # GigaChat возвращает expires_at в миллисекундах Unix-времени
        expires_at_ms = float(data.get("expires_at", (now + 1500) * 1000))
        _token_cache["access_token"] = token
        _token_cache["expires_at"] = expires_at_ms / 1000.0
        return token, None
    except (ValueError, KeyError, TypeError):
        return None, "Ошибка AI API: не удалось разобрать JSON-ответ OAuth GigaChat."


def analyze(text: str) -> str:
    """Отправляет текст производственного задания в GigaChat API и возвращает ответ модели.

    Обрабатывает сетевые ошибки, таймаут и HTTP-статусы (401, 402, 403, 429, 500+),
    возвращая понятное текстовое сообщение вместо аварийного завершения.
    """
    api_key = os.getenv("AI_API_KEY", "").strip()
    model = os.getenv("AI_MODEL", "GigaChat-2").strip()
    scope = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip()
    timeout = float(os.getenv("AI_TIMEOUT", "30"))
    verify_ssl = _get_verify_ssl()

    if not api_key or api_key == "your_gigachat_authorization_key_base64_here":
        return (
            "Ошибка конфигурации AI API: не задан рабочий ключ AI_API_KEY в файле .env. "
            "Получите Authorization Key в кабинете Studio Sber (developers.sber.ru)."
        )

    access_token, auth_error = _get_access_token(api_key, scope, timeout, verify_ssl)
    if auth_error or not access_token:
        return auth_error or "Ошибка авторизации GigaChat API."

    prompt = build_prompt(text)
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "Ты — эксперт по оперативному планированию машиностроительного производства.",
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "temperature": 0.3,
        "stream": False,
    }

    try:
        response = httpx.post(
            GIGACHAT_CHAT_URL,
            headers=headers,
            json=payload,
            timeout=timeout,
            verify=verify_ssl,
        )
    except httpx.TimeoutException:
        return "Ошибка AI API: превышено время ожидания ответа от GigaChat (таймаут)."
    except httpx.RequestError as exc:
        return f"Ошибка сети при обращении к GigaChat API: {exc}"

    if response.status_code == 401:
        _token_cache["access_token"] = ""
        return "Ошибка AI API (401): недействительный или истёкший токен GigaChat."
    if response.status_code == 402:
        return "Ошибка AI API (402): исчерпан лимит токенов GigaChat."
    if response.status_code == 403:
        return "Ошибка AI API (403): доступ к выбранной модели GigaChat запрещён."
    if response.status_code == 429:
        return "Ошибка AI API (429): превышен лимит запросов к GigaChat. Повторите попытку позже."
    if response.status_code >= 500:
        return f"Ошибка AI API ({response.status_code}): временная недоступность сервера GigaChat."
    if response.status_code != 200:
        return f"Ошибка AI API ({response.status_code}): {response.text[:300]}"

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        if not content or not isinstance(content, str):
            return "Ошибка AI API: получен пустой ответ от модели GigaChat."
        return content.strip()
    except (ValueError, KeyError, IndexError, TypeError):
        return "Ошибка AI API: не удалось разобрать JSON-ответ от GigaChat."

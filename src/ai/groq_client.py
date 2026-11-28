from __future__ import annotations

from typing import Any

from src.config import get_settings


def get_groq_client(client_override: Any | None = None) -> Any:
    if client_override is not None:
        return client_override
    settings = get_settings()
    if not settings.has_groq_key:
        raise RuntimeError("GROQ_API_KEY is not configured in environment/.env.")
    from groq import Groq

    return Groq(api_key=settings.groq_api_key)

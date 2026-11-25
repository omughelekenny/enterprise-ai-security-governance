import json

import httpx

from src.core.config import settings


class OllamaError(Exception):
    """Ollama is unreachable, timed out, or returned an HTTP error."""


class OllamaBadResponse(OllamaError):
    """Ollama answered, but the answer was not usable JSON."""


def check_status() -> dict:
    try:
        response = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=5.0)
        response.raise_for_status()
        names = [m.get("name") for m in response.json().get("models", [])]
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "reachable": False,
            "model": settings.ollama_model,
            "model_available": False,
            "detail": type(exc).__name__,
        }
    return {
        "reachable": True,
        "model": settings.ollama_model,
        "model_available": settings.ollama_model in names,
    }


def generate_json(prompt: str) -> dict:
    payload = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.2},
    }
    try:
        response = httpx.post(
            f"{settings.ollama_base_url}/api/generate",
            json=payload,
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise OllamaError(type(exc).__name__) from exc

    try:
        parsed = json.loads(response.json()["response"])
    except (KeyError, ValueError) as exc:
        raise OllamaBadResponse(type(exc).__name__) from exc
    if not isinstance(parsed, dict):
        raise OllamaBadResponse("not_a_json_object")
    return parsed

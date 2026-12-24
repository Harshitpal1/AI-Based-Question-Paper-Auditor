from __future__ import annotations

import json
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"


class GeminiError(RuntimeError):
    """Raised for API errors or invalid Gemini output."""


def load_local_env(env_path: str = ".env") -> None:
    """Load simple KEY=VALUE entries without overriding process environment."""
    try:
        with open(env_path, encoding="utf-8") as env_file:
            lines = env_file.read().splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def gemini_available() -> bool:
    load_local_env()
    return bool(os.getenv("GEMINI_API_KEY"))


def generate_json(prompt: str, *, model: str | None = None, timeout: int = 35) -> Any:
    """Call Gemini with JSON output; never logs or returns the API key."""
    load_local_env()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiError("GEMINI_API_KEY is not configured.")
    model_name = model or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{quote(model_name, safe='.-')}:generateContent"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    for attempt in range(2):
        try:
            with urlopen(request, timeout=timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
            candidates = body.get("candidates", [])
            content = candidates[0]["content"]["parts"][0]["text"] if candidates else ""
            parsed = json.loads(content)
            if not isinstance(parsed, (dict, list)):
                raise GeminiError("Gemini returned JSON with an unsupported shape.")
            return parsed
        except HTTPError as error:
            if error.code == 429 and attempt == 0:
                time.sleep(1.0)
                continue
            if error.code == 429:
                raise GeminiError("Gemini rate limit reached. Retry later or use local analysis.") from error
            if error.code in {400, 401, 403, 404}:
                raise GeminiError(f"Gemini rejected the request (HTTP {error.code}). Check model and API settings.") from error
            raise GeminiError(f"Gemini request failed (HTTP {error.code}).") from error
        except (URLError, TimeoutError, OSError) as error:
            raise GeminiError("Gemini is unavailable due to a network or timeout error.") from error
        except (KeyError, IndexError, json.JSONDecodeError, UnicodeDecodeError) as error:
            raise GeminiError("Gemini returned an invalid or non-JSON response.") from error
    raise GeminiError("Gemini request could not be completed.")

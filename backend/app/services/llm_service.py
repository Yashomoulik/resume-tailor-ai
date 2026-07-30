import json
import re

import httpx

from app.core.config import settings


def _extract_json_object(text: str) -> dict:
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start:end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    fenced_match = re.search(r"```json\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced_match:
        return json.loads(fenced_match.group(1))

    raise ValueError(f"Model did not return valid JSON: {text[:1200]}")


def chat_json(
    system_prompt: str,
    user_prompt: str,
    num_predict: int = 400,
    timeout_seconds: float = 240.0,
) -> dict:
    payload = {
        "model": settings.OLLAMA_MODEL,
        "stream": False,
        "format": "json",
        "messages": [
            {
                "role": "system",
                "content": "Return exactly one valid JSON object. No markdown. No commentary."
            },
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": user_prompt
            }
        ],
        "options": {
            "temperature": 0.1,
            "num_predict": num_predict
        }
    }

    print("=== OLLAMA CHAT REQUEST START ===")
    print("=== OLLAMA MODEL ===", settings.OLLAMA_MODEL)
    print("=== USER PROMPT LENGTH ===", len(user_prompt))
    print("=== NUM PREDICT ===", num_predict)
    print("=== TIMEOUT SECONDS ===", timeout_seconds)

    response = httpx.post(
        f"{settings.OLLAMA_BASE_URL}/api/chat",
        json=payload,
        timeout=timeout_seconds,
    )

    response.raise_for_status()

    data = response.json()
    print("=== OLLAMA CHAT RESPONSE RECEIVED ===")
    print(data)

    content = data.get("message", {}).get("content", "")
    done_reason = data.get("done_reason", "")
    print("=== DONE REASON ===", done_reason)
    print("=== RAW MODEL TEXT ===")
    print(content[:3000])

    if done_reason == "length":
        raise ValueError("Model output was truncated before completing valid JSON.")

    return _extract_json_object(content)
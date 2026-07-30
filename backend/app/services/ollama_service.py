import json
import os
import re

import requests


OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")


def _recover_truncated_json(text: str) -> str:
    """
    Attempt to close a JSON object that was truncated mid-stream by num_predict.
    Handles the most common case: {"field": "...truncated string without closing
    """
    text = text.strip()

    # Count open vs closed braces/quotes to detect truncation
    open_braces = text.count("{") - text.count("}")
    if open_braces <= 0:
        return text  # Not truncated, or already closed

    # Try to close the string value and object
    # If we end inside a string (odd number of unescaped quotes after last {)
    # Add closing quote, then close the object
    recovered = text.rstrip(" ,\n\r")
    if not recovered.endswith('"'):
        recovered += '"'
    recovered += "}" * open_braces
    return recovered


def _extract_json_object(text: str) -> dict:
    text = text.strip()

    # 1. Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 2. Extract the outermost {...} block
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        candidate = match.group(0)
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            # 3. Try truncation recovery
            try:
                recovered = _recover_truncated_json(candidate)
                return json.loads(recovered)
            except json.JSONDecodeError:
                pass

    raise ValueError(f"Could not parse JSON from model response (length={len(text)}): {text[:200]}")


def chat_json(user_prompt: str, num_predict: int = 1500, timeout: float = 180.0) -> dict:
    """
    Call the local Ollama model and return parsed JSON.

    num_predict: token budget for the RESPONSE only (not the prompt).
                 1500 is enough for a full batch of 14 bullets × ~35 words each.
    """
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "user",
                "content": user_prompt,
            }
        ],
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.2,
            "num_predict": num_predict,
        },
    }

    print("=== OLLAMA CHAT REQUEST START ===")
    print(f"=== OLLAMA MODEL === {OLLAMA_MODEL}")
    print(f"=== USER PROMPT LENGTH === {len(user_prompt)} chars")
    print(f"=== NUM PREDICT === {num_predict}")
    print(f"=== TIMEOUT SECONDS === {timeout}")

    response = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
    response.raise_for_status()

    data = response.json()
    done_reason = data.get("done_reason", "unknown")
    print(f"=== DONE REASON === {done_reason}")

    if done_reason == "length":
        print("⚠️  WARNING: Ollama hit num_predict limit — response may be truncated.")

    message = data.get("message", {})
    content = message.get("content", "").strip()

    print("=== RAW MODEL TEXT ===")
    print(content[:500])  # log first 500 chars only to avoid flooding logs

    if not content:
        raise ValueError("Ollama returned empty content.")

    return _extract_json_object(content)
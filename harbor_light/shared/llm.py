"""Minimal client for any OpenAI-compatible chat completions endpoint.

Works with Gemini (free key), Ollama (local), OpenAI, and most other providers.
Set three environment variables (or put them in a .env you load yourself):

    LLM_BASE_URL   e.g. https://generativelanguage.googleapis.com/v1beta/openai   (Gemini)
                        http://localhost:11434/v1                                  (Ollama)
                        https://api.openai.com/v1                                  (OpenAI)
    LLM_API_KEY    your key (any non-empty string for Ollama)
    LLM_MODEL      e.g. gemini-3.5-flash, llama3.1:8b, gpt-4.1-mini
                   (providers retire models; check the provider's current model list)

Use is optional to the letter, but Part 2 expects AI to be part of your matching.
You may replace this with any SDK you prefer.
"""
import json
import os

import requests


class LLMNotConfigured(RuntimeError):
    pass


def chat(messages, model=None, json_mode=False, temperature=0, timeout=60):
    """Send chat messages, return the assistant's text (or parsed JSON if json_mode)."""
    base = os.environ.get("LLM_BASE_URL")
    key = os.environ.get("LLM_API_KEY")
    model = model or os.environ.get("LLM_MODEL")
    if not (base and key and model):
        raise LLMNotConfigured("Set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL")

    # Native Gemini REST API (supports AQ.* keys)
    if "generativelanguage.googleapis.com" in base and (key.startswith("AQ.") or "/openai" not in base):
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        user_parts = [{"text": m["content"]} for m in messages if m["role"] != "system"]
        payload = {
            "contents": [{"role": "user", "parts": user_parts}],
            "generationConfig": {"temperature": temperature},
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system_parts)}]}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        r = requests.post(url, json=payload, timeout=timeout, headers={"X-goog-api-key": key})
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text) if json_mode else text

    # OpenAI-compatible endpoint
    body = {"model": model, "messages": messages, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = requests.post(base.rstrip("/") + "/chat/completions", json=body, timeout=timeout,
                      headers={"Authorization": f"Bearer {key}"})
    r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"]
    return json.loads(text) if json_mode else text
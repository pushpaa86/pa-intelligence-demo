"""One place for talking to the language model, so every agent handles a
missing key or a failed call the same way."""

import json
import os

from openai import OpenAI, OpenAIError, RateLimitError


GROQ_URL = "https://api.groq.com/openai/v1"


class AgentError(RuntimeError):
    """The model was called but did not give a usable answer."""


def _provider() -> dict | None:
    """Groq's free plan first (it accepts the OpenAI client), then OpenAI."""
    if key := os.environ.get("GROQ_API_KEY"):
        return {"key": key, "url": GROQ_URL, "name": "Groq",
                "model": os.environ.get("GROQ_MODEL") or "openai/gpt-oss-120b"}
    if key := os.environ.get("OPENAI_API_KEY"):
        return {"key": key, "url": None, "name": "OpenAI",
                "model": os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"}
    return None


def has_key() -> bool:
    return _provider() is not None


def with_backup(ask, rules, private: bool = False) -> dict:
    """The AI's answer, or the built-in rules (clearly labelled) if the AI fails,
    for example when the free daily limit has run out. Private data never leaves the app."""
    if private and has_key():
        return {**rules(), "mode": "Built-in rules (private data, so no outside AI was used)"}
    if not has_key():
        return rules()
    try:
        return ask()
    except AgentError as e:
        return {**rules(), "mode": f"Built-in rules (AI not available: {e})"}


def ask_json(system: str, user: str, required: list[str]) -> dict:
    ai = _provider()
    try:
        response = OpenAI(api_key=ai["key"], base_url=ai["url"], timeout=30, max_retries=1).chat.completions.create(
            model=ai["model"],
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        out = json.loads(response.choices[0].message.content)
    except RateLimitError as e:
        raise AgentError("the free limit has been reached for now") from e
    except OpenAIError as e:
        raise AgentError(f"the call failed, {type(e).__name__}") from e
    except (TypeError, ValueError) as e:
        raise AgentError("its answer was not readable") from e
    if not isinstance(out, dict) or any(k not in out for k in required):
        raise AgentError("its answer was incomplete")
    out["confidence"] = str(out.get("confidence", "low")).lower()
    out["mode"] = f"AI model ({ai['model']}, {ai['name']})"
    return out

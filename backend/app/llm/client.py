"""Hosted LLM access: Gemini first, OpenRouter as a fallback when Gemini is rate-limited or down.

Both are wrapped as LangChain chat models so the LangGraph agent can bind tools to either.
Every call is timed and logged with the provider that answered (stored with the agent run).
"""
from __future__ import annotations

import logging
import time
from functools import lru_cache

from google import genai
from google.genai import types
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.config import get_settings

log = logging.getLogger("grounds.llm")


def _gemini(temperature: float) -> BaseChatModel:
    s = get_settings()
    # Gemini 3.x models use fixed sampling settings, so no temperature is passed
    return ChatGoogleGenerativeAI(model=s.gemini_chat_model, google_api_key=s.gemini_api_key,
                                  max_retries=0, timeout=25)  # fail fast: the fallback takes over


def _openrouter(temperature: float) -> BaseChatModel | None:
    s = get_settings()
    if not (s.llm_fallback_enabled and s.openrouter_api_key and s.openrouter_model):
        return None
    return ChatOpenAI(model=s.openrouter_model, api_key=s.openrouter_api_key, base_url=s.openrouter_base_url,
                      temperature=temperature, max_retries=1, timeout=90)


def chat(tools: list | None = None, temperature: float = 0.1):
    """A chat model (optionally with tools bound) that falls back to OpenRouter on any Gemini error."""
    primary = _gemini(temperature)
    backup = _openrouter(temperature)
    if tools:
        primary = primary.bind_tools(tools)
        backup = backup.bind_tools(tools) if backup else None
    return primary.with_fallbacks([backup]) if backup else primary


def text_of(msg) -> str:
    """Plain text of a chat message (Gemini returns a list of content parts)."""
    c = getattr(msg, "content", msg)
    if isinstance(c, str):
        return c
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)


def invoke(model, messages: list[BaseMessage], calls: list[dict] | None = None, purpose: str = ""):
    """Invoke a chat model and record provider, model, latency and token use in `calls`."""
    t = time.time()
    msg = model.invoke(messages)
    meta = getattr(msg, "response_metadata", {}) or {}
    name = meta.get("model_name") or meta.get("model") or ""
    provider = "openrouter" if "/" in name or meta.get("model_provider") == "openai" else "gemini"
    usage = getattr(msg, "usage_metadata", None) or {}
    rec = {"purpose": purpose, "provider": provider, "model": name or get_settings().gemini_chat_model,
           "seconds": round(time.time() - t, 2), "input_tokens": usage.get("input_tokens"),
           "output_tokens": usage.get("output_tokens")}
    if calls is not None:
        calls.append(rec)
    log.info("llm %s", rec)
    return msg


# ---- embeddings (Gemini only; document embeddings are computed once, offline) --------------------
@lru_cache
def _genai_client() -> genai.Client:
    return genai.Client(api_key=get_settings().gemini_api_key, http_options=types.HttpOptions(timeout=30000))


def embed(texts: list[str], task: str = "RETRIEVAL_QUERY") -> list[list[float]]:
    s = get_settings()
    out: list[list[float]] = []
    for i in range(0, len(texts), 64):
        for attempt in range(5):
            try:
                r = _genai_client().models.embed_content(
                    model=s.gemini_embed_model, contents=texts[i:i + 64],
                    config=types.EmbedContentConfig(task_type=task, output_dimensionality=s.embed_dim))
                out.extend(e.values for e in r.embeddings)
                break
            except Exception as e:  # rate limits during the offline build: wait and retry
                if attempt == 4:
                    raise
                wait = 10 * (attempt + 1)
                log.warning("embedding batch failed (%s); retrying in %ss", str(e)[:120], wait)
                time.sleep(wait)
    return out

"""
api.routes.settings
~~~~~~~~~~~~~~~~~~~
Endpoints for application configuration, active provider selection, and provider key presence verification.
Never exposes sensitive API keys or credentials.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field

from api.services.pipeline_service import (
    LAYA_AVAILABLE,
    settings,
)

router = APIRouter(prefix="/api/settings", tags=["Settings"])


class ProviderStatus(BaseModel):
    id: str
    name: str
    is_configured: bool
    requires_key: bool
    description: str


class SettingsState(BaseModel):
    provider: str
    model: str
    temperature: float
    judge: str
    laya_threshold: float
    laya_available: bool
    providers: List[ProviderStatus]


class UpdateSettingsRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    judge: Optional[str] = None
    laya_threshold: Optional[float] = None


@router.get("", response_model=SettingsState)
def get_settings():
    """
    Returns current configuration, supported providers, key presence (yes/no), and LAYA availability.
    """
    openai_key_set = bool(os.getenv("OPENAI_API_KEY"))
    gemini_key_set = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    langchain_key_set = bool(os.getenv("LANGCHAIN_API_KEY"))

    providers = [
        ProviderStatus(
            id="mock",
            name="Mock LLM (Offline)",
            is_configured=True,
            requires_key=False,
            description="Built-in deterministic mock client. Runs offline with zero external network calls.",
        ),
        ProviderStatus(
            id="gemini",
            name="Google Gemini",
            is_configured=gemini_key_set,
            requires_key=True,
            description="Google GenAI SDK (e.g. gemini-3.5-flash-lite, gemini-1.5-pro).",
        ),
        ProviderStatus(
            id="openai",
            name="OpenAI / Compatible",
            is_configured=openai_key_set,
            requires_key=True,
            description="OpenAI official SDK or OpenAI-compatible endpoint (e.g. gpt-4o, vLLM, Ollama).",
        ),
        ProviderStatus(
            id="langchain",
            name="LangChain BaseChatModel",
            is_configured=langchain_key_set or openai_key_set,
            requires_key=True,
            description="LangChain ecosystem wrapper with tracing and callbacks.",
        ),
    ]

    return SettingsState(
        provider=settings.provider,
        model=settings.model,
        temperature=settings.temperature,
        judge=settings.judge,
        laya_threshold=settings.laya_threshold,
        laya_available=LAYA_AVAILABLE,
        providers=providers,
    )


@router.post("", response_model=SettingsState)
def update_settings(payload: UpdateSettingsRequest):
    """
    Updates active runtime settings for analysis and evaluation.
    """
    if payload.provider is not None:
        settings.provider = payload.provider.lower()
    if payload.model is not None:
        settings.model = payload.model
    if payload.temperature is not None:
        settings.temperature = max(0.0, min(1.0, payload.temperature))
    if payload.judge is not None:
        settings.judge = payload.judge.lower()
    if payload.laya_threshold is not None:
        settings.laya_threshold = max(0.0, min(1.0, payload.laya_threshold))

    return get_settings()

"""
api.routes.settings
~~~~~~~~~~~~~~~~~~~
Endpoints for application configuration, active provider selection, provider key presence
verification, and remote/local LAYA verifier health diagnostics.
Never exposes sensitive API keys or credentials.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.services.pipeline_service import (
    get_laya_mode,
    get_remote_laya_url,
    is_laya_available,
    mask_url_host,
    settings,
    test_laya_connection,
    validate_remote_laya_url,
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
    laya_mode: str = "unavailable"
    laya_url_masked: Optional[str] = None
    providers: List[ProviderStatus]


class UpdateSettingsRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    judge: Optional[str] = None
    laya_threshold: Optional[float] = None
    laya_base_url: Optional[str] = None
    laya_api_key: Optional[str] = None


class TestLayaRequest(BaseModel):
    laya_base_url: Optional[str] = None
    laya_api_key: Optional[str] = None
    model: Optional[str] = None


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

    laya_url = ""
    try:
        laya_url = get_remote_laya_url()
    except Exception:
        laya_url = ""

    return SettingsState(
        provider=settings.provider,
        model=settings.model,
        temperature=settings.temperature,
        judge=settings.judge,
        laya_threshold=settings.laya_threshold,
        laya_available=is_laya_available(),
        laya_mode=get_laya_mode(),
        laya_url_masked=mask_url_host(laya_url) if laya_url else None,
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
    if payload.laya_base_url is not None:
        cleaned_url = payload.laya_base_url.strip()
        if cleaned_url == "":
            settings.laya_base_url = None
        else:
            try:
                settings.laya_base_url = validate_remote_laya_url(cleaned_url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
    if payload.laya_api_key is not None:
        cleaned_key = payload.laya_api_key.strip()
        settings.laya_api_key = cleaned_key or None

    return get_settings()


@router.get("/laya/health")
def get_laya_health() -> Dict[str, Any]:
    """Probes live health of the currently configured LAYA backend (env, custom, or local)."""
    return test_laya_connection()


@router.post("/laya/test")
def test_remote_laya(payload: Optional[TestLayaRequest] = None) -> Dict[str, Any]:
    """
    Tests connectivity to a remote laya-serve server (or configured backend).
    Validates supplied URLs against SSRF before probing /health.
    """
    req = payload or TestLayaRequest()
    if req.laya_base_url and req.laya_base_url.strip():
        try:
            validate_remote_laya_url(req.laya_base_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    return test_laya_connection(
        base_url=req.laya_base_url,
        api_key=req.laya_api_key,
        model=req.model,
    )

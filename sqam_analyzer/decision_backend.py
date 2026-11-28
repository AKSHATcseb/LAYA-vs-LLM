"""Thin wrapper around LAYA for structured yes/no decisions."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional


def resolve_laya_checkpoint(checkpoint: str | None = None) -> str:
    """Resolves the checkpoint path for LAYA, prioritizing local snapshots to avoid unnecessary re-downloads."""
    if checkpoint:
        return checkpoint
    if "LAYA_CHECKPOINT" in os.environ:
        return os.environ["LAYA_CHECKPOINT"]

    # Check default HF cache for an existing completed snapshot
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub" / "models--convaiinnovations--laya" / "snapshots"
    if hf_cache.exists():
        for snap in hf_cache.iterdir():
            if snap.is_dir() and (snap / "model.safetensors").exists():
                return str(snap)
    return "convaiinnovations/laya"


class LayaBackend:
    def __init__(self, checkpoint: str | None = None):
        import laya

        target = resolve_laya_checkpoint(checkpoint)
        self.agent = laya.load(target)
        self.calls = 0
        self.truncated_calls = 0

    def prob_true(self, state: str, question: str) -> float:
        """Ask a yes/no question and return P(true)."""

        out = self.agent.system_one(
            state,
            {
                "decision": {
                    "type": "noul",
                    "instructions": question,
                }
            },
        )

        self.calls += 1

        usage = out.get("usage", {})
        if usage.get("truncated"):
            self.truncated_calls += 1

        answers = out["answers"]
        answer = answers["decision"]

        probability = float(answer["noul"])

        if not 0.0 <= probability <= 1.0:
            raise ValueError(
                f"Expected a probability between 0 and 1, "
                f"received {probability}"
            )

        return probability


class RemoteLayaBackend:
    """HTTP client calling a remote ``laya-serve`` instance (POST /v1/systemone & GET /health)."""

    DEFAULT_USER_AGENT = "SQAM-Quality-Lab/1.0"
    RETRYABLE_HTTP_CODES = (502, 503, 504)

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        model: Optional[str] = "english",
        timeout: float = 25.0,
        max_retries: int = 2,
    ):
        self.base_url = base_url.strip().rstrip("/")
        if not self.base_url:
            raise ValueError("RemoteLayaBackend requires a non-empty base_url.")
        self.api_key = api_key.strip() if api_key else None
        self.model = model.strip() if model else None
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.calls = 0
        self.truncated_calls = 0

    def _build_headers(self, include_content_type: bool = True) -> Dict[str, str]:
        headers: Dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": self.DEFAULT_USER_AGENT,
        }
        if include_content_type:
            headers["Content-Type"] = "application/json"
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def check_health(self, timeout: float = 8.0) -> Dict[str, Any]:
        """Probe GET /health on the remote laya-serve server."""
        start = time.perf_counter()
        req = urllib.request.Request(
            f"{self.base_url}/health",
            headers=self._build_headers(include_content_type=False),
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                data = json.loads(raw) if raw else {}
                latency_ms = round((time.perf_counter() - start) * 1000, 1)
                return {
                    "ok": True,
                    "status_code": getattr(resp, "status", 200),
                    "loaded": data.get("loaded", []),
                    "device": data.get("device", "unknown"),
                    "latency_ms": latency_ms,
                    "error": None,
                }
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            return {
                "ok": False,
                "status_code": exc.code,
                "loaded": [],
                "device": None,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                "error": f"HTTP {exc.code}: {detail or exc.reason}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "status_code": None,
                "loaded": [],
                "device": None,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                "error": str(exc),
            }

    def prob_true(self, state: str, question: str) -> float:
        """Ask a yes/no question via remote laya-serve and return P(true)."""
        payload: dict = {
            "state": state,
            "questions": {
                "decision": {
                    "type": "noul",
                    "instructions": question,
                }
            },
        }
        if self.model:
            payload["model"] = self.model

        encoded = json.dumps(payload).encode("utf-8")
        headers = self._build_headers(include_content_type=True)

        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                f"{self.base_url}/v1/systemone",
                data=encoded,
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    out = json.loads(resp.read().decode("utf-8"))
                last_exc = None
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="ignore")
                if exc.code in self.RETRYABLE_HTTP_CODES and attempt < self.max_retries:
                    last_exc = RuntimeError(
                        f"Remote LAYA server returned HTTP {exc.code} (warming up?): {detail}"
                    )
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"Remote LAYA server returned HTTP {exc.code}: {detail}"
                ) from exc
            except urllib.error.URLError as exc:
                if attempt < self.max_retries:
                    last_exc = RuntimeError(
                        f"Could not reach remote LAYA server at {self.base_url}: {exc.reason}"
                    )
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise RuntimeError(
                    f"Could not reach remote LAYA server at {self.base_url}: {exc.reason}"
                ) from exc

        if last_exc is not None:
            raise last_exc

        self.calls += 1
        usage = out.get("usage", {})
        if usage.get("truncated"):
            self.truncated_calls += 1

        probability = float(out["answers"]["decision"]["noul"])
        if not 0.0 <= probability <= 1.0:
            raise ValueError(f"Expected a probability between 0 and 1, received {probability}")
        return probability

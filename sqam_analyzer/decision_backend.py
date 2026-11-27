"""Thin wrapper around LAYA for structured yes/no decisions."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional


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
    """HTTP client calling a remote ``laya-serve`` instance (POST /v1/systemone)."""

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        model: Optional[str] = "english",
        timeout: float = 45.0,
    ):
        self.base_url = base_url.strip().rstrip("/")
        if not self.base_url:
            raise ValueError("RemoteLayaBackend requires a non-empty base_url.")
        self.api_key = api_key.strip() if api_key else None
        self.model = model.strip() if model else None
        self.timeout = timeout
        self.calls = 0
        self.truncated_calls = 0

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

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            f"{self.base_url}/v1/systemone",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                out = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Remote LAYA server returned HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach remote LAYA server at {self.base_url}: {exc.reason}") from exc

        self.calls += 1
        usage = out.get("usage", {})
        if usage.get("truncated"):
            self.truncated_calls += 1

        probability = float(out["answers"]["decision"]["noul"])
        if not 0.0 <= probability <= 1.0:
            raise ValueError(f"Expected a probability between 0 and 1, received {probability}")
        return probability

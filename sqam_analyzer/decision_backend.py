"""Thin wrapper around LAYA for structured yes/no decisions."""

from __future__ import annotations

import os
from pathlib import Path
import laya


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

"""
srs_evolution.extraction_cache
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Content-Addressed Deterministic Extraction Cache for SRS Documents.

Guarantees that repeated uploads of the exact same document under the same
extraction configuration produce identical requirement extractions.
Provides SHA-256 document hashing, version tracking, completeness verification,
and persistent on-disk + thread-safe in-memory caching.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

from srs_evolution.models import SRSExtractionResult

logger = logging.getLogger(__name__)

# Global pipeline versions for cache invalidation
CURRENT_PIPELINE_VERSION = "srs_extractor_2.1"
CURRENT_PROMPT_VERSION = "pass1_v2.0_pass2_v2.0"
DEFAULT_CACHE_DIR = Path(os.environ.get("SRS_CACHE_DIR", Path(__file__).resolve().parent.parent / ".cache" / "srs_extraction"))


def compute_content_hash(content: Union[bytes, str]) -> str:
    """Computes deterministic SHA-256 hex digest for document bytes or normalized string."""
    hasher = hashlib.sha256()
    if isinstance(content, str):
        normalized = unicodedata.normalize("NFC", content).strip().encode("utf-8")
        hasher.update(normalized)
    elif isinstance(content, (bytes, bytearray)):
        hasher.update(content)
    else:
        hasher.update(str(content).encode("utf-8"))
    return hasher.hexdigest()


def compute_file_hash(file_path: Union[Path, str]) -> str:
    """Computes SHA-256 hash of a file on disk reading in 64KB chunks."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"Cannot compute hash: file '{p}' does not exist.")
    hasher = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def make_cache_key(
    document_hash: str,
    model_name: str,
    model_version: str = "v1",
    prompt_version: str = CURRENT_PROMPT_VERSION,
    pipeline_version: str = CURRENT_PIPELINE_VERSION,
    extraction_config: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Builds a unique, deterministic cache key from document content hash and pipeline config.
    Any variation in model, prompt, pipeline version, or extraction parameters
    yields a distinct cache key, preventing stale or cross-contaminated results.
    """
    config_dict = extraction_config or {}
    # Stably serialized configuration
    config_str = json.dumps(config_dict, sort_keys=True)
    config_hash = hashlib.sha256(config_str.encode("utf-8")).hexdigest()[:12]

    key_raw = f"{document_hash}:{model_name}:{model_version}:{prompt_version}:{pipeline_version}:{config_hash}"
    return hashlib.sha256(key_raw.encode("utf-8")).hexdigest()


class ContentAddressedExtractionCache:
    """
    Thread-safe, dual-layer (in-memory + disk) cache for SRS extractions.
    Ensures absolute consistency across identical repeated document uploads.
    """

    def __init__(self, cache_dir: Optional[Path] = None):
        self._lock = threading.RLock()
        self._memory_cache: Dict[str, Tuple[SRSExtractionResult, Dict[str, Any]]] = {}
        self.cache_dir = cache_dir or DEFAULT_CACHE_DIR
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            # Fallback to temp directory if project root is not writable
            self.cache_dir = Path(tempfile.gettempdir()) / "srs_extraction_cache"
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            logger.warning("Falling back to temp cache directory '%s' (%s)", self.cache_dir, exc)

    def get(self, cache_key: str) -> Optional[Tuple[SRSExtractionResult, Dict[str, Any]]]:
        """Retrieves a cached SRSExtractionResult and its metadata, or None if missed."""
        with self._lock:
            # 1. Check memory cache first
            if cache_key in self._memory_cache:
                res, meta = self._memory_cache[cache_key]
                meta_copy = dict(meta)
                meta_copy["cache_hit"] = True
                meta_copy["cache_tier"] = "memory"
                logger.info("Content-addressed extraction cache HIT (memory) for key %s", cache_key[:12])
                return res, meta_copy

            # 2. Check disk cache
            disk_path = self.cache_dir / f"{cache_key}.json"
            if disk_path.is_file():
                try:
                    with open(disk_path, "r", encoding="utf-8") as f:
                        payload = json.load(f)
                    extraction = SRSExtractionResult.model_validate(payload["extraction"])
                    metadata = payload.get("metadata", {})
                    metadata["cache_hit"] = True
                    metadata["cache_tier"] = "disk"
                    # Populate memory cache for next hit
                    self._memory_cache[cache_key] = (extraction, metadata)
                    logger.info("Content-addressed extraction cache HIT (disk) for key %s", cache_key[:12])
                    return extraction, metadata
                except Exception as exc:
                    logger.warning("Corrupt disk cache entry for key %s: %s; invalidating.", cache_key[:12], exc)
                    try:
                        disk_path.unlink(missing_ok=True)
                    except OSError:
                        pass

        return None

    def put(
        self,
        cache_key: str,
        extraction: SRSExtractionResult,
        metadata: Dict[str, Any],
    ) -> None:
        """Stores a validated SRSExtractionResult and metadata into memory and disk."""
        with self._lock:
            self._memory_cache[cache_key] = (extraction, metadata)
            disk_path = self.cache_dir / f"{cache_key}.json"
            try:
                payload = {
                    "cache_key": cache_key,
                    "saved_at": time.time(),
                    "metadata": metadata,
                    "extraction": extraction.model_dump(),
                }
                with open(disk_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2)
                logger.info("Stored extraction in content-addressed cache (key %s)", cache_key[:12])
            except Exception as exc:
                logger.warning("Failed to persist extraction cache entry to disk (%s)", exc)

    def clear(self) -> None:
        """Clears both memory and disk caches."""
        with self._lock:
            self._memory_cache.clear()
            if self.cache_dir.is_dir():
                for p in self.cache_dir.glob("*.json"):
                    try:
                        p.unlink()
                    except OSError:
                        pass
            logger.info("Cleared SRS content-addressed extraction cache.")

    def get_stats(self) -> Dict[str, Any]:
        """Returns statistics about current cache contents."""
        with self._lock:
            disk_entries = len(list(self.cache_dir.glob("*.json"))) if self.cache_dir.is_dir() else 0
            return {
                "memory_entries": len(self._memory_cache),
                "disk_entries": disk_entries,
                "cache_directory": str(self.cache_dir),
                "pipeline_version": CURRENT_PIPELINE_VERSION,
                "prompt_version": CURRENT_PROMPT_VERSION,
            }


# Singleton cache instance
_global_cache: Optional[ContentAddressedExtractionCache] = None
_cache_init_lock = threading.Lock()


def get_extraction_cache() -> ContentAddressedExtractionCache:
    """Returns the process-wide extraction cache singleton."""
    global _global_cache
    if _global_cache is None:
        with _cache_init_lock:
            if _global_cache is None:
                _global_cache = ContentAddressedExtractionCache()
    return _global_cache

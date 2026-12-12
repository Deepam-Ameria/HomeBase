"""Settings, paths and a tiny JSON file cache."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"

load_dotenv(ROOT / ".env")

CLAUDE_MODEL = os.getenv("HOMEBASE_MODEL", "claude-sonnet-5-5")
USER_AGENT = "homebase-atl-demo/0.1"


def cache_key(namespace: str, payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return f"{namespace}-{hashlib.sha1(raw.encode()).hexdigest()[:16]}"


def cached(namespace: str, payload: Any, fn: Callable[[], Any], cache_dir: Path | None = None) -> Any:
    """Return the cached JSON result for (namespace, payload), or call fn() and cache it.

    Set HOMEBASE_NO_CACHE=1 to always call fn() (results are still written).
    """
    directory = cache_dir or CACHE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{cache_key(namespace, payload)}.json"
    if path.exists() and os.getenv("HOMEBASE_NO_CACHE") != "1":
        return json.loads(path.read_text(encoding="utf-8"))
    result = fn()
    path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return result

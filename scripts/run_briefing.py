"""Run one briefing from the command line and save it as JSON.

    uv run python scripts/run_briefing.py "I'm renting near 680 Lee St SW, I have kids and no car. What should I know?"
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homebase.briefing import build_briefing  # noqa: E402

question = " ".join(sys.argv[1:]) or "I'm renting near 680 Lee St SW in West End. I have kids and no car. What should I know?"
start = time.time()
b = build_briefing(question, progress=lambda m: print(f"[{time.time() - start:5.1f}s] {m}"))
out = Path(__file__).resolve().parent.parent / "data" / "latest_briefing.json"
out.write_text(json.dumps(b.model_dump(), indent=2), encoding="utf-8")
print(f"\nDone in {time.time() - start:.1f}s -> {out}")
print(b.short_version.text)
print(f"{len(b.timeline)} timeline items, {len(b.gaps)} gaps, {len(b.places)} pins, {len(b.sources)} sources")

"""Run one vendor report and save it.

    uv run python scripts/run_vendor.py "I'm thinking of opening a taco place near 680 Lee St SW. Is it a good spot?"
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from homebase.vendor import build_vendor_report  # noqa: E402

question = " ".join(sys.argv[1:]) or "I'm thinking of opening a taco place near 680 Lee St SW in West End. Is it a good spot?"
start = time.time()
r = build_vendor_report(question, progress=lambda m: print(f"[{time.time() - start:5.1f}s] {m}"))
out = Path(__file__).resolve().parent.parent / "data" / "latest_vendor_report.json"
out.write_text(json.dumps(r.model_dump(), indent=2), encoding="utf-8")
print(f"\nDone in {time.time() - start:.1f}s -> {out}\n")
print(f"VERDICT: {r.verdict.rating.upper()} | {r.verdict.headline}\n{r.verdict.summary}\n")
if r.nearest_station:
    print(f"Nearest MARTA: {r.nearest_station.name} ({r.nearest_station.walk_min} min walk)")
for f in r.factors:
    print(f"  [{f.signal:>7}] {f.label}: {f.finding}")
print("\nCompetitors:")
for c in r.competitors:
    print(f"  - {c.name} {c.rating or ''} stars  + {'; '.join(c.praised[:2])}  - {'; '.join(c.complaints[:2])}")
print("\nOpportunities:", *[f"\n  * {o}" for o in r.verdict.opportunities])
print(f"\n{len(r.places)} pins, {len(r.sources)} sources")

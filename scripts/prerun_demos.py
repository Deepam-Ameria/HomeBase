"""Pre-run the demo questions so they're cached (instant and offline-safe during the presentation).

    uv run python scripts/prerun_demos.py

Writes data/demo_briefing_<slug>.json for each. Afterwards the watch baselines are reset so the
first live view still shows "what's new", and a second "Check now" shows nothing new.
"""
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from homebase.briefing import build_briefing  # noqa: E402

DEMOS = {
    "west_end": "I'm renting near 680 Lee St SW in West End. I have kids and no car. What should I know?",
    "old_fourth_ward": "I'm thinking of buying a condo near 675 Ponce de Leon Ave NE. What is the city planning around me, and how do I have a say?",
    "adair_park": "I'm a senior thinking of buying a house in Adair Park. I need healthcare and a pharmacy nearby. What should I know?",
}


def run(item):
    slug, q = item
    t = time.time()
    try:
        b = build_briefing(q)
    except Exception as exc:
        return slug, f"FAILED: {exc}"
    (ROOT / "data" / f"demo_briefing_{slug}.json").write_text(json.dumps(b.model_dump(), indent=2), encoding="utf-8")
    return slug, (f"{time.time() - t:.0f}s | {b.geo.neighborhood} NPU-{b.geo.npu} D{b.geo.council_district} | "
                  f"{len(b.timeline)} timeline, {len(b.gaps)} gaps, {len(b.places)} pins, "
                  f"{len(b.sources)} sources, {len(b.watch.changes)} watch changes")


if __name__ == "__main__":
    only = sys.argv[1:]
    items = [(k, v) for k, v in DEMOS.items() if not only or k in only]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for slug, status in pool.map(run, items):
            print(f"{slug}: {status}")
    shutil.rmtree(ROOT / "data" / "watch", ignore_errors=True)
    print("watch baselines reset")

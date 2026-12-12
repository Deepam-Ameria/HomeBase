"""Pre-run the 'Stay in your neighborhood' demo questions (briefing + map/contacts enrichment).

    uv run python scripts/prerun_stay.py
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "app")]

from enrich import enrich  # noqa: E402
from homebase.briefing import build_briefing  # noqa: E402

DEMOS = {
    "west_end_owner": "I've owned my house near 680 Lee St SW in West End for 30 years and I'm retired. "
                      "My property taxes keep going up with all the new development. Can I afford to stay, and what help is there?",
    "adair_park_renter": "I rent an apartment in Adair Park with my two kids. New development is coming in. "
                         "Will my rent go up, and what protects us from being pushed out?",
    "vine_city_senior": "I'm a senior homeowner in Vine City and my house needs repairs. "
                        "What's being built around me, and what programs can help me stay?",
}


def run(item):
    slug, q = item
    t = time.time()
    try:
        b = build_briefing(q).model_dump()
        b["_enrich"] = enrich(b)
        (ROOT / "data" / f"demo_stay_{slug}.json").write_text(json.dumps(b, indent=2), encoding="utf-8")
        return f"{slug}: OK in {time.time() - t:.0f}s, {len(b['timeline'])} timeline, {len(b['gaps'])} gaps " \
               f"({', '.join(g['category'] for g in b['gaps'])}), {b['geo'].get('neighborhood')}"
    except Exception as ex:
        return f"{slug}: FAILED {type(ex).__name__}: {ex}"


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        for line in pool.map(run, DEMOS.items()):
            print(line, flush=True)

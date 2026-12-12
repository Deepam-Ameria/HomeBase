"""'Your voice' from local official data: council member + NPU meetings. No API calls."""
from __future__ import annotations

import json
from datetime import datetime
from functools import lru_cache
from typing import Optional

from homebase.config import DATA_DIR
from homebase.models.briefing import CouncilMember, Geo, Meeting, NPUInfo, Voice

COUNCIL_URL = "https://citycouncil.atlantaga.gov/council-members"
NPU_URL = "https://www.atlantaga.gov/government/departments/city-planning/neighborhood-planning-units"


@lru_cache(maxsize=1)
def _members() -> list[dict]:
    path = DATA_DIR / "atlanta_council_members.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


@lru_cache(maxsize=1)
def _npus() -> dict:
    path = DATA_DIR / "atlanta_npus.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def council_member(district: Optional[str]) -> CouncilMember:
    if not district:
        return CouncilMember(url=COUNCIL_URL)
    for m in _members():
        if str(m.get("district")) == str(district):
            return CouncilMember(name=m.get("name"), district=f"District {district}",
                                 url=m.get("url") or COUNCIL_URL)
    return CouncilMember(district=f"District {district}", url=COUNCIL_URL)


def _parse_calendar(entry: str) -> Optional[str]:
    """'Wed 2026-11-18 7:00 PM' -> '2026-11-18'."""
    for token in entry.split():
        try:
            return datetime.strptime(token, "%Y-%m-%d").date().isoformat()
        except ValueError:
            continue
    return None


def npu_meetings(npu: Optional[str], today: Optional[str] = None) -> tuple[NPUInfo, list[Meeting]]:
    if not npu:
        return NPUInfo(url=NPU_URL), []
    info = _npus().get(npu, {})
    url = info.get("url") or NPU_URL
    today = today or datetime.now().date().isoformat()
    meetings = []
    for entry in info.get("calendar_2026", []):
        date = _parse_calendar(entry)
        if date and date >= today:
            meetings.append(Meeting(title=f"NPU-{npu} monthly meeting", date=date, url=url))
    return NPUInfo(name=f"NPU-{npu}", meets=info.get("meets"), url=url), meetings


def build_voice(geo: Geo, today: Optional[str] = None) -> Voice:
    npu_info, meetings = npu_meetings(geo.npu, today)
    meetings.append(Meeting(title="City Council Zoning Committee", url="https://citycouncil.atlantaga.gov/"))
    return Voice(council_member=council_member(geo.council_district), npu=npu_info, meetings=meetings)

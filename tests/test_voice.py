import json

from homebase.config import DATA_DIR
from homebase.models.briefing import Geo
from homebase.voice import COUNCIL_URL, build_voice, council_member, npu_meetings

MEMBERS = json.loads((DATA_DIR / "atlanta_council_members.json").read_text(encoding="utf-8"))


def test_council_member_known():
    m = council_member("4")
    assert m.name in {x["name"] for x in MEMBERS}
    assert m.district == "District 4"


def test_council_member_unknown():
    m = council_member("99")
    assert m.name is None and m.district == "District 99" and m.url == COUNCIL_URL


def test_council_member_none():
    assert council_member(None).url == COUNCIL_URL


def test_npu_meetings_iso_and_filtered():
    info, meetings = npu_meetings("T", today="2026-01-01")
    assert info.name == "NPU-T"
    assert meetings and all(len(m.date) == 10 and m.date[4] == "-" for m in meetings)
    later = sorted(m.date for m in meetings)[-1]
    _, fewer = npu_meetings("T", today=later)
    assert len(fewer) < len(meetings) or len(meetings) == 1
    assert all(m.date >= later for m in fewer)
    _, none = npu_meetings("T", today="2099-01-01")
    assert none == []


def test_build_voice_includes_zoning_committee():
    for geo in (Geo(), Geo(npu="T", council_district="4")):
        v = build_voice(geo, today="2026-01-01")
        assert any("Zoning Committee" in m.title for m in v.meetings)

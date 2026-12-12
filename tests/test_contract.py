import json

import pytest
from pydantic import ValidationError

from homebase.config import DATA_DIR
from homebase.models.briefing import Briefing, Gap, Place, TimelineEvent

SAMPLE = json.loads((DATA_DIR / "sample_briefing.json").read_text(encoding="utf-8"))


def test_sample_validates():
    Briefing.model_validate(SAMPLE)


def test_dump_has_same_top_level_keys_as_sample():
    dumped = Briefing.model_validate(SAMPLE).model_dump()
    assert set(dumped) == set(SAMPLE) - {"_note"}


def test_nested_keys_match_sample():
    dumped = Briefing.model_validate(SAMPLE).model_dump()
    for key in ("query", "geo", "short_version", "voice", "watch"):
        assert set(SAMPLE[key]) <= set(dumped[key]), key


def test_timeline_status_rejects_bad_value():
    with pytest.raises(ValidationError):
        TimelineEvent(status="maybe", title="t", summary="s")


def test_gap_city_status_rejects_bad_value():
    with pytest.raises(ValidationError):
        Gap(category="c", label="l", description="d", city_status="someday")


def test_place_kind_rejects_bad_value():
    with pytest.raises(ValidationError):
        Place(name="x", kind="spaceport", lat=1.0, lon=2.0)

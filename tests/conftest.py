import pytest

from homebase.models.briefing import Watch


@pytest.fixture(autouse=True)
def _no_live_watch(monkeypatch):
    """Keep unit tests offline: the briefing pipeline's watch step never hits Tavily."""
    import homebase.briefing as briefing
    monkeypatch.setattr(briefing, "check_area", lambda geo: Watch(last_checked="2026-12-12T00:00:00"))

    def _blocked(*a, **k):
        raise AssertionError("live Tavily call in a unit test")
    monkeypatch.setattr("homebase.watch.search_fresh", _blocked)

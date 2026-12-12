from homebase.config import cached


def test_cached_writes_then_reuses(tmp_path, monkeypatch):
    monkeypatch.delenv("HOMEBASE_NO_CACHE", raising=False)
    calls = []

    def fn():
        calls.append(1)
        return {"v": len(calls)}

    assert cached("ns", {"a": 1}, fn, cache_dir=tmp_path) == {"v": 1}
    assert cached("ns", {"a": 1}, fn, cache_dir=tmp_path) == {"v": 1}
    assert len(calls) == 1
    assert len(list(tmp_path.glob("ns-*.json"))) == 1


def test_no_cache_env_forces_recompute(tmp_path, monkeypatch):
    calls = []

    def fn():
        calls.append(1)
        return len(calls)

    monkeypatch.delenv("HOMEBASE_NO_CACHE", raising=False)
    cached("ns", "p", fn, cache_dir=tmp_path)
    monkeypatch.setenv("HOMEBASE_NO_CACHE", "1")
    assert cached("ns", "p", fn, cache_dir=tmp_path) == 2
    assert len(calls) == 2

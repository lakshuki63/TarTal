from __future__ import annotations

import numpy as np
import pytest

from tartal.listen.cache import Cache


@pytest.fixture
def cache(tmp_path):
    return Cache("abc123", root=tmp_path)


def test_json_miss_then_hit(cache):
    calls = []

    def fn():
        calls.append(1)
        return {"x": 1}

    assert cache.get_or_compute("beats", "v1", fn) == {"x": 1}
    assert cache.last_hit is False
    assert cache.get_or_compute("beats", "v1", fn) == {"x": 1}
    assert cache.last_hit is True
    assert len(calls) == 1


def test_version_bump_reruns(cache):
    calls = []

    def fn():
        calls.append(1)
        return {"n": len(calls)}

    cache.get_or_compute("beats", "v1", fn)
    assert cache.get_or_compute("beats", "v2", fn) == {"n": 2}
    assert cache.last_hit is False


def test_force_recomputes(cache):
    calls = []

    def fn():
        calls.append(1)
        return {"n": len(calls)}

    cache.get_or_compute("beats", "v1", fn)
    assert cache.get_or_compute("beats", "v1", fn, force=True) == {"n": 2}


def test_npz_round_trip(cache):
    arr = np.arange(5, dtype=np.float32)
    out = cache.get_or_compute("f0", "v1", lambda: {"f0": arr, "src": np.array("vocals")}, "npz")
    again = cache.get_or_compute("f0", "v1", lambda: pytest.fail("recomputed"), "npz")
    np.testing.assert_array_equal(again["f0"], arr)
    assert str(again["src"]) == "vocals" == str(out["src"])


def test_wav_stems_round_trip(cache):
    stems = {"bass": np.zeros(100, np.float32), "vocals": np.full(100, 0.5, np.float32)}
    cache.get_or_compute_stems("separate", "v1", ("bass", "vocals"), 44100, lambda: stems)
    again = cache.get_or_compute_stems(
        "separate", "v1", ("bass", "vocals"), 44100, lambda: pytest.fail("recomputed")
    )
    assert cache.last_hit
    np.testing.assert_allclose(again["vocals"], 0.5, atol=1e-4)
    assert cache.stem_path("separate", "v1", "bass").exists()


def test_atomic_write_leaves_no_partial_file(cache):
    def boom():
        raise RuntimeError("model crashed")

    with pytest.raises(RuntimeError):
        cache.get_or_compute("beats", "v1", boom)
    assert not any(cache.dir.glob("*")) if cache.dir.exists() else True


def test_version_with_unsafe_chars_is_a_valid_name(cache):
    cache.get_or_compute("demucs", "htdemucs_6s@4.0.1 seg:7.8/x", lambda: {"ok": True})
    assert cache.last_hit is False
    assert cache.get_or_compute("demucs", "htdemucs_6s@4.0.1 seg:7.8/x", dict) == {"ok": True}


def test_hit_flag_reflects_the_outer_step_when_fn_reads_the_cache(cache):
    cache.get_or_compute("inner", "v1", lambda: {"a": 1})

    def outer():
        cache.get_or_compute("inner", "v1", dict)  # a hit inside the computation
        return {"b": 2}

    cache.get_or_compute("outer", "v1", outer)
    assert cache.last_hit is False

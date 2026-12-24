"""/tab and /export: same result as arrange(), parameters, memo."""

from __future__ import annotations

import io

import pretty_midi
import pytest

from tartal.api import main
from tartal.arrange.arranger import arrange
from tartal.eval.notes import tab_notes
from tartal.render.alphatex import render_alphatex
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabResponse


def leadsheet(api, job_id) -> LeadSheet:
    r = api.client.get(f"/api/jobs/{job_id}/leadsheet")
    return LeadSheet.model_validate(r.json())


def test_tab_equals_arrange(api):
    job_id = api.ready(level=2, profile={"max_span_mm": 90, "scale_length_mm": 628})
    ls = leadsheet(api, job_id)
    # defaults come from the upload
    got = TabResponse.model_validate(api.client.get(f"/api/jobs/{job_id}/tab").json())
    hand = HandProfile(max_span_mm=90, scale_length_mm=628, level=2)
    want = arrange(ls, hand, 2, ArrangeOptions(use_lm=False))
    assert got.tab == want and got.alphatex == render_alphatex(want)
    # the query overrides them
    q = {"level": 4, "span": 110, "scale": 650, "capo": 2, "texture": "melody", "sections": "P1"}
    got = TabResponse.model_validate(api.client.get(f"/api/jobs/{job_id}/tab", params=q).json())
    hand = HandProfile(max_span_mm=110, scale_length_mm=650, level=4)
    options = ArrangeOptions(capo=2, texture="melody", sections=["P1"], use_lm=False)
    assert got.tab == arrange(ls, hand, 4, options)


@pytest.mark.parametrize(
    "q",
    [
        {"level": 0},
        {"level": 6},
        {"span": 59},
        {"span": 151},
        {"scale": 539},
        {"scale": 681},
        {"span": "nan"},
        {"capo": 8},
        {"capo": "high"},
        {"texture": "strum"},
        {"tala": "waltz"},
        {"tala": "dadra"},  # not the tala of this lead sheet
        {"sections": "P99"},
    ],
)
def test_bad_params(api, q):
    job_id = api.ready()
    r = api.client.get(f"/api/jobs/{job_id}/tab", params=q)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PARAMS"


def test_same_request_is_arranged_once(api, monkeypatch):
    calls = []

    def counting(*a):
        calls.append(a)
        return arrange(*a)

    monkeypatch.setattr(main, "arrange", counting)
    job_id = api.ready()
    url = f"/api/jobs/{job_id}/tab"
    first = api.client.get(url, params={"capo": 0})
    assert api.client.get(url, params={"capo": 0}).content == first.content
    assert api.client.get(f"/api/jobs/{job_id}/export", params={"capo": 0}).status_code == 200
    assert len(calls) == 1
    api.client.get(url, params={"capo": 1})
    assert len(calls) == 2


def test_memo_drops_the_oldest():
    memo = main.Memo(size=2)
    for k in "abc":
        memo.put((k,), k)
        memo.get(("a",))
    assert set(memo.items) == {("a",), ("c",)}


def test_export(api):
    job_id = api.ready()
    tab = TabResponse.model_validate(api.client.get(f"/api/jobs/{job_id}/tab").json())
    url = f"/api/jobs/{job_id}/export"
    r = api.client.get(url, params={"fmt": "alphatex"})
    assert r.text == tab.alphatex and "attachment" in r.headers["content-disposition"]
    r = api.client.get(url, params={"fmt": "midi"})
    assert r.headers["content-type"] == "audio/midi"
    got = pretty_midi.PrettyMIDI(io.BytesIO(r.content)).instruments[0].notes
    want = tab_notes(tab.tab)
    assert sorted(n.pitch for n in got) == sorted(n.midi for n in want)
    starts = sorted((n.start, n.pitch) for n in got)
    for (t, p), n in zip(starts, sorted(want, key=lambda n: (n.onset, n.midi)), strict=True):
        assert p == n.midi and t == pytest.approx(n.onset, abs=0.005)
    assert api.client.get(url, params={"fmt": "gp"}).status_code == 422


def test_lead_sheet_file_gone(api):
    job_id = api.ready()
    job = api.store.get(job_id)
    api.storage.leadsheet_path(job.sha, job.variant).unlink()
    for route in ("tab", "leadsheet"):
        assert api.client.get(f"/api/jobs/{job_id}/{route}").status_code == 404

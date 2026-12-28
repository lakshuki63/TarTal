from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from tartal import __version__
from tartal.cli import app
from tartal.config import load_config, scale_length_mm

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_bench_without_a_config_exits_2(tmp_path):
    result = runner.invoke(app, ["bench", str(tmp_path / "x.yaml")])
    assert result.exit_code == 2
    assert "FileNotFoundError" in result.stdout


GOLDEN_LS = Path(__file__).parents[1] / "golden" / "golden.leadsheet.json"


def test_arrange_then_render(tmp_path):
    tab = tmp_path / "golden.level3.tab.json"
    r = runner.invoke(
        app, ["arrange", str(GOLDEN_LS), "--level", "3", "--capo", "0", "--out", str(tab)]
    )
    assert r.exit_code == 0, r.stdout
    assert "level 3" in r.stdout and tab.exists()
    tex, page = tmp_path / "g.alphatex", tmp_path / "g.html"
    r = runner.invoke(
        app, ["render", str(tab), "--alphatex", str(tex), "--html", str(page), "--title", "golden"]
    )
    assert r.exit_code == 0, r.stdout
    golden_tex = (GOLDEN_LS.parent / "golden.level3.alphatex").read_text(encoding="utf-8")
    assert tex.read_text(encoding="utf-8") == golden_tex
    html = page.read_text(encoding="utf-8")
    assert "@coderline/alphatab@1.9.0/dist/alphaTab.min.mjs" in html
    assert "__TARTAL" not in html and "__ALPHATAB" not in html
    r = runner.invoke(app, ["render", str(tab)])
    assert r.exit_code == 0 and r.stdout.startswith("\\title")


def test_arrange_capo_auto_and_texture(tmp_path):
    tab = tmp_path / "g.tab.json"
    r = runner.invoke(
        app,
        [
            "arrange",
            str(GOLDEN_LS),
            "--level",
            "5",
            "--texture",
            "fingerstyle_full",
            "--out",
            str(tab),
        ],
    )
    assert r.exit_code == 0, r.stdout
    assert "capo search" in r.stdout
    data = json.loads(tab.read_text(encoding="utf-8"))
    assert data["schema_version"] == "1.2" and data["summary"]["capo_auto"] is True
    assert sorted(data["summary"]["capo_costs"], key=int) == [str(c) for c in range(8)]
    bad = runner.invoke(app, ["arrange", str(GOLDEN_LS), "--texture", "strumming"])
    assert bad.exit_code == 2


def test_arrange_bad_input_exits_2(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert runner.invoke(app, ["arrange", str(bad)]).exit_code == 2
    assert runner.invoke(app, ["arrange", str(GOLDEN_LS), "--capo", "9"]).exit_code == 2
    assert runner.invoke(app, ["render", str(bad)]).exit_code == 2


def test_listen_missing_file_exits_2(tmp_path):
    result = runner.invoke(app, ["listen", str(tmp_path / "nope.wav")])
    assert result.exit_code == 2
    assert "FileNotFoundError" in result.stdout


def test_guitar_scale_lengths():
    expected = {
        "classical": 650,
        "acoustic": 645,
        "electric_gibson": 628,
        "electric_fender": 648,
        "three_quarter": 580,
    }
    assert {k: scale_length_mm(k) for k in expected} == expected


def test_levels_config_loads():
    assert "levels" in load_config("levels")

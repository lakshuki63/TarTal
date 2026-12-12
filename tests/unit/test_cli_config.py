from __future__ import annotations

from typer.testing import CliRunner

from tartal import __version__
from tartal.cli import app
from tartal.config import load_config, scale_length_mm

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_stub_commands_exit_nonzero():
    result = runner.invoke(app, ["arrange", "song.leadsheet.json"])
    assert result.exit_code == 1
    assert "stage 4" in result.stdout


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

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tartal.arrange.arranger import arrange
from tartal.schema import ArrangeOptions, ChatParams, HandProfile, LeadSheet, TabIR

GOLDEN = Path(__file__).parents[2] / "golden" / "golden.leadsheet.json"


def _tab_for(ls: LeadSheet, p: ChatParams) -> TabIR:
    hand = HandProfile(max_span_mm=p.span, scale_length_mm=p.scale, level=p.level)
    options = ArrangeOptions(capo=p.capo, texture=p.texture, overrides=p.parts)
    return arrange(ls, hand, p.level, options)


@pytest.fixture(scope="session")
def tab_for() -> Callable[[LeadSheet, ChatParams], TabIR]:
    return _tab_for


@pytest.fixture(scope="session")
def ls() -> LeadSheet:
    return LeadSheet.model_validate_json(GOLDEN.read_text(encoding="utf-8"))


@pytest.fixture
def params() -> ChatParams:
    return ChatParams(level=3, span=100, scale=645, capo=2)


@pytest.fixture(scope="session")
def tab(ls) -> TabIR:
    return _tab_for(ls, ChatParams(level=3, span=100, scale=645, capo=2))

"""Self-contained HTML viewer page: alphaTab (pinned, CDN) + the tab's alphaTex embedded."""

from __future__ import annotations

import html
import json
from importlib.resources import files

from tartal.schema import TabIR

from .alphatex import ALPHATAB_VERSION, render_alphatex


def viewer_template() -> str:
    return files("tartal.render").joinpath("viewer.html").read_text(encoding="utf-8")


def _js_string(text: str | None) -> str:
    """JSON literal safe inside a <script> element."""
    return json.dumps(text).replace("</", "<\\/").replace("<!--", "<\\!--")


def viewer_page(alphatex: str | None, title: str = "TarTal tab") -> str:
    """The viewer page with ``alphatex`` embedded (``None`` = standalone: ?file= or paste)."""
    page = viewer_template()
    return (
        page.replace("__ALPHATAB_VERSION__", ALPHATAB_VERSION)
        .replace("__TARTAL_TITLE__", html.escape(title))
        .replace("__TARTAL_ALPHATEX__", _js_string(alphatex))
    )


def render_html(tab: TabIR, title: str = "TarTal tab") -> str:
    return viewer_page(render_alphatex(tab, title=title), title=title)

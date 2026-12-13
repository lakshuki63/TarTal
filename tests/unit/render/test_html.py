from __future__ import annotations

import json
import re

from tartal.render.html import viewer_page


def _embedded(page: str) -> object:
    m = re.search(r"const EMBEDDED = (.*?);  //", page)
    assert m
    return json.loads(m.group(1).replace("<\\/", "</").replace("<\\!--", "<!--"))


def test_embeds_alphatex_safely() -> None:
    tex = '\\title "a</script><!--b"\n1.1.4 |\n'
    page = viewer_page(tex, title="<x>")
    assert "</script><!--b" not in page
    assert _embedded(page) == tex
    assert "<title>&lt;x&gt; · TarTal</title>" in page


def test_standalone_page_has_null_tex() -> None:
    page = viewer_page(None)
    assert _embedded(page) is None
    assert "1.9.0" in page and "__" not in re.sub(r"__proto__", "", page.split("<script")[0])

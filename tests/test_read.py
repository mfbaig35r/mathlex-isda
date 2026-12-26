"""Reading agreements: kernel readers for text and HTML, a text layer for PDF."""

from __future__ import annotations

from pathlib import Path

import pytest

from mathlex_isda import read

HTML = """<html><body><table><tr><td>(C)</td>
<td>&#8220;Minimum Transfer Amount&#8221; means with respect to Party A:
<b>$100,000</b></td></tr></table></body></html>"""


def test_html_is_read_by_the_kernel_through_tables_and_inline_markup():
    agreement = read.from_bytes(HTML.encode(), read.HTML, "annex.htm")
    assert agreement.layer is None
    cell = agreement.passages[-1]
    assert cell.path[:2] == ("body", "table")
    assert cell.text.endswith("Party A:\n$100,000") or cell.text.endswith(
        "Party A: $100,000"
    )


def test_a_text_layer_keeps_paragraphs_and_joins_their_lines():
    layer = read.layer_text("  first   line\n   wraps here\n\n\nsecond\fthird\n")
    assert layer == "first line wraps here\n\nsecond\n\nthird\n"


def test_a_text_layer_drops_what_the_kernel_refuses():
    layer = read.layer_text("a\ufffcb\x07c\n\n# not a heading\n")
    assert layer == "a b c\n\n # not a heading\n"
    passages = read.from_bytes(layer.encode(), read.TEXT, "layer").passages
    assert [p.text for p in passages] == ["a b c", " # not a heading"]


def test_an_unknown_file_type_is_refused_with_a_reason(tmp_path: Path):
    path = tmp_path / "annex.rtf"
    path.write_text("x")
    with pytest.raises(read.UnreadableError, match="not a file type the kit reads"):
        read.read(path)


def test_text_the_kernel_refuses_is_refused_with_a_reason():
    with pytest.raises(read.UnreadableError, match=r"annex\.txt"):
        read.from_bytes(b"\xff\xfe", read.TEXT, "annex.txt")

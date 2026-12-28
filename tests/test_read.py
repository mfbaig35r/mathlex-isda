"""Reading agreements: kernel readers for text and HTML, a text layer for PDF."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import RECORD, annex_text, finding

from mathlex_isda import read
from mathlex_isda.check import check
from mathlex_isda.record import Record
from mathlex_isda.report import Result, render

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


REPEATED = (
    '<html><body><p id="TAB2">(B) <a id=TAB2 name="x">&#8220;Minimum Transfer Amount&#8221;</a> '
    "means with respect to Party A: <b ID='TAB2'>$100,000</b></p>"
    '<p id="other">Unchanged <br id="TAB2"/>text</p></body></html>'
)


def test_a_page_with_a_repeated_id_is_read_from_a_copy_without_the_repeats():
    agreement = read.from_bytes(REPEATED.encode(), read.HTML, "annex.htm")
    assert agreement.layer is not None
    assert agreement.layer.called == "a copy with repeated ids removed"
    assert agreement.layer.engine == "mathlex-isda"
    assert agreement.layer.of.startswith("sha256:")
    assert agreement.media_type == read.HTML
    assert "$100,000" in agreement.passages[0].text


def test_removing_repeated_ids_changes_nothing_a_reader_sees():
    cleaned = read.without_repeated_ids(REPEATED)
    assert cleaned == (
        '<html><body><p id="TAB2">(B) <a name="x">&#8220;Minimum Transfer Amount&#8221;</a> '
        "means with respect to Party A: <b>$100,000</b></p>"
        '<p id="other">Unchanged <br/>text</p></body></html>'
    )
    once = (
        REPEATED.replace(" id=TAB2", "")
        .replace(" ID='TAB2'", "")
        .replace(' id="TAB2"/', "/")
    )
    assert read.without_repeated_ids(once) == once
    shown = [
        p.text for p in read.from_bytes(cleaned.encode(), read.HTML, "a.htm").passages
    ]
    assert shown == [
        p.text for p in read.from_bytes(REPEATED.encode(), read.HTML, "a.htm").passages
    ]


def test_a_page_read_from_a_copy_says_so_in_the_report():
    paragraphs = annex_text().strip().split("\n\n")
    page = (
        "<html><body>"
        + "".join(f'<p id="TAB1">{p}</p>' for p in paragraphs)
        + "</body></html>"
    )
    agreement = read.from_bytes(page.encode(), read.HTML, "annex.htm")
    report = check(agreement, Record(RECORD), "csa-1994-ny")
    found = finding(report, "mta.party_a")
    assert (found.result, found.from_layer) == (
        Result.MATCH,
        "a copy with repeated ids removed",
    )
    assert (
        "mta.party_a: Match, from a copy with repeated ids removed. Record: 250000"
        in render(report)
    )
    wrong = check(agreement, Record({**RECORD, "mta.party_a": "1"}), "csa-1994-ny")
    assert finding(wrong, "mta.party_a").result is Result.MISMATCH


def test_a_page_the_kernel_refuses_for_another_reason_is_still_refused():
    page = "<html><body><p>Annex</p><form><input></form></body></html>"
    with pytest.raises(read.UnreadableError, match="unsupported_element"):
        read.from_bytes(page.encode(), read.HTML, "annex.htm")


def test_a_page_nested_too_deeply_is_refused_with_a_reason_not_a_crash():
    """Found by the fourth held-out test: a large filing nested its markup
    past what the kernel's reader can follow, and the kit crashed."""
    depth = 20_000
    page = (
        "<html><body>"
        + "<div>" * depth
        + "<p>Annex</p>"
        + "</div>" * depth
        + "</body></html>"
    )
    with pytest.raises(read.UnreadableError, match="nested too deeply"):
        read.from_bytes(page.encode(), read.HTML, "annex.htm")
    repeated = page.replace("<p>Annex</p>", '<p id="a">Annex</p><p id="a">again</p>')
    with pytest.raises(read.UnreadableError, match="nested too deeply"):
        read.from_bytes(repeated.encode(), read.HTML, "annex.htm")


def test_each_paragraph_of_a_pdf_keeps_its_page():
    extracted = "one\n\ntwo\f\f# three\nwraps\f"
    paragraphs = read.paged(extracted)
    assert paragraphs == [(1, "one"), (1, "two"), (3, " # three wraps")]
    data = read.layer_text(extracted).encode()
    passages = read.from_bytes(data, read.TEXT, "a.pdf").passages
    assert [p.page for p in passages] == [None, None, None]
    assert [p.page for p in read.with_pages(passages, paragraphs)] == [1, 1, 3]
    # If the paragraphs are not the same ones, no page is given.
    assert read.with_pages(passages, paragraphs[1:]) == passages

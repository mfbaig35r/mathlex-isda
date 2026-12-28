"""Read an agreement file into text with stable positions.

HTML, Word and plain text are read by the kernel's own readers, so a position
the finder reports is the position the kernel checks. A PDF is never read by
the kernel: its words are extracted with ``pdftotext`` into a text layer, which
goes into the bundle as the source, with the hash of the original.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from importlib import metadata
from pathlib import Path

from mathlex_kernel.core import canonical, model
from mathlex_kernel.readers import docx, html, text

TEXT = "text/plain"
HTML = "text/html"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

READERS = {TEXT: text.read, HTML: html.read, DOCX: docx.read}
MEDIA_TYPES = {".txt": TEXT, ".htm": HTML, ".html": HTML, ".docx": DOCX}

LAYER_SETTINGS = (
    "-layout; each paragraph on one line with single spaces; characters the "
    "kernel refuses replaced by a space; a space put before a paragraph that "
    "starts with #"
)
# What the kernel's text reader refuses (kernel/spec/readers/text.md, section 1).
REFUSED = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\ufffc]")


class UnreadableError(Exception):
    """The agreement cannot be read. The message says why, for a person."""


@dataclass(frozen=True)
class Passage:
    """One paragraph of the agreement: where the kernel finds it, and its text."""

    path: tuple[str | int, ...]
    text: str
    # The page of the PDF it is on, counting the file's pages from 1.
    page: int | None = None


@dataclass(frozen=True)
class Layer:
    """How a layer was made from an original the kernel does not read, as the
    bundle records it, and what to call it in a report."""

    of: str
    engine: str
    version: str
    settings: str
    called: str = "PDF text"


@dataclass(frozen=True)
class Agreement:
    """An agreement as the bundle carries it and as the kernel reads it."""

    data: bytes
    media_type: str
    passages: tuple[Passage, ...]
    layer: Layer | None = None


def read(path: Path) -> Agreement:
    """Read an agreement by its file extension."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix not in MEDIA_TYPES:
        kinds = ", ".join(sorted([*MEDIA_TYPES, ".pdf"]))
        raise UnreadableError(f"{path.name}: not a file type the kit reads ({kinds})")
    return from_bytes(path.read_bytes(), MEDIA_TYPES[suffix], path.name)


def from_bytes(
    data: bytes, media_type: str, name: str, layer: Layer | None = None
) -> Agreement:
    """Read bytes with the kernel's reader for their media type. An HTML page
    the kernel refuses for a repeated ``id`` is read from a copy without the
    repeats, carried as a layer of the original."""
    try:
        document = READERS[media_type](data)
    except model.ReaderError as error:
        if media_type == HTML and error.code == REPEATED_ID and layer is None:
            return _without_repeated_ids(data, name)
        raise UnreadableError(f"{name}: {error}") from error
    except RecursionError as error:
        # The kernel's readers walk a document's nesting, and Python limits how
        # deep that can go. A page nested past the limit cannot be read.
        raise UnreadableError(
            f"{name}: this file is nested too deeply to read. Its markup has more "
            "levels inside one another than the reader can follow"
        ) from error
    passages = tuple(
        Passage(tuple(path), paragraph.text)
        for path, paragraph in model.paragraphs(document)
    )
    return Agreement(data, media_type, passages, layer)


REPEATED_ID = "duplicate_anchor"
ID_ATTRIBUTE = re.compile(r"""\sid\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)
ID_SETTINGS = (
    "each id attribute that repeats an earlier one removed; the first of each "
    "kept; nothing else changed"
)


class _RepeatedIds(HTMLParser):
    """Finds the start tags whose ``id`` repeats an earlier one."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.lines = [0]
        for line in text.splitlines(keepends=True):
            self.lines.append(self.lines[-1] + len(line))
        self.seen: set[str] = set()
        self.repeats: list[tuple[int, int]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del tag
        identifier = next((value for name, value in attrs if name == "id"), None)
        if identifier is None:
            return
        if identifier not in self.seen:
            self.seen.add(identifier)
            return
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        self.repeats.append((start, start + len(self.get_starttag_text() or "")))

    handle_startendtag = handle_starttag


def without_repeated_ids(page: str) -> str:
    """An HTML page with every ``id`` that repeats an earlier one removed.
    Nothing a reader sees changes: an ``id`` shows no text."""
    finder = _RepeatedIds(page)
    finder.feed(page)
    finder.close()
    pieces, end = [], 0
    for start, stop in finder.repeats:
        pieces += [page[end:start], ID_ATTRIBUTE.sub("", page[start:stop], count=1)]
        end = stop
    return "".join(pieces) + page[end:]


def _without_repeated_ids(original: bytes, name: str) -> Agreement:
    try:
        page = original.decode("utf-8")
    except UnicodeDecodeError as error:
        raise UnreadableError(f"{name}: not UTF-8 text") from error
    layer = Layer(
        of=canonical.content_address(original),
        engine="mathlex-isda",
        version=metadata.version("mathlex-isda"),
        settings=ID_SETTINGS,
        called="a copy with repeated ids removed",
    )
    return from_bytes(without_repeated_ids(page).encode(), HTML, name, layer)


def layer_text(extracted: str) -> str:
    """Turn ``pdftotext`` output into the text layer the bundle carries."""
    return "\n\n".join(text for _, text in paged(extracted)) + "\n"


def paged(extracted: str) -> list[tuple[int, str]]:
    """The paragraphs of ``pdftotext`` output, each with its page. A form feed
    ends a page, and so ends a paragraph."""
    paragraphs = []
    for page, words in enumerate(extracted.replace("\r\n", "\n").split("\f"), 1):
        for block in re.split(r"\n[ \t]*\n", REFUSED.sub(" ", words)):
            text = " ".join(block.split())
            if text:
                # A line that starts with # would be read as a heading; a
                # space prevents it.
                paragraphs.append((page, f" {text}" if text[0] == "#" else text))
    return paragraphs


def with_pages(
    passages: tuple[Passage, ...], paragraphs: list[tuple[int, str]]
) -> tuple[Passage, ...]:
    """The passages with their pages. Where the kernel's paragraphs are not
    exactly the ones extracted, no page is given: none is better than a wrong one."""
    read = [passage.text.strip() for passage in passages]
    if read != [text.strip() for _, text in paragraphs]:
        return passages
    return tuple(
        replace(passage, page=page)
        for passage, (page, _) in zip(passages, paragraphs, strict=True)
    )


def _read_pdf(path: Path) -> Agreement:
    if shutil.which("pdftotext") is None:
        raise UnreadableError(
            f"{path.name}: reading a PDF needs pdftotext (install poppler)"
        )
    original = path.read_bytes()
    extracted = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        capture_output=True,
        check=False,
    )
    if extracted.returncode != 0:
        raise UnreadableError(f"{path.name}: pdftotext could not read this PDF")
    words = extracted.stdout.decode("utf-8", "replace")
    data = layer_text(words).encode()
    layer = Layer(
        of=canonical.content_address(original),
        engine="pdftotext",
        version=_pdftotext_version(),
        settings=LAYER_SETTINGS,
    )
    agreement = from_bytes(data, TEXT, path.name, layer)
    if not agreement.passages:
        raise UnreadableError(
            f"{path.name}: this PDF has no text, so it is probably a scan. "
            "The kit does not read scanned pages."
        )
    return replace(agreement, passages=with_pages(agreement.passages, paged(words)))


def _pdftotext_version() -> str:
    shown = subprocess.run(
        ["pdftotext", "-v"], capture_output=True, text=True, check=False
    )
    match = re.search(r"version (\S+)", shown.stderr + shown.stdout)
    return match.group(1) if match else "unknown"

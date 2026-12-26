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
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Layer:
    """How a PDF's text layer was made, as the bundle records it."""

    of: str
    engine: str
    version: str
    settings: str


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
    """Read bytes with the kernel's reader for their media type."""
    try:
        document = READERS[media_type](data)
    except model.ReaderError as error:
        raise UnreadableError(f"{name}: {error}") from error
    passages = tuple(
        Passage(tuple(path), paragraph.text)
        for path, paragraph in model.paragraphs(document)
    )
    return Agreement(data, media_type, passages, layer)


def layer_text(extracted: str) -> str:
    """Turn ``pdftotext`` output into the text layer the bundle carries."""
    cleaned = REFUSED.sub(" ", extracted.replace("\r\n", "\n").replace("\f", "\n\n"))
    paragraphs = (" ".join(block.split()) for block in re.split(r"\n[ \t]*\n", cleaned))
    # A line that starts with # would be read as a heading; a space prevents it.
    kept = (f" {p}" if p.startswith("#") else p for p in paragraphs if p)
    return "\n\n".join(kept) + "\n"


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
    data = layer_text(extracted.stdout.decode("utf-8", "replace")).encode()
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
    return agreement


def _pdftotext_version() -> str:
    shown = subprocess.run(
        ["pdftotext", "-v"], capture_output=True, text=True, check=False
    )
    match = re.search(r"version (\S+)", shown.stderr + shown.stdout)
    return match.group(1) if match else "unknown"

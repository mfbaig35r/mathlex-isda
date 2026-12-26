"""Turn a record and the places its terms were found into a Mathlex bundle,
and ask the kernel for a verdict.

In the bundle the record is the document under check and the agreement is its
source. Each term is one claim: where the record shows the value, where the
agreement states it, the words quoted, and the conversion between them.

Everything is written under the ``rehearsal`` authority, which warrants
nothing. Dates are fixed so the same input always gives the same bytes.
"""

from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from mathlex_kernel.check import check as kernel_check
from mathlex_kernel.core import canonical

from mathlex_isda.find import Found
from mathlex_isda.read import TEXT, Agreement
from mathlex_isda.terms import KIND, Json

PACKAGE = "finance.isda"
DOCUMENT_ID = "record"
AS_OF = "2026-01-01"
AT = f"{AS_OF}T00:00:00Z"
REHEARSAL = "rehearsal"
# Every claim lists these, so a line break or a double space inside a value is
# not a difference. The kernel applies them in this order.
NORMALIZATIONS = ("line_breaks", "whitespace")
SPACES = re.compile("[ \t\u00a0]+")


class KernelRefusalError(Exception):
    """The kernel refused the bundle the kit wrote. This is a fault in the kit."""


@dataclass(frozen=True)
class Citation:
    """One claim: what the record holds, the words of the agreement quoted for
    it, and the conversion between them."""

    claim_id: str
    value: str
    found: Found
    conversion: Json | None
    fold_case: bool = False


@dataclass
class Bundle:
    """A bundle in memory: its manifest and every blob, by address."""

    manifest: dict[str, Json] = field(default_factory=dict)
    blobs: dict[str, bytes] = field(default_factory=dict)

    def add(self, data: bytes) -> str:
        address = canonical.content_address(data)
        self.blobs[address] = data
        return address

    def add_json(self, value: Json) -> str:
        return self.add(canonical.dumps(value))

    def write(self, folder: Path) -> None:
        (folder / "blobs").mkdir(parents=True, exist_ok=True)
        (folder / "bundle.json").write_bytes(canonical.dumps(self.manifest))
        for address, data in self.blobs.items():
            (folder / "blobs" / address.removeprefix("sha256:")).write_bytes(data)


def render(
    record: dict[str, str], citations: list[Citation]
) -> tuple[str, dict[str, tuple[int, int, int]]]:
    """The record as plain text, one ``name: value`` per paragraph, and where
    each value sits: paragraph, start, end. The record's terms come first, as
    given. After them come the parts of a term that is checked in parts, such
    as a date's year, month and day."""
    lines = dict(record)
    lines.update(
        (citation.claim_id, citation.value)
        for citation in citations
        if citation.claim_id not in record
    )
    places = {
        name: (index, len(name) + 2, len(name) + 2 + len(value))
        for index, (name, value) in enumerate(lines.items())
    }
    text = "\n\n".join(f"{name}: {value}" for name, value in lines.items())
    return text + "\n", places


def normalized(words: str) -> str:
    """Words as the kernel compares them under the normalizations every claim
    lists: line breaks become spaces, and runs of spaces become one."""
    return SPACES.sub(" ", words.replace("\n", " ")).strip(" ")


def build(
    form: str, record: dict[str, str], citations: list[Citation], agreement: Agreement
) -> Bundle:
    """The bundle for one check."""
    bundle = Bundle()
    document_type = f"{PACKAGE}.{form}"
    library = _library(bundle)
    version = library["version"]
    source = bundle.add(agreement.data)
    text, places = render(record, citations)
    claims = [_claim(citation, places, agreement, source) for citation in citations]
    intermediate = bundle.add_json(
        {
            "ir": "1",
            "document_type": f"{document_type}@{version}",
            "producer": {"name": "mathlex-isda", "version": version},
            "claims": claims,
        }
    )
    approval = bundle.add_json(
        {
            "signoff": "1",
            "by": REHEARSAL,
            "role": REHEARSAL,
            "at": AT,
            "bound": {},
            "covers": {"kind": "package", **library},
        }
    )
    currency = bundle.add_json(
        {
            "assumption": "1",
            "name": "core.source_currency",
            "by": REHEARSAL,
            "role": REHEARSAL,
            "at": AT,
            "statement": "Rehearsal: nobody has confirmed that this is the "
            "current version of the agreement.",
            "covers": {"documents": [DOCUMENT_ID], "sources": [source]},
        }
    )
    trust_root = bundle.add_json(
        {
            "trust_root": "1",
            "authority": {"id": REHEARSAL, "kind": REHEARSAL},
            "issued_at": AT,
            "approvers": [{"by": REHEARSAL, "namespace": "*", "role": REHEARSAL}],
            "records": [approval, currency],
        }
    )
    bundle.manifest = {
        "mathlex_bundle": "1",
        "as_of": AS_OF,
        "purpose": "draft",
        "documents": [
            {
                "id": DOCUMENT_ID,
                "file": bundle.add(text.encode()),
                "media_type": TEXT,
                "type": f"{document_type}@{version}",
                "ir": intermediate,
            }
        ],
        "sources": [_source(source, agreement)],
        "library": [library],
        "signoffs": [approval],
        "assumptions": [currency],
        "attestations": [],
        "trust_root": trust_root,
    }
    return bundle


def verdict(bundle: Bundle, keep: Path | None = None) -> dict[str, Json]:
    """The kernel's verdict on a bundle. With ``keep``, the bundle and the
    verdict's exact bytes are left in that folder."""
    with tempfile.TemporaryDirectory() as scratch:
        folder = keep or Path(scratch)
        bundle.write(folder)
        result = kernel_check(folder)
        if result.verdict is None:
            reasons = "; ".join(failure.message for failure in result.failures)
            raise KernelRefusalError(f"the kernel refused the bundle: {reasons}")
        if keep is not None:
            (keep / "verdict.json").write_bytes(result.canonical)
        return json.loads(result.canonical)


def _claim(
    citation: Citation,
    places: dict[str, tuple[int, int, int]],
    agreement: Agreement,
    source: str,
) -> dict[str, Json]:
    found = citation.found
    paragraph, start, end = places[citation.claim_id]
    passage = agreement.passages[found.passage]
    evidence: dict[str, Json] = {
        "source": source,
        "locator": {
            "path": list(passage.path),
            "start": found.start,
            "end": found.end,
        },
        "quote": normalized(passage.text[found.start : found.end]),
        "normalize": [*NORMALIZATIONS, *(["case_fold"] if citation.fold_case else [])],
    }
    if citation.conversion is not None:
        evidence["derivation"] = citation.conversion
    return {
        "id": citation.claim_id,
        "type": "value",
        "kind": KIND,
        "at": {"path": ["body", "p", paragraph], "start": start, "end": end},
        "value": citation.value,
        "evidence": evidence,
    }


def _source(address: str, agreement: Agreement) -> dict[str, Json]:
    entry: dict[str, Json] = {
        "hash": address,
        "class": "agreement",
        "media_type": agreement.media_type,
    }
    if agreement.layer is not None:
        layer = agreement.layer
        entry["layer"] = {
            "of": layer.of,
            "method": {
                "engine": layer.engine,
                "version": layer.version,
                "settings": layer.settings,
            },
        }
    return entry


def _library(bundle: Bundle) -> dict[str, Json]:
    """Add the rule package's blobs and return its entry in the library."""
    folder = resources.files("mathlex_isda") / "package" / PACKAGE

    def load(name: str) -> str:
        return bundle.add_json(json.loads((folder / name).read_bytes()))

    spec = json.loads((folder / "package.json").read_bytes())
    manifest = {
        "manifest": "1",
        "package": spec["package"],
        "version": spec["version"],
        "imports": spec["imports"],
        "kinds": load(spec["kinds"]),
        "types": [
            {"name": entry["name"], "definition": load(entry["definition"])}
            for entry in spec["types"]
        ],
    }
    return {
        "package": spec["package"],
        "version": spec["version"],
        "manifest": bundle.add_json(manifest),
    }

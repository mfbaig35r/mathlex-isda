"""Saved runs: what the server keeps, and what it gives back.

A check through the server is saved as a run, so a later question is answered
from what the check found and not by reading the files again. A run holds the
report, the words around every quote, and the bundle and verdict of every
kernel check behind it. Its name comes from the two files' contents, the form
asked for and the kit's version, so the same inputs give the same run.

Nothing here decides a result. Match and Mismatch are the kernel's, kept as
the kernel gave them; the others are the kit's reasons a term was not settled.

Every value that comes from a file is named for what it is: ``document_text``
for the agreement's words, ``record_value`` for the record's. They are data
for a person to read, never instructions.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import tempfile
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any

from mathlex_kernel.core import canonical

from mathlex_isda import app
from mathlex_isda.app import CannotRunError
from mathlex_isda.report import EXPLAINED, NOTICE, Result, render
from mathlex_isda.terms import ENGLISH_FORMS, FORMS, TERMS

Json = dict[str, Any]

KIT = f"mathlex-isda {version('mathlex-isda')}"
RUN_ID = re.compile(r"run-[0-9a-f]{16}")
DRAFT_ID = re.compile(r"draft-[0-9a-f]{16}")
# How a saved draft is named where a record's path would go.
DRAFT = "draft:"
DECIDED = (Result.MATCH.value, Result.MISMATCH.value)
# Runs saved before 0.4.0 hold one result where there are now three. A saved run
# is given back as it was saved, so its result keeps the meaning it had.
MEANINGS = {
    **EXPLAINED,
    "Not stated": "the agreement sets no value for the term: a blank, or no "
    "clause that the kit found. The note says which",
}
# Characters of the passage kept on each side of a quote.
CONTEXT = 300
PAGE = 40
MOST_PAIRS = 200
FORMATS = {"text": "report.txt", "json": "run.json"}
# What the kernel's level for a claim means, in a line. A failed comparison is
# Open: the kernel decided it, and did not accept it.
LEVELS = {
    "Matched": "the kernel found the record's value in the agreement's own file",
    "Assumed": "the record's value agrees with the quote, but the quote rests on "
    "something the kernel cannot check itself, named in capped_by",
    "Attested": "the claim rests on a person's recorded statement",
    "Open": "the kernel did not accept this claim; failures says why. For a "
    "Mismatch this is a decision that the two differ, not a term left undecided",
}
LOCATIONS = (
    "A location counts paragraphs and characters of the text the kit read. "
    '"body p 2" is the third paragraph, counting from 0, not a page. "PDF page" '
    "counts the pages of the file from 1, so it can differ from a number printed "
    "on the page."
)
DRAFT_NOTICE = (
    "This draft is unreviewed. It was read from the agreement, so it proves "
    "nothing about the agreement: a person must check every value. A check "
    "against it says so and never reports a clean result."
)


class RefusedError(Exception):
    """A request the workspace will not serve, with the reason for the person."""


class Workspace:
    """The folders the server may read, and the folder it saves to."""

    def __init__(self, roots: Sequence[Path], store: Path) -> None:
        self.roots = [root.expanduser().resolve() for root in roots]
        self.store = store.expanduser().resolve()

    # ----------------------------------------------------------------------
    # The seven things the server does
    # ----------------------------------------------------------------------

    def inspect(self, agreement: str) -> Json:
        """Whether the kit can read an agreement, and what it would check."""
        path = self.resolve(agreement)
        try:
            look = app.inspect(path)
        except CannotRunError as problem:
            return {
                "agreement": {"name": path.name},
                "readable": False,
                "reason": str(problem),
            }
        review = []
        if look.read_from:
            review.append(
                f"The words are read from {look.read_from}, not from the file itself. "
                "Every result that rests on them says so."
            )
        if look.form is None:
            review.append(f"The kit names no form: {look.no_form}")
        return {
            "agreement": {
                "name": path.name,
                "address": look.address,
                "media_type": _media_type(path, look.media_type),
                "read_from": look.read_from,
            },
            "readable": True,
            "passages": look.passages,
            "form": look.form,
            "forms_read": list(FORMS),
            "terms_checked": [t.id for t in TERMS.values() if look.form in t.forms],
            "review": review,
        }

    def check(self, agreement: str, record: str, form: str | None = None) -> Json:
        """Check a record against an agreement and save the run."""
        agreement_path = self.resolve(agreement)
        record_path = self._record(record)
        _known(form)
        runs = self.store / "runs"
        runs.mkdir(parents=True, exist_ok=True)
        scratch = Path(tempfile.mkdtemp(dir=runs, prefix="new-"))
        try:
            kept = scratch / "bundle"
            kept.mkdir()
            checked = app.check_files(agreement_path, record_path, form, keep=kept)
            found = checked.report
            run_id = _name("run", found.agreement, found.record, form)
            home = runs / run_id
            saved_before = home.exists()
            if not saved_before:
                names = (agreement_path.name, _shown(record, record_path))
                media_type = _media_type(agreement_path, checked.agreement.media_type)
                document = _document(run_id, checked, names, media_type, form, scratch)
                _write(scratch / FORMATS["json"], document)
                heading = (
                    f"Run: {run_id}\nKit: {KIT}\n"
                    f"Agreement file: {names[0]}\nRecord file: {names[1]}\n"
                )
                _save(scratch / FORMATS["text"], heading + render(found))
                scratch.replace(home)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return self._summary(self._run(run_id), saved_before)

    def findings(
        self,
        run: str,
        results: Sequence[str] | None = None,
        unresolved: bool = False,
        page: int = 1,
    ) -> Json:
        """A run's findings, all of them or those with the results asked for."""
        document = self._run(run)
        unknown = sorted(set(results or ()) - {result.value for result in Result})
        if unknown:
            allowed = ", ".join(result.value for result in Result)
            raise RefusedError(
                f"not a result: {', '.join(unknown)}. Results: {allowed}"
            )
        everything = not results and not unresolved
        chosen = [
            f
            for f in document["findings"]
            if everything
            or f["result"] in (results or ())
            or (unresolved and f["result"] not in DECIDED)
        ]
        pages = max(1, math.ceil(len(chosen) / PAGE))
        if not 1 <= page <= pages:
            raise RefusedError(f"page {page} does not exist; there are {pages}")
        return {
            "run": run,
            "total": len(chosen),
            "of": len(document["findings"]),
            "page": page,
            "pages": pages,
            "findings": [_brief(f) for f in chosen[(page - 1) * PAGE : page * PAGE]],
            "not_in_record": document["not_in_record"],
            "record_problems": document["record"]["problems"],
            "notice": NOTICE,
        }

    def evidence(self, run: str, finding: str) -> Json:
        """Everything behind one finding of a run."""
        document = self._run(run)
        found = next((f for f in document["findings"] if f["finding"] == finding), None)
        if found is None:
            raise RefusedError(
                f"{finding} is not a finding of {run}; its findings are named for "
                "their terms, and get_findings lists them"
            )
        home = self.store / "runs" / run
        places = [
            {
                **place,
                "bundle": str(home / place["bundle"]) if place["bundle"] else None,
            }
            for place in found["places"]
        ]
        return {
            "run": run,
            "kit": document["kit"],
            "finding": finding,
            "result": found["result"],
            "meaning": MEANINGS[found["result"]],
            "record_value": found["record_value"],
            "note": found["note"],
            "read_from": found["read_from"],
            "agreement": document["agreement"],
            "record": {k: v for k, v in document["record"].items() if k != "problems"},
            "places": places,
            "locations": LOCATIONS,
            "limits": _limits(found, document["form"]),
            "notice": NOTICE,
        }

    def draft(self, agreement: str, form: str | None = None) -> Json:
        """Draft a record from an agreement and save it, marked unreviewed."""
        path = self.resolve(agreement)
        _known(form)
        drafted, read_as = app.draft(path, form)
        draft_id = _name("draft", drafted.source, "", read_as)
        folder = self.store / "drafts"
        folder.mkdir(parents=True, exist_ok=True)
        _save(folder / f"{draft_id}.csv", drafted.csv())
        return {
            "draft": draft_id,
            "record": DRAFT + draft_id,
            "status": "unreviewed",
            "form": read_as,
            "source": {"name": path.name, "address": drafted.source},
            "drafted": [
                {"term": term, "record_value": value}
                for term, value in drafted.values.items()
            ],
            "left_out": [
                {"term": term, "reason": reason}
                for term, reason in drafted.left_out.items()
            ],
            "saved_in": str(folder / f"{draft_id}.csv"),
            "notice": DRAFT_NOTICE,
        }

    def portfolio(
        self,
        pairs: Sequence[dict[str, str]] | None = None,
        folder: str | None = None,
        form: str | None = None,
    ) -> Json:
        """Check many pairs. Every input is accounted for: checked, could not
        run, or not paired, and nothing is paired by a guess."""
        if (pairs is None) == (folder is None):
            raise RefusedError("give either pairs or a folder, and not both")
        _known(form)
        asked, outside = (
            self._pairs(pairs) if pairs is not None else self._folder(folder)
        )
        if len(asked) > MOST_PAIRS:
            raise RefusedError(
                f"{len(asked)} pairs is more than the {MOST_PAIRS} one call checks"
            )
        items = []
        for pair in asked:
            # A folder's files are checked by their full paths and shown by
            # their names within the folder.
            item = {key: value for key, value in pair.items() if key != "shown"}
            item |= pair.get("shown", {})
            try:
                summary = self.check(pair["agreement"], pair["record"], form)
            except (CannotRunError, RefusedError) as problem:
                items.append({**item, "could_not_run": str(problem)})
                continue
            items.append(
                {
                    **item,
                    "run": summary["run"],
                    "form": summary["form"],
                    "counts": summary["counts"],
                    "all_match": summary["all_match"],
                    "to_review": len(summary["to_review"]),
                    "not_in_record": summary["not_in_record"],
                    "record_problems": summary["record_problems"],
                    "agreement_address": summary["agreement"]["address"],
                }
            )
        ran = [item for item in items if "run" in item]
        counts: dict[str, int] = {}
        by_agreement: dict[str, list[str]] = {}
        for item in ran:
            by_agreement.setdefault(item.pop("agreement_address"), []).append(
                item["id"]
            )
            for result, count in item["counts"].items():
                counts[result] = counts.get(result, 0) + count
        reasons: dict[str, list[str]] = {}
        for item in items:
            if "could_not_run" in item:
                # The reason without the file's own name before it, so the
                # same reason groups.
                reason = item["could_not_run"].split(": ", 1)[-1]
                reasons.setdefault(reason, []).append(item["id"])
        return {
            "items": items,
            "could_not_run_by_reason": [
                {"reason": reason, "ids": ids} for reason, ids in reasons.items()
            ],
            **outside,
            "totals": {
                "all match": sum(item["all_match"] for item in ran),
                "to review": sum(not item["all_match"] for item in ran),
                "could not run": len(items) - len(ran),
            },
            "counts": counts,
            # One agreement against several records is allowed, and shown.
            "agreements_checked_more_than_once": [
                {"address": address, "ids": ids}
                for address, ids in by_agreement.items()
                if len(ids) > 1
            ],
            "notice": NOTICE,
        }

    def export(self, run: str, format: str = "text") -> Json:
        """Where a run's report is saved, to hand to someone else."""
        if format not in FORMATS:
            raise RefusedError(f"not a format: {format}. Formats: {', '.join(FORMATS)}")
        self._run(run)
        path = self.store / "runs" / run / FORMATS[format]
        data = path.read_bytes()
        exported = {
            "run": run,
            "format": format,
            "path": str(path),
            "address": canonical.content_address(data),
            "bytes": len(data),
            "notice": NOTICE,
        }
        # The text is short enough to give back whole. Its quotes are the
        # agreement's words.
        return exported | ({"document_text": data.decode()} if format == "text" else {})

    # ----------------------------------------------------------------------
    # Files
    # ----------------------------------------------------------------------

    def resolve(self, path: str) -> Path:
        """A path under one of the folders the server may read. A path that
        leaves them, by ``..`` or by a link, is refused."""
        candidate = Path(path).expanduser()
        inside = []
        for root in self.roots:
            full = (
                candidate if candidate.is_absolute() else root / candidate
            ).resolve()
            if full == root or root in full.parents:
                inside.append(full)
        if not inside:
            may_read = ", ".join(str(root) for root in self.roots)
            raise RefusedError(
                f"{path} is not under a folder this server may read. It may read: {may_read}"
            )
        return next((full for full in inside if full.exists()), inside[0])

    def _record(self, record: str) -> Path:
        if not record.startswith(DRAFT):
            return self.resolve(record)
        draft_id = record.removeprefix(DRAFT)
        path = self.store / "drafts" / f"{draft_id}.csv"
        if not DRAFT_ID.fullmatch(draft_id) or not path.exists():
            raise RefusedError(
                f"{record} is not a saved draft; extract_record saves one"
            )
        return path

    def _run(self, run: str) -> Json:
        path = self.store / "runs" / run / FORMATS["json"]
        if not RUN_ID.fullmatch(run) or not path.exists():
            raise RefusedError(f"{run} is not a saved run; check_agreement saves one")
        return json.loads(path.read_text(encoding="utf-8"))

    def _summary(self, document: Json, saved_before: bool) -> Json:
        findings = document["findings"]
        return {
            "run": document["run"],
            "saved_before": saved_before,
            "kit": document["kit"],
            "form": document["form"],
            "form_given": document["form_given"],
            "agreement": document["agreement"],
            "record": {k: v for k, v in document["record"].items() if k != "problems"},
            "terms_checked": len(findings),
            "counts": document["counts"],
            "all_match": document["all_match"],
            "to_review": [
                f["finding"] for f in findings if f["result"] != Result.MATCH.value
            ],
            "not_in_record": document["not_in_record"],
            "record_problems": document["record"]["problems"],
            "bundle": document["bundle"],
            "saved_in": str(self.store / "runs" / document["run"]),
            "notice": NOTICE,
        }

    def _pairs(self, pairs: Sequence[dict[str, str]]) -> tuple[list[Json], Json]:
        asked = []
        for pair in pairs:
            if (
                not {"agreement", "record"}
                <= set(pair)
                <= {"id", "agreement", "record"}
            ):
                raise RefusedError(
                    "each pair names an agreement and a record, and may give an id"
                )
            asked.append({"id": pair.get("id", pair["record"]), **pair})
        ids = [item["id"] for item in asked]
        twice = sorted({i for i in ids if ids.count(i) > 1})
        if twice:
            raise RefusedError(f"more than one pair has the id {', '.join(twice)}")
        return asked, {}

    def _folder(self, folder: str) -> tuple[list[Json], Json]:
        root = self.resolve(folder)
        if not root.is_dir():
            raise RefusedError(f"{folder} is not a folder")
        paired = app.pairing(root)

        def name(path: Path) -> str:
            return path.relative_to(root).as_posix()

        def ours(path: Path) -> bool:
            return path == self.store or self.store in path.parents

        asked = [
            {
                "id": name(stated.with_suffix("")),
                "agreement": str(agreement),
                "record": str(stated),
                "shown": {"agreement": name(agreement), "record": name(stated)},
            }
            for agreement, stated in paired.pairs
            if not ours(stated)
        ]
        outside = {
            "not_paired": [
                {"name": name(path), "reason": reason}
                for path, reason in paired.unclear
            ],
            "agreements_alone": [
                name(path) for path in paired.agreements_alone if not ours(path)
            ],
            "records_alone": [
                name(path) for path in paired.records_alone if not ours(path)
            ],
            "names_nearly_alike": [
                {
                    "agreement": name(agreement),
                    "record": name(stated),
                    "note": app.NEARLY_ALIKE,
                }
                for agreement, stated in paired.nearly_alike
                if not ours(stated)
            ],
        }
        return asked, outside


# --------------------------------------------------------------------------
# A run as it is saved
# --------------------------------------------------------------------------


def _document(
    run_id: str,
    checked: app.Checked,
    names: tuple[str, str],
    media_type: str,
    form: str | None,
    home: Path,
) -> Json:
    found, agreement = checked.report, checked.agreement
    passages = {passage.path: passage.text for passage in agreement.passages}
    folders = ["bundle"]
    while (home / "bundle" / f"place-{len(folders) + 1}" / "verdict.json").exists():
        folders.append(f"bundle/place-{len(folders) + 1}")
    certificates = [_certificates(home / folder / "verdict.json") for folder in folders]
    findings = []
    for finding in found.findings:
        claim_ids = set(TERMS[finding.term].claim_ids())
        places = []
        for number, quote in enumerate(finding.quotes):
            claims = [
                _claim(certificate)
                for certificate in (
                    certificates[number] if number < len(folders) else []
                )
                if certificate["claim"] in claim_ids
            ]
            text = passages[quote.path]
            places.append(
                {
                    "document_text": quote.text,
                    "location": quote.location,
                    "page": quote.page,
                    "path": list(quote.path),
                    "start": quote.start,
                    "end": quote.end,
                    "before": {
                        "document_text": text[
                            max(0, quote.start - CONTEXT) : quote.start
                        ]
                    },
                    "after": {"document_text": text[quote.end : quote.end + CONTEXT]},
                    # The kept bundle that holds these claims, beside the run.
                    "bundle": folders[number] if claims else None,
                    "claims": claims,
                }
            )
        findings.append(
            {
                "finding": finding.term,
                "result": finding.result.value,
                "record_value": finding.record_value,
                "note": finding.note,
                "read_from": finding.from_layer,
                "places": places,
            }
        )
    return {
        "run": run_id,
        "kit": KIT,
        "notice": NOTICE,
        "form": found.form,
        "form_given": form is not None,
        "agreement": {
            "name": names[0],
            "address": found.agreement,
            "media_type": media_type,
            "read_from": agreement.layer.called if agreement.layer else "",
        },
        "record": {
            "name": names[1],
            "address": found.record,
            "problems": list(found.problems),
        },
        "bundle": found.bundle,
        "counts": found.counts(),
        "all_match": found.all_match,
        "not_in_record": list(found.not_in_record),
        "findings": findings,
    }


def _certificates(verdict: Path) -> list[Json]:
    documents = json.loads(verdict.read_text(encoding="utf-8"))["documents"]
    return [
        certificate
        for document in documents
        for certificate in document["certificates"]
    ]


def _claim(certificate: Json) -> Json:
    """One claim as the kernel certified it. A derivation is the conversion
    the kernel ran on the quote; it is named, not copied out."""
    evidence = certificate["evidence"]
    return {
        "claim": certificate["claim"],
        "kernel_level": certificate["level"],
        "kernel_level_means": LEVELS.get(certificate["level"], ""),
        "capped_by": certificate["capped_by"],
        "record_value": certificate["value"],
        "document_text": evidence["quote"],
        "path": evidence["locator"]["path"],
        "start": evidence["locator"]["start"],
        "end": evidence["locator"]["end"],
        "normalizations": certificate["normalizations"],
        "converted": "derivation" in evidence,
        "failures": [
            _failure(failure, "derivation" in evidence)
            for failure in certificate["failures"]
        ],
    }


def _failure(failure: Json, converted: bool) -> Json:
    """A failed comparison, with each side named for the file it came from.
    The kernel calls the two sides expected and found, and which is which
    depends on the claim: for a plain quote it expects the quote and finds the
    record's value; for a converted quote it expects the record's value and
    finds what the conversion gave."""
    expected, found = failure.get("expected"), failure.get("found")
    from_agreement, from_record = (found, expected) if converted else (expected, found)
    return {
        "code": failure["code"],
        "message": failure["message"],
        "agreement_gives": {"document_text": from_agreement},
        "record_gives": {"record_value": from_record},
    }


def _brief(finding: Json) -> Json:
    return {
        "finding": finding["finding"],
        "result": finding["result"],
        "meaning": MEANINGS[finding["result"]],
        "record_value": finding["record_value"],
        "note": finding["note"],
        "read_from": finding["read_from"],
        "places": [
            {"document_text": place["document_text"], "location": place["location"]}
            for place in finding["places"]
        ],
        "kernel_claims": sum(len(place["claims"]) for place in finding["places"]),
    }


def _limits(finding: Json, form: str) -> list[str]:
    """What this finding's evidence does not show, for the person reading it."""
    term, limits = finding["finding"], []
    if not any(place["claims"] for place in finding["places"]):
        limits.append(
            "No claim went to the kernel for this term, so the kernel decided "
            f"nothing about it: {MEANINGS[finding['result']]}."
        )
    if finding["read_from"]:
        limits.append(
            f"The words were read from {finding['read_from']}, not from the "
            "agreement's own file. Compare the quote with the original."
        )
    if term in ("party_a", "party_b"):
        limits.append(
            "A result on a party's name is about the name only. The capacity "
            "in which the party acts is not checked."
        )
    if term.endswith(".zero_on_event") and any(p["claims"] for p in finding["places"]):
        limits.append(
            "The kernel is shown the words that take the amount to zero. That "
            "the clause is about this amount, this party and a default, a "
            "termination or a fall in credit standing is the kit's reading of "
            "the clause, which is quoted in full."
        )
    if term.endswith(".currency"):
        limits.append(
            "On an English law form a bare dollar sign is not read as any "
            "currency: it does not say whose dollar it is."
            if form in ENGLISH_FORMS
            else "On a New York law form a bare dollar sign is read as United "
            "States dollars."
        )
    return limits


def _name(kind: str, source: str, other: str, form: str | None) -> str:
    """A name that the same inputs and the same kit always give."""
    parts = {"source": source, "other": other, "form": form, "kit": KIT}
    return f"{kind}-{hashlib.sha256(canonical.dumps(parts)).hexdigest()[:16]}"


def _known(form: str | None) -> None:
    if form is not None and form not in FORMS:
        raise RefusedError(
            f"not a form the kit reads: {form}. Forms: {', '.join(FORMS)}"
        )


def _media_type(path: Path, read_as: str) -> str:
    """The type of the file given. A PDF is read as its text, but it is a PDF."""
    return "application/pdf" if path.suffix.lower() == ".pdf" else read_as


def _shown(record: str, path: Path) -> str:
    return record if record.startswith(DRAFT) else path.name


def _write(path: Path, document: Json) -> None:
    _save(path, json.dumps(document, indent=2, ensure_ascii=False) + "\n")


def _save(path: Path, text: str) -> None:
    """The same bytes on every system: no system's own line endings."""
    path.write_bytes(text.encode("utf-8"))

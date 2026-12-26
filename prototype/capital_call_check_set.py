"""Checks a folder of capital call files with the Mathlex kernel and prints the problems found.

    python tools/check_set.py clean                     one folder
    python tools/check_set.py --all                     the clean call and every case, scored against answer-key.json
    python tools/check_set.py clean --bundle out/       also keep the bundle and the verdict

It reads only the Word and Excel files. It never sees which errors were planted.
Needs Python 3.13 and the kernel:
    pip install "git+https://github.com/mfbaig35r/mathlex#subdirectory=kernel"
"""
from __future__ import annotations

import argparse, json, re, shutil, sys, tempfile
from collections import defaultdict
from pathlib import Path

from mathlex_kernel.check import check
from mathlex_kernel.core import canonical, derive, model
from mathlex_kernel.readers import docx, xlsx

ROOT = Path(__file__).resolve().parents[1]
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
V, AT, AS_OF = "0.1.0", "2027-05-20T15:00:00Z", "2027-05-20"
Q = {"quote": True}
op = lambda o, *a, **k: {"op": "core." + o, "args": list(a), **({"opts": k} if k else {})}
# How a raw Excel value becomes the claim's value, by kind.
FROM_CELL = {
    "core.money.usd": op("number", op("money", Q)), "core.integer": op("integer", Q), "core.percent": op("number", op("percent", Q), percent=True),
    "core.date": op("add_days", {"date": "1899-12-30"}, op("integer", Q)), "core.text": None, "core.party.name": None, "core.option": None,
}
# How the text a document shows is read into a claim value.
FROM_TEXT = {"core.money.usd": op("number", Q), "core.integer": op("integer", Q), "core.percent": op("number", Q, percent=True), "core.date": op("parse_date", Q, pattern="long")}
REG, ALC, PAY, INP = "Investor Register", "Approved Allocation", "Payment Instructions", "Call Inputs"
M, I, T, D8 = "core.money.usd", "core.integer", "core.text", "core.date"
# label in the document -> claim, kind, sheet, column (row comes from the investor number) or fixed cell
NOTICE = {
    "Investor": ("investor", "core.party.name", REG, "B"), "Investor number": ("investor_number", I, REG, "A"),
    "Notice date": ("notice_date", D8, INP, "B2"), "Due date": ("due_date", D8, INP, "B3"),
    "Investments": ("investments", M, ALC, "B"), "Management fees": ("management_fees", M, ALC, "C"), "Partnership expenses": ("expenses", M, ALC, "D"), "Total due": ("total_due", M, ALC, "E"),
    "Commitment": ("commitment", M, REG, "C"), "Annual management fee rate": ("fee_rate", "core.percent", REG, "D"), "Investment participation": ("participation", "core.option", REG, "E"),
    "Contributed before this call": ("contributed_before", M, REG, "F"), "Unfunded after this call": ("unfunded_after", M, None, None),
    "Bank": ("bank", T, PAY, "B2"), "Account name": ("bank_account_name", T, PAY, "B3"), "Account number": ("bank_account_number", T, PAY, "B4"), "Reference": ("bank_reference", T, PAY, "B5"),
}
APPROVAL = {
    "Notice date": ("notice_date", D8, INP, "B2"), "Due date": ("due_date", D8, INP, "B3"), "Number of notices": ("approved_count", I, INP, "B4"), "Sum of investor numbers": ("approved_number_sum", I, INP, "B5"),
    "Total commitments": ("approved_commitments", M, INP, "B6"), "Commitments participating in the investment": ("approved_participating", M, INP, "B7"),
    "Investments": ("approved_investments", M, INP, "B8"), "Management fees": ("approved_fees", M, INP, "B9"), "Partnership expenses": ("approved_expenses", M, INP, "B10"), "Total call": ("approved_total", M, INP, "B11"),
}
UNFUNDED = op("sub", op("sub", {"claim": "commitment"}, {"claim": "contributed_before"}), {"claim": "total_due"})


RULES = {r["id"].removeprefix("funds.capital-call.") for f in ("notice", "approval", "call-set") for r in json.loads((ROOT / "rules" / "funds.capital-call" / f"{f}.json").read_text())["rules"]}


class Problem(Exception):
    """The files cannot be read as a capital call."""


def table_cells(doc: model.Document) -> dict[str, tuple[list, str]]:
    """Label -> (path of the value cell, the text it shows), over every two-column table."""
    out: dict[str, tuple[list, str]] = {}
    t = 0
    for block in doc.part("body").blocks:
        if isinstance(block, model.Table):
            for r, row in enumerate(block.rows):
                if len(row.cells) == 2:
                    label, value = ("\n".join(p.text for p in c.blocks if isinstance(p, model.Paragraph)) for c in row.cells)
                    if label in out: raise Problem(f"the label {label!r} appears twice")
                    out[label] = (["body", "table", t, "row", r, "cell", 1], value)
            t += 1
    return out


def ir(name: str, data: bytes, fields: dict, kind: str, book: model.Document, rows: dict[str, dict[str, int]], source: str) -> dict:
    cells = table_cells(docx.read(data))
    missing = [x for x in fields if x not in cells]
    if missing: raise Problem(f"{name}: no value for {', '.join(missing)}")
    number = re.sub(r"\D", "", cells["Investor number"][1]) if kind == "notice" else ""
    claims = []
    for label, (claim, k, sheet, where) in fields.items():
        path, shown = cells[label]
        try:
            value = derive.run(FROM_TEXT[k], derive.Scope(shown)) if k in FROM_TEXT else shown
        except derive.DeriveError as error:
            raise Problem(f"{name}: cannot read {label} ({shown!r}): {error}") from error
        text = value if isinstance(value, str) else str(derive.value_to_json(value)["date" if k == D8 else "number"])
        entry = {"id": claim, "kind": k, "at": {"path": path}, "value": int(text) if k == I else text}
        if sheet is None:
            entry |= {"type": "derived", "evidence": {"derivation": UNFUNDED}}
        else:
            if len(where) == 1:
                if number not in rows[sheet]: raise Problem(f"{name}: investor {number} is not in {sheet}")
                where = f"{where}{rows[sheet][number]}"
            cell = book.sheet(sheet).cells[where]
            evidence = {"source": source, "locator": {"path": ["sheet", sheet, where]}, "quote": "" if cell.value is None else canonical_text(cell)}
            if FROM_CELL[k]: evidence["derivation"] = FROM_CELL[k]
            entry |= {"type": "value", "evidence": evidence}
        claims.append(entry)
    return {"ir": "1", "document_type": f"funds.capital-call.{kind}@{V}", "producer": {"name": "capital-call-sample", "version": V}, "claims": claims}


def canonical_text(cell: model.CellValue) -> str:
    from mathlex_kernel.core.claims import shown_text
    return shown_text(cell)


def bundle(files: dict[str, Path], workbook: Path, out: Path) -> dict[str, str]:
    """Write a bundle under the ``rehearsal`` authority. Returns document id -> file name."""
    blobs: dict[str, bytes] = {}

    def add(data: bytes) -> str:
        a = canonical.content_address(data)
        blobs[a] = data
        return a
    js = lambda v: add(canonical.dumps(v))
    raw = workbook.read_bytes()
    source, book = add(raw), xlsx.read(raw)
    rows = {s: {str(c.value): int(a[1:]) for a, c in book.sheet(s).cells.items() if re.fullmatch(r"A\d+", a) and a != "A1"} for s in (REG, ALC)}
    documents = []
    for name, path in files.items():
        data = path.read_bytes()
        kind, fields = ("approval", APPROVAL) if name == "approval-memo" else ("notice", NOTICE)
        documents.append({"id": name, "file": add(data), "media_type": DOCX, "type": f"funds.capital-call.{kind}@{V}", "ir": js(ir(name, data, fields, kind, book, rows, source))})
    library, signoffs = [], []
    for folder in ("core", "funds.capital-call"):
        spec = json.loads((ROOT / "rules" / folder / "package.json").read_text())
        load = lambda f: js(json.loads((ROOT / "rules" / folder / f).read_text()))
        man = {"manifest": "1", **{k: spec[k] for k in ("package", "version", "jurisdiction") if k in spec}}
        man["imports"] = [{**i, "manifest": next(l["manifest"] for l in library if l["package"] == i["package"])} for i in spec["imports"]]
        man |= {k: load(spec[k]) for k in ("derivations", "data", "kinds") if k in spec}
        man |= {k: [{**e, "definition": load(e["definition"])} for e in spec[k]] for k in ("types", "sets") if k in spec}
        library.append({"package": spec["package"], "version": spec["version"], "manifest": js(man)})
        signoffs.append(js({"signoff": "1", "by": "rehearsal", "role": "rehearsal", "at": AT, "bound": {}, "covers": {"kind": "package", **library[-1]}}))
    assumption = js({"assumption": "1", "name": "core.source_currency", "by": "sample@example.com", "role": "associate", "at": AT, "statement": "The workbook is the current version.",
                     "covers": {"documents": list(files), "sources": [source]}})
    root = js({"trust_root": "1", "authority": {"id": "rehearsal", "kind": "rehearsal"}, "issued_at": AT, "approvers": [{"by": "rehearsal", "namespace": "*", "role": "rehearsal"}], "records": [*signoffs, assumption]})
    manifest = {"mathlex_bundle": "1", "as_of": AS_OF, "purpose": "draft", "set_type": f"funds.capital-call.call-set@{V}", "documents": documents, "sources": [{"hash": source, "class": "capital_call_workbook", "media_type": XLSX}],
                "library": library, "signoffs": signoffs, "assumptions": [assumption], "attestations": [], "trust_root": root}
    (out / "blobs").mkdir(parents=True, exist_ok=True)
    (out / "bundle.json").write_bytes(canonical.dumps(manifest))
    for a, b in blobs.items(): (out / "blobs" / a[7:]).write_bytes(b)


def collect(folder: Path) -> tuple[dict[str, Path], Path]:
    """The files to check. A case folder holds only what differs from ``clean``."""
    layers = [ROOT / "clean", folder] if folder.resolve().parent == ROOT / "cases" else [folder]
    files: dict[str, Path] = {}
    book = None
    for layer in layers:
        files |= {p.stem: p for p in [*layer.glob("approval-memo.docx"), *sorted(layer.glob("notices/*.docx"))]}
        book = next(iter(layer.glob("*.xlsx")), book)
        for name in (layer / "removed.txt").read_text().split() if (layer / "removed.txt").exists() else []: files.pop(name)
    if book is None or "approval-memo" not in files: raise Problem(f"{folder} needs approval-memo.docx, one .xlsx workbook and a notices folder")
    return files, book


def run(folder: Path, keep: Path | None = None) -> dict:
    files, book = collect(folder)
    work = keep or Path(tempfile.mkdtemp())
    try:
        bundle(files, book, work)
        result = check(work)
        v = json.loads(canonical.dumps(result.verdict))
        if keep: (work / "verdict.json").write_bytes(canonical.dumps(v))
        return v
    finally:
        if keep is None: shutil.rmtree(work)


def findings(v: dict) -> list[dict]:
    """Every failure in a verdict: where, which claim or rule, and what was expected and found."""
    out = []
    short = lambda s: (s or "").removeprefix("funds.capital-call.")

    def add(where, f): out.append({"where": where, "what": short(f.get("rule")) or f.get("claim") or f["code"], "message": f["message"], "expected": f.get("expected"), "found": f.get("found")})
    for f in v.get("failures", []): add("set", f)
    s = v.get("set") or {}
    for f in s.get("failures", []) if isinstance(s, dict) else []: add("set", f)
    for d in v["documents"]:
        for c in d["certificates"]:
            for f in c["failures"]: add(d["id"], {**f, "claim": c["claim"]})
        for f in d["failures"]: add(d["id"], f)
    return out


def report(v: dict, found: list[dict]) -> None:
    levels = defaultdict(int)
    for d in v["documents"]:
        for c in d["certificates"]: levels[c["level"]] += 1
    print(f"{len(v['documents'])} documents, {sum(levels.values())} values checked: " + ", ".join(f"{n} {k}" for k, n in sorted(levels.items())))
    if not found: print("No problems found."); return
    groups = defaultdict(list)
    for f in found: groups[(f["what"], f["message"])].append(f)
    for (what, message), fs in groups.items():
        where = ", ".join(f["where"] for f in fs[:3]) + (f" and {len(fs) - 3} more" if len(fs) > 3 else "")
        detail = ""
        if len(fs) == 1 and what not in RULES:
            a, b = fs[0]["expected"], fs[0]["found"]
            # The kernel reports a recomputed value as "found" and a quoted one as "expected".
            if message.startswith("the derivation"): a, b = b, a
            detail = f" (should be {a}, document says {b})"
            message = "does not match its source"
        elif what in RULES: message = "broken rule: " + message
        print(f"  - {where}: {what}: {message}{detail}")


def score(entry: dict, found: list[dict]) -> tuple[bool, str]:
    seen = {(f["where"], f["what"]) for f in found}
    docs = {f["where"] for f in found} - {"set"}
    missed = []
    for where, what in entry["must_find"]:
        need = entry["may_touch"] if where == "every notice" else [where]
        missed += [f"{w}:{what}" for w in need if (w, what) not in seen]
    stray = sorted(docs - set(entry["may_touch"]))
    if not entry["must_find"] and found: stray = stray or ["set"]
    return not missed and not stray, "; ".join(filter(None, [missed and "missed " + ", ".join(missed[:4]), stray and "false alarm on " + ", ".join(stray[:4])]))


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("folder", nargs="?", type=Path); a.add_argument("--all", action="store_true"); a.add_argument("--bundle", type=Path)
    o = a.parse_args()
    if not o.all and not o.folder: a.error("name a folder, or use --all")
    try:
        if not o.all:
            v = run(o.folder, o.bundle); found = findings(v); report(v, found)
            return 1 if found else 0
        good = 0
        key = json.loads((ROOT / "answer-key.json").read_text())
        for e in key:
            found = findings(run(ROOT / "clean" if e["case"] == "clean" else ROOT / "cases" / e["case"]))
            ok, why = score(e, found); good += ok
            print(f"{'PASS' if ok else 'FAIL'}  {e['case']:<40} {len(found):>4} findings  {why}")
        print(f"{good} of {len(key)} as expected")
        return 0 if good == len(key) else 1
    except Problem as p:
        print(f"Cannot check this folder: {p}", file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())

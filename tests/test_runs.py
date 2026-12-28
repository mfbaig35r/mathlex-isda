"""Saved runs: what the server for assistants keeps and gives back.

These call the workspace directly, with no assistant and no protocol. The
server's tools are these functions and nothing more (tests/test_mcp.py).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from conftest import RECORD, WORDING, annex_text

from mathlex_isda import app
from mathlex_isda.cli import main
from mathlex_isda.report import NOTICE
from mathlex_isda.runs import DRAFT_NOTICE, KIT, RefusedError, Workspace

ANNIVERSARY = WORDING["mta_b"].replace(
    "if an Event of Default has occurred with respect to Party B",
    "on the first anniversary of this Annex",
)
ZERO_B = "mta.party_b.zero_on_event"


def rows(**changed: str) -> str:
    values = RECORD | {
        term.replace("__", "."): value for term, value in changed.items()
    }
    lines = [f'{term},"{value}"' for term, value in values.items()]
    return "\n".join(["term,value", *lines]) + "\n"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def files(tmp_path: Path) -> Path:
    """A folder the server may read: an invented annex and its record."""
    root = tmp_path / "files"
    write(root / "annex.txt", annex_text())
    write(root / "record.csv", rows())
    return root


@pytest.fixture
def workspace(files: Path, tmp_path: Path) -> Workspace:
    return Workspace([files], tmp_path / "store")


# --------------------------------------------------------------------------
# A check is saved, and later questions read what was saved
# --------------------------------------------------------------------------


def test_a_check_is_saved_and_the_same_files_give_the_same_run(workspace, files):
    first = workspace.check("annex.txt", "record.csv")
    assert first["run"].startswith("run-")
    assert first["saved_before"] is False
    assert first["all_match"] is True
    assert first["terms_checked"] == len(RECORD)
    assert first["counts"] == {"Match": len(RECORD)}
    assert first["to_review"] == []
    assert sorted(first["not_in_record"]) == [
        "mta.party_a.zero_on_event",
        "threshold.party_a.zero_on_event",
        "threshold.party_b.currency",
        "threshold.party_b.zero_on_event",
    ]
    assert first["kit"] == KIT
    assert first["notice"] == NOTICE
    assert first["agreement"]["address"].startswith("sha256:")
    assert first["record"]["address"].startswith("sha256:")
    again = workspace.check(str(files / "annex.txt"), "record.csv")
    assert (again["run"], again["saved_before"]) == (first["run"], True)
    # Another name for the same contents is the same run.
    shutil.copy(files / "record.csv", files / "copy.csv")
    assert workspace.check("annex.txt", "copy.csv")["run"] == first["run"]
    # Naming the form is a different question, so a different run.
    assert (
        workspace.check("annex.txt", "record.csv", "csa-1994-ny")["run"] != first["run"]
    )


def test_a_summary_holds_none_of_the_agreements_words(workspace):
    summary = json.dumps(workspace.check("annex.txt", "record.csv"))
    assert "Harbor Bank" not in summary
    assert "document_text" not in summary


def test_answers_come_from_the_saved_run_not_from_the_files(workspace, files):
    run = workspace.check("annex.txt", "record.csv")["run"]
    before = workspace.evidence(run, "party_a")
    (files / "annex.txt").unlink()
    (files / "record.csv").unlink()
    assert workspace.evidence(run, "party_a") == before
    assert workspace.findings(run)["total"] == len(RECORD)


def test_a_changed_record_is_a_new_run_and_the_first_is_still_there(workspace, files):
    first = workspace.check("annex.txt", "record.csv")
    write(files / "record.csv", rows(mta__party_a="250001"))
    second = workspace.check("annex.txt", "record.csv")
    assert second["run"] != first["run"]
    assert second["counts"] == {"Match": len(RECORD) - 1, "Mismatch": 1}
    assert second["to_review"] == ["mta.party_a"]
    assert second["bundle"] != first["bundle"]
    assert workspace.evidence(first["run"], "mta.party_a")["result"] == "Match"
    assert workspace.evidence(second["run"], "mta.party_a")["result"] == "Mismatch"


# --------------------------------------------------------------------------
# Findings
# --------------------------------------------------------------------------


def test_findings_can_be_asked_for_by_result(workspace, files):
    """A mismatch and a term the kit could not read sit in one run, and both
    can be found."""
    write(files / "annex.txt", annex_text(mta_b=ANNIVERSARY))
    write(files / "record.csv", rows(mta__party_a="250001"))
    run = workspace.check("annex.txt", "record.csv")["run"]
    everything = workspace.findings(run)
    assert (everything["total"], everything["of"]) == (len(RECORD), len(RECORD))
    assert [f["finding"] for f in everything["findings"]] == list(RECORD)
    unresolved = workspace.findings(run, unresolved=True)
    assert [(f["finding"], f["result"]) for f in unresolved["findings"]] == [
        (ZERO_B, "Not read")
    ]
    assert unresolved["findings"][0]["kernel_claims"] == 0
    assert "does not read its wording" in unresolved["findings"][0]["meaning"]
    wrong = workspace.findings(run, results=["Mismatch"])
    assert [f["finding"] for f in wrong["findings"]] == ["mta.party_a"]
    assert wrong["findings"][0]["kernel_claims"] == 1
    both = workspace.findings(run, results=["Mismatch"], unresolved=True)
    assert both["total"] == 2
    with pytest.raises(RefusedError, match="not a result: Wrong"):
        workspace.findings(run, results=["Wrong"])
    with pytest.raises(RefusedError, match="page 2 does not exist"):
        workspace.findings(run, page=2)


# --------------------------------------------------------------------------
# Evidence
# --------------------------------------------------------------------------


def test_evidence_shows_the_quote_in_its_passage(workspace):
    run = workspace.check("annex.txt", "record.csv")["run"]
    evidence = workspace.evidence(run, "mta.party_a")
    (place,) = evidence["places"]
    around = (
        place["before"]["document_text"]
        + place["document_text"]
        + place["after"]["document_text"]
    )
    assert place["document_text"] == "$250,000"
    assert around in annex_text()
    assert "Minimum Transfer Amount" in place["before"]["document_text"]
    (claim,) = place["claims"]
    assert claim["claim"] == "mta.party_a"
    assert claim["kernel_level"] == "Matched"
    assert claim["converted"] is True
    assert claim["failures"] == []
    # The kept bundle is where the evidence says it is.
    assert (Path(place["bundle"]) / "bundle.json").is_file()
    assert (Path(place["bundle"]) / "verdict.json").is_file()


def test_a_failed_comparison_names_each_side_for_its_file(workspace, files):
    """The kernel's "expected" and "found" swap between a plain quote and a
    converted one. The year is a plain quote; the month is converted."""
    assert RECORD["annex_date"] == "2024-06-12"
    write(files / "record.csv", rows(annex_date="2025-07-12"))
    run = workspace.check("annex.txt", "record.csv")["run"]
    evidence = workspace.evidence(run, "annex_date")
    assert evidence["result"] == "Mismatch"
    claims = {claim["claim"]: claim for claim in evidence["places"][0]["claims"]}
    year, month, day = (
        claims[f"annex_date.{part}"] for part in ("year", "month", "day")
    )
    assert (year["converted"], month["converted"]) == (False, True)
    assert year["failures"][0]["agreement_gives"] == {"document_text": "2024"}
    assert year["failures"][0]["record_gives"] == {"record_value": "2025"}
    assert month["failures"][0]["agreement_gives"] == {"document_text": "6"}
    assert month["failures"][0]["record_gives"] == {"record_value": "7"}
    assert day["failures"] == []
    assert year["kernel_level"] == "Open"
    assert "not a term left undecided" in year["kernel_level_means"]
    assert "agrees with the quote" not in day["kernel_level_means"]
    assert day["kernel_level_means"].startswith("the kernel found the record's value")
    assert evidence["note"] == "differs in: year, month"


def test_a_term_the_kernel_never_decided_has_no_claims_and_says_so(workspace, files):
    write(files / "annex.txt", annex_text(mta_b=ANNIVERSARY))
    run = workspace.check("annex.txt", "record.csv")["run"]
    evidence = workspace.evidence(run, ZERO_B)
    assert evidence["result"] == "Not read"
    (place,) = evidence["places"]
    assert "on the first anniversary" in place["document_text"]
    assert place["claims"] == []
    assert place["bundle"] is None
    # One limit, and it does not also speak of what the kernel was shown.
    (limit,) = evidence["limits"]
    assert limit.startswith("No claim went to the kernel for this term")


def test_limits_say_what_the_evidence_does_not_show(workspace):
    run = workspace.check("annex.txt", "record.csv")["run"]
    (name,) = workspace.evidence(run, "party_a")["limits"]
    assert "about the name only" in name
    (zero,) = workspace.evidence(run, ZERO_B)["limits"]
    assert "is the kit's reading of the clause" in zero
    (currency,) = workspace.evidence(run, "mta.party_a.currency")["limits"]
    assert "bare dollar sign" in currency
    assert workspace.evidence(run, "mta.party_a")["limits"] == []


# --------------------------------------------------------------------------
# What is refused
# --------------------------------------------------------------------------


def test_only_files_under_the_named_folders_are_read(workspace, files, tmp_path):
    secret = write(tmp_path / "elsewhere" / "record.csv", rows())
    for path in (str(secret), "../elsewhere/record.csv", "/etc/hosts", "~/record.csv"):
        with pytest.raises(
            RefusedError, match="not under a folder this server may read"
        ):
            workspace.check("annex.txt", path)
        with pytest.raises(RefusedError, match="not under a folder"):
            workspace.inspect(path)
    link = files / "link.csv"
    try:
        link.symlink_to(secret)
    except OSError:
        return  # this system does not allow links
    with pytest.raises(RefusedError, match="not under a folder"):
        workspace.check("annex.txt", "link.csv")


@pytest.mark.parametrize(
    "name", ["run-0000000000000000", "run-../../../etc", "../runs", "", "sha256:abc"]
)
def test_a_run_that_was_not_saved_is_refused(workspace, name):
    for ask in (
        lambda: workspace.findings(name),
        lambda: workspace.evidence(name, "party_a"),
        lambda: workspace.export(name),
    ):
        with pytest.raises(RefusedError, match="is not a saved run"):
            ask()


def test_a_finding_or_form_that_does_not_exist_is_refused(workspace):
    run = workspace.check("annex.txt", "record.csv")["run"]
    with pytest.raises(RefusedError, match="is not a finding of"):
        workspace.evidence(run, "eligible_collateral")
    with pytest.raises(RefusedError, match="not a form the kit reads"):
        workspace.check("annex.txt", "record.csv", "csa-1995-english")
    with pytest.raises(RefusedError, match="is not a saved draft"):
        workspace.check("annex.txt", "draft:draft-../../x")


def test_a_check_that_cannot_run_saves_nothing(workspace, files, tmp_path):
    write(files / "empty.csv", "term,value\n")
    with pytest.raises(app.CannotRunError, match="states no term the kit checks"):
        workspace.check("annex.txt", "empty.csv")
    with pytest.raises(app.CannotRunError):
        workspace.check("missing.txt", "record.csv")
    assert list((tmp_path / "store" / "runs").iterdir()) == []


# --------------------------------------------------------------------------
# Looking at an agreement, and drafting
# --------------------------------------------------------------------------


def test_inspect_says_what_would_be_checked(workspace, files):
    look = workspace.inspect("annex.txt")
    assert look["readable"] is True
    assert look["form"] == "csa-1994-ny"
    assert look["review"] == []
    assert set(RECORD) <= set(look["terms_checked"])
    assert look["agreement"]["address"].startswith("sha256:")
    write(files / "letter.txt", "Dear Sir,\n\nPlease find the invoice enclosed.\n")
    letter = workspace.inspect("letter.txt")
    assert (letter["readable"], letter["form"], letter["terms_checked"]) == (
        True,
        None,
        [],
    )
    assert letter["review"][0].startswith("The kit names no form:")
    write(files / "scan.tiff", "not an agreement")
    scan = workspace.inspect("scan.tiff")
    assert scan["readable"] is False
    assert scan["reason"]


def test_a_draft_stays_unreviewed_through_a_check(workspace):
    draft = workspace.draft("annex.txt")
    assert draft["status"] == "unreviewed"
    assert draft["notice"] == DRAFT_NOTICE
    assert draft["form"] == "csa-1994-ny"
    drafted = {row["term"]: row["record_value"] for row in draft["drafted"]}
    assert drafted == RECORD
    assert {row["term"] for row in draft["left_out"]} >= {"mta.party_a.zero_on_event"}
    assert workspace.draft("annex.txt")["draft"] == draft["draft"]
    checked = workspace.check("annex.txt", draft["record"])
    assert checked["counts"] == {"Match": len(RECORD)}
    assert checked["all_match"] is False
    assert any("unreviewed draft" in problem for problem in checked["record_problems"])
    assert checked["record"]["name"] == draft["record"]
    assert (
        workspace.findings(checked["run"])["record_problems"]
        == checked["record_problems"]
    )


# --------------------------------------------------------------------------
# Many pairs
# --------------------------------------------------------------------------


@pytest.fixture
def folder(files: Path) -> Path:
    """A name of each kind: one that matches, one with a wrong value, one that cannot
    run, one that could pair two ways, and one of each file with no partner, and
    two whose names differ by a typing slip."""
    book = files / "book"
    for name, record in (
        ("good", rows()),
        ("wrong", rows(mta__party_a="1")),
        ("empty", "term,value\n"),
    ):
        write(book / name / "annex.txt", annex_text())
        write(book / name / "annex.csv", record)
    write(book / "two.txt", annex_text())
    write(book / "two.htm", "<html><body><p>Another</p></body></html>")
    write(book / "two.csv", rows())
    write(book / "agreement-only.txt", annex_text())
    write(book / "record-only.csv", rows())
    write(book / "slip" / "desk=1 annex.txt", annex_text())
    write(book / "slip" / "Desk-1-annex.csv", rows())
    # The same name in another folder is not pointed out.
    write(book / "elsewhere" / "desk_1_annex.txt", annex_text())
    return book


def test_a_folder_is_paired_by_name_and_every_file_is_accounted_for(workspace, folder):
    book = workspace.portfolio(folder="book")
    items = {item["id"]: item for item in book["items"]}
    assert sorted(items) == ["empty/annex", "good/annex", "wrong/annex"]
    assert items["good/annex"]["all_match"] is True
    assert items["wrong/annex"]["counts"]["Mismatch"] == 1
    assert items["wrong/annex"]["to_review"] == 1
    # Files are shown by their names within the folder, not by full paths.
    assert items["good/annex"]["agreement"] == "good/annex.txt"
    assert items["good/annex"]["record"] == "good/annex.csv"
    assert items["good/annex"]["record_problems"] == []
    assert "mta.party_a.zero_on_event" in items["good/annex"]["not_in_record"]
    assert book["could_not_run_by_reason"] == [
        {
            "reason": "the record states no term the kit checks on this form",
            "ids": ["empty/annex"],
        }
    ]
    assert "states no term the kit checks" in items["empty/annex"]["could_not_run"]
    assert book["not_paired"] == [
        {"name": "two", "reason": "more than one agreement has this name"}
    ]
    assert book["agreements_alone"] == [
        "agreement-only.txt",
        "elsewhere/desk_1_annex.txt",
        "slip/desk=1 annex.txt",
    ]
    assert book["records_alone"] == ["record-only.csv", "slip/Desk-1-annex.csv"]
    (slip,) = book["names_nearly_alike"]
    assert (slip["agreement"], slip["record"]) == (
        "slip/desk=1 annex.txt",
        "slip/Desk-1-annex.csv",
    )
    assert slip["note"].startswith("not paired")
    assert book["totals"] == {"all match": 1, "to review": 1, "could not run": 1}
    assert book["counts"] == {"Match": 2 * len(RECORD) - 1, "Mismatch": 1}
    # Each item is a saved run that can be asked about.
    wrong = workspace.findings(items["wrong/annex"]["run"], results=["Mismatch"])
    assert [f["finding"] for f in wrong["findings"]] == ["mta.party_a"]


def test_the_batch_command_pairs_the_same_way(folder, capsys):
    assert main(["--batch", str(folder)]) == 1
    out = capsys.readouterr().out
    assert "two: could not run: more than one agreement has this name\n" in out
    assert "slip/desk=1 annex.txt and slip/Desk-1-annex.csv: not paired:" in out
    assert "4 pairs: 1 all match, 1 to review, 2 could not run." in out


def test_pairs_given_one_by_one(workspace, files, tmp_path):
    write(files / "other.csv", rows(mta__party_a="1"))
    outside = write(tmp_path / "elsewhere" / "record.csv", rows())
    book = workspace.portfolio(
        pairs=[
            {"id": "desk-1", "agreement": "annex.txt", "record": "record.csv"},
            {"id": "desk-2", "agreement": "annex.txt", "record": "other.csv"},
            {"agreement": "annex.txt", "record": str(outside)},
        ]
    )
    first, second, third = book["items"]
    assert (first["id"], first["all_match"]) == ("desk-1", True)
    assert (second["id"], second["all_match"]) == ("desk-2", False)
    assert third["id"] == str(outside)
    assert "not under a folder this server may read" in third["could_not_run"]
    assert book["totals"] == {"all match": 1, "to review": 1, "could not run": 1}
    (shared,) = book["agreements_checked_more_than_once"]
    assert shared["ids"] == ["desk-1", "desk-2"]
    assert "agreement_address" not in first


def test_pairs_that_make_no_sense_are_refused(workspace):
    pair = {"id": "a", "agreement": "annex.txt", "record": "record.csv"}
    with pytest.raises(RefusedError, match="either pairs or a folder"):
        workspace.portfolio()
    with pytest.raises(RefusedError, match="either pairs or a folder"):
        workspace.portfolio(pairs=[pair], folder=".")
    with pytest.raises(RefusedError, match="more than one pair has the id a"):
        workspace.portfolio(pairs=[pair, pair])
    with pytest.raises(RefusedError, match="each pair names an agreement and a record"):
        workspace.portfolio(pairs=[{"agreement": "annex.txt"}])
    with pytest.raises(RefusedError, match="is not a folder"):
        workspace.portfolio(folder="annex.txt")


# --------------------------------------------------------------------------
# A report to hand on
# --------------------------------------------------------------------------


def test_a_report_is_exported_with_its_scope_and_limits(workspace):
    run = workspace.check("annex.txt", "record.csv")["run"]
    text = workspace.export(run)
    assert text["document_text"].startswith(
        f"Run: {run}\nKit: {KIT}\nAgreement file: annex.txt\nRecord file: record.csv\nForm: csa-1994-ny\n"
    )
    assert NOTICE in text["document_text"]
    # The same bytes on every system, so the same address.
    assert Path(text["path"]).read_bytes() == text["document_text"].encode("utf-8")
    assert b"\r" not in Path(text["path"]).read_bytes()
    data = workspace.export(run, "json")
    assert "document_text" not in data
    saved = json.loads(Path(data["path"]).read_text(encoding="utf-8"))
    assert (saved["run"], saved["kit"], saved["notice"]) == (run, KIT, NOTICE)
    assert len(saved["findings"]) == len(RECORD)
    assert data["address"].startswith("sha256:")
    with pytest.raises(RefusedError, match="not a format: pdf"):
        workspace.export(run, "pdf")


def test_a_run_saved_with_the_earlier_result_can_still_be_asked_about(workspace):
    """Before 0.4.0 three results were one, "Not stated". Those runs are kept."""
    run = workspace.check("annex.txt", "record.csv")["run"]
    path = Path(workspace.export(run, "json")["path"])
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved["findings"][0] |= {"result": "Not stated", "places": []}
    path.write_text(json.dumps(saved), encoding="utf-8")
    term = saved["findings"][0]["finding"]
    (found,) = [
        f
        for f in workspace.findings(run, unresolved=True)["findings"]
        if f["finding"] == term
    ]
    assert found["result"] == "Not stated"
    assert "sets no value" in found["meaning"]
    assert "sets no value" in workspace.evidence(run, term)["limits"][0]


# --------------------------------------------------------------------------
# The demonstration, on a public sample
# --------------------------------------------------------------------------


def test_the_demonstration_on_public_sample_02(samples, tmp_path):
    """One PDF and one record supplied with it: the date differs, two terms
    are unresolved, and both answers come from one saved run."""
    if shutil.which("pdftotext") is None:
        pytest.skip("pdftotext is not installed")
    name = "02-2016-ny-law-vm-csa"
    workspace = Workspace([samples / "vm-csa-sample-data" / name], tmp_path / "store")
    checked = workspace.check(f"{name}.pdf", f"{name}.json")
    assert checked["form"] == "csa-2016-vm-ny"
    assert checked["agreement"]["read_from"] == "PDF text"
    assert checked["agreement"]["media_type"] == "application/pdf"
    assert checked["counts"] == {"Match": 20, "Mismatch": 1, "No clause found": 2}
    date = workspace.evidence(checked["run"], "annex_date")
    assert date["record_value"] == "2024-06-10"
    assert date["places"][0]["document_text"] == "January 30 2023"
    assert date["places"][0]["page"] == 1
    assert date["places"][0]["location"].startswith("PDF page 1, body p 2,")
    assert "read from PDF text" in date["limits"][0]
    assert "not a page" in date["locations"]
    # The record gives no date for the master agreement. The run says so.
    assert checked["not_in_record"] == ["master_date"]
    assert workspace.findings(checked["run"])["not_in_record"] == ["master_date"]
    unresolved = workspace.findings(checked["run"], unresolved=True)
    assert [(f["finding"], f["note"]) for f in unresolved["findings"]] == [
        (
            "mta.party_a.zero_on_event",
            "the record says there is none",
        ),
        (
            "mta.party_b.zero_on_event",
            "the record says there is none",
        ),
    ]
    assert (
        "does not state them: master_date."
        in workspace.export(checked["run"])["document_text"]
    )

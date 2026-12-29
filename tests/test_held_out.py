"""The held-out set stays held out: its guards, and its separation from the
development set. Nothing here opens a held-out filing."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELD_OUT = json.loads(
    (ROOT / "fixtures" / "edgar-heldout.json").read_text(encoding="utf-8")
)
DEVELOPMENT = json.loads(
    (ROOT / "fixtures" / "edgar-dev.json").read_text(encoding="utf-8")
)


def script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


held_out = script("held_out")


def recorded() -> dict:
    """A filled-in fixture, invented for the guards."""
    annexes = [
        {**annex, "form": "csa-1994-ny", "values": {"mta.party_a": "1"}}
        for annex in HELD_OUT["annexes"]
    ]
    return {"status": "RECORDED by a person on a date.", "annexes": annexes}


def fetched(folder: Path) -> Path:
    for annex in HELD_OUT["annexes"]:
        (folder / held_out.file_name(annex)).write_text("<p>x</p>")
    return folder


def test_the_first_held_out_list_is_the_requirements_list_and_was_tested_before_it_was_used():
    requirements = (ROOT / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8")
    section = requirements.split("Held-out set.")[1].split("For later versions")[0]
    listed = set(re.findall(r"\((https://www\.sec\.gov/[^)]+)\)", section))
    held = {annex["url"] for annex in HELD_OUT["annexes"]}
    assert held == listed
    assert len(held) == 5
    # Its test has run, so its annexes are now development annexes as well.
    result = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-result.json").read_text(encoding="utf-8")
    )
    assert result["summary"]["terms"] == 85
    assert held <= {annex["url"] for annex in DEVELOPMENT["annexes"]}


def test_no_code_or_test_names_a_held_out_address():
    """The addresses live in the fixture and the requirements, nowhere else."""
    paths = [
        *ROOT.glob("src/**/*.py"),
        *ROOT.glob("scripts/*.py"),
        *ROOT.glob("tests/*.py"),
    ]
    for annex in HELD_OUT["annexes"]:
        tail = annex["url"].rsplit("/", 1)[1]
        assert not [p.name for p in paths if tail in p.read_text(encoding="utf-8")]


def test_the_test_refuses_until_the_answers_are_recorded(tmp_path: Path):
    for status in ("NOT RECORDED. Nothing yet.", "DRAFTED, NOT CONFIRMED."):
        fixture = {**recorded(), "status": status}
        with pytest.raises(held_out.NotReadyError, match="not recorded"):
            held_out.ready(fixture, fetched(tmp_path), tmp_path / "result.json")


def test_the_real_test_has_run_once_and_its_result_is_kept():
    """The recorded values, the result and the published numbers agree."""
    result = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-result.json").read_text(encoding="utf-8")
    )
    assert HELD_OUT["status"].startswith("RECORDED")
    assert result["fixture_status"] == HELD_OUT["status"]
    recorded_terms = sum(len(annex["values"]) for annex in HELD_OUT["annexes"])
    summary = result["summary"]
    assert summary["terms"] == recorded_terms == 85
    assert (summary["found_and_read"], summary["mismatches_to_review"]) == (59, 0)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "0 of 85" in readme
    assert "59 of 85 (69%)" in readme


def test_the_second_test_has_run_once_and_its_result_is_kept():
    result = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-2-result.json").read_text(encoding="utf-8")
    )
    assert SECOND["status"].startswith("RECORDED")
    assert result["fixture_status"] == SECOND["status"]
    summary = result["summary"]
    assert (
        summary["terms"]
        == sum(len(annex["values"]) for annex in SECOND["annexes"])
        == 250
    )
    assert (summary["found_and_read"], summary["mismatches_to_review"]) == (118, 0)
    assert summary["recognised"] == {
        "terms": 157,
        "found_and_read": 118,
        "percent": 75.2,
    }
    unreadable = [annex for annex in result["annexes"] if annex.get("unreadable")]
    assert sum(len(annex["results"]) for annex in unreadable) == 60
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "0 of 250" in readme
    assert "118 of 250 (47%)" in readme
    assert "118 of 157 (75%)" in readme


def test_the_third_test_has_run_once_and_its_result_is_kept():
    fixture = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-3.json").read_text(encoding="utf-8")
    )
    result = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-3-result.json").read_text(encoding="utf-8")
    )
    assert result["fixture_status"] == fixture["status"]
    summary = result["summary"]
    assert (
        summary["terms"]
        == sum(len(annex["values"]) for annex in fixture["annexes"])
        == 219
    )
    assert (summary["found_and_read"], summary["mismatches_to_review"]) == (175, 4)
    assert summary["recognised"] == {
        "terms": 205,
        "found_and_read": 175,
        "percent": 85.4,
    }
    mismatched = sorted(
        (annex["id"], term)
        for annex in result["annexes"]
        for term, outcome in annex["results"].items()
        if outcome == "Mismatch"
    )
    # One real difference, agreed beforehand; three names read wrongly.
    assert mismatched == [
        ("2005-1328469", "party_b"),
        ("2007-1385492", "party_b"),
        ("2025-1690080", "party_a"),
        ("2025-1690080", "party_b"),
    ]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "3 of 219 (1.4%)" in readme
    assert "175 of 219 (79.9%)" in readme


def test_the_fourth_test_has_run_once_and_its_result_is_kept():
    fixture = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-4.json").read_text(encoding="utf-8")
    )
    result = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-4-result.json").read_text(encoding="utf-8")
    )
    assert result["fixture_status"] == fixture["status"]
    summary = result["summary"]
    assert (
        summary["terms"]
        == sum(len(annex["values"]) for annex in fixture["annexes"])
        == 19
    )
    assert (summary["found_and_read"], summary["mismatches_to_review"]) == (6, 0)
    assert (summary["forms_right"], summary["refused_rightly"]) == (12, 4)
    assert [annex["id"] for annex in result["annexes"] if annex.get("crashed")] == [
        "2005-1333140"
    ]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "**0 of 19**" in readme
    assert "**6 of 19 (32%)**" in readme
    assert "The kit crashed on one exhibit." in readme


def test_the_fifth_test_has_run_once_and_its_result_is_kept():
    """The bar was no name read wrongly. One was, and the README says so."""
    fixture = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-5.json").read_text(encoding="utf-8")
    )
    result = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-5-result.json").read_text(encoding="utf-8")
    )
    assert result["fixture_status"] == fixture["status"]
    summary = result["summary"]
    assert (
        summary["terms"]
        == sum(len(annex["values"]) for annex in fixture["annexes"])
        == 21
    )
    assert summary["counts"] == {"Match": 16, "Mismatch": 1, "Not found": 4}
    assert (summary["forms_right"], summary["refused_rightly"]) == (12, 3)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "**1 of 21 (4.8%)**: bar not met" in readme
    assert "**16 of 21 (76%)**" in readme


def test_the_test_refuses_an_annex_with_no_form_or_no_values(tmp_path: Path):
    fixture = recorded()
    fixture["annexes"][0]["form"] = None
    with pytest.raises(held_out.NotReadyError, match="form must be one of"):
        held_out.ready(fixture, fetched(tmp_path), tmp_path / "result.json")
    fixture = recorded()
    fixture["annexes"][1]["values"] = {}
    with pytest.raises(held_out.NotReadyError, match="no expected values"):
        held_out.ready(fixture, fetched(tmp_path), tmp_path / "result.json")


def test_a_names_only_set_may_have_an_annex_that_names_no_party(tmp_path: Path):
    fixture = {**recorded(), "measures": "Party names only."}
    fixture["annexes"][1]["values"] = {}
    held_out.ready(fixture, fetched(tmp_path), tmp_path / "result.json")


def test_the_test_refuses_files_that_are_not_fetched(tmp_path: Path):
    with pytest.raises(held_out.NotReadyError, match="--set"):
        held_out.ready(recorded(), tmp_path, tmp_path / "result.json")


def test_the_test_refuses_to_run_twice(tmp_path: Path):
    result = tmp_path / "result.json"
    held_out.ready(recorded(), fetched(tmp_path), result)
    result.write_text("{}")
    with pytest.raises(held_out.NotReadyError, match="It runs once"):
        held_out.ready(recorded(), tmp_path, result)


def test_the_summary_counts_what_was_read_and_what_differs():
    annexes = [
        {
            "form": "csa-1994-ny",
            "detected": "csa-1994-ny",
            "results": {"a": "Match", "b": "Mismatch"},
        },
        {
            "form": "csa-1994-ny",
            "detected": None,
            "results": {"a": "Not found", "b": "Not found"},
        },
        {"form": "other", "detected": None, "results": {}},
    ]
    summary = held_out.summary(annexes)
    assert summary["terms"] == 4
    assert summary["found_and_read_percent"] == 50.0
    assert summary["mismatch_percent"] == 25.0
    assert (summary["forms_right"], summary["refused_rightly"]) == (1, 1)
    assert summary["recognised"] == {"terms": 2, "found_and_read": 2, "percent": 100.0}


def test_the_sixth_test_has_run_once_and_its_result_is_kept():
    """Chosen for the English law forms; it held one English law annex."""
    fixture = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-6.json").read_text(encoding="utf-8")
    )
    summary = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-6-result.json").read_text(encoding="utf-8")
    )["summary"]
    assert fixture["status"].startswith("RECORDED")
    forms_recorded = [annex["form"] for annex in fixture["annexes"]]
    assert forms_recorded.count("csa-1995-en") == 1
    assert forms_recorded.count("csa-1994-ny") == 11
    assert (
        summary["terms"]
        == sum(len(annex["values"]) for annex in fixture["annexes"])
        == 160
    )
    assert summary["counts"] == {
        "Ambiguous": 5,
        "Match": 92,
        "Not found": 61,
        "Not read": 2,
    }
    assert summary["recognised"] == {
        "terms": 122,
        "found_and_read": 92,
        "percent": 75.4,
    }
    assert (summary["forms_right"], summary["refused_rightly"]) == (9, 1)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "**0 of 160**: met" in readme
    assert "**92 of 122 (75.4%)**: missed" in readme
    assert "92 of 160 (57.5%)" in readme


def test_the_seventh_test_has_run_once_and_its_result_is_kept():
    """Chosen by the English forms' heading; the kit refused every annex."""
    fixture = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-7.json").read_text(encoding="utf-8")
    )
    summary = json.loads(
        (ROOT / "fixtures" / "edgar-heldout-7-result.json").read_text(encoding="utf-8")
    )["summary"]
    assert fixture["status"].startswith("RECORDED")
    forms_recorded = [annex["form"] for annex in fixture["annexes"]]
    assert forms_recorded.count("csa-1995-en") == 8
    assert forms_recorded.count("other") == 4
    assert (
        summary["terms"]
        == sum(len(annex["values"]) for annex in fixture["annexes"])
        == 148
    )
    assert summary["counts"] == {"Not found": 148}
    assert (summary["forms_right"], summary["refused_rightly"]) == (0, 3)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "**0 of 148**: met, but only because no term was read" in readme
    assert "**0 of 148 (0%)**: missed" in readme


SECOND = json.loads(
    (ROOT / "fixtures" / "edgar-heldout-2.json").read_text(encoding="utf-8")
)
FILER = re.compile(r"/Archives/edgar/data/(\d+)/")


def unspent() -> dict[str, dict]:
    """The held-out sets whose test has not run: no result file yet."""
    sets = {}
    for path in sorted((ROOT / "fixtures").glob("edgar-heldout-*.json")):
        if (
            "result" not in path.name
            and not path.with_name(f"{path.stem}-result.json").exists()
        ):
            sets[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return sets


def test_an_unspent_held_out_set_shares_no_filer_with_anything_seen():
    everything = (ROOT / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8")
    fixtures = {
        path.stem: path.read_text(encoding="utf-8")
        for path in (ROOT / "fixtures").glob("edgar-*.json")
        if "result" not in path.name
    }
    for name, fixture in unspent().items():
        filers = [FILER.search(annex["url"]).group(1) for annex in fixture["annexes"]]
        # Twenty, unless the search held too few for a period's quota and
        # the fixture says so.
        # A set that takes every exhibit its rule allows says that instead.
        short = "Fewer than the quota" in fixture["chosen_by"]
        every = "No quota was applied" in fixture["chosen_by"]
        assert len(filers) == len(set(filers)), name
        assert len(filers) == 20 or ((short or every) and len(filers) >= 10), name
        seen = everything + "".join(
            text for other, text in fixtures.items() if other != name
        )
        assert not set(filers) & set(FILER.findall(seen)), name


def test_no_code_or_test_names_an_address_of_an_unspent_set():
    paths = [
        *ROOT.glob("src/**/*.py"),
        *ROOT.glob("scripts/*.py"),
        *ROOT.glob("tests/*.py"),
    ]
    for fixture in unspent().values():
        for annex in fixture["annexes"]:
            tail = annex["url"].rsplit("/", 1)[1]
            assert not [p.name for p in paths if tail in p.read_text(encoding="utf-8")]


def test_an_unspent_set_has_no_recorded_value_until_a_person_records_them():
    for name, fixture in unspent().items():
        recorded_values = any(annex["values"] for annex in fixture["annexes"])
        assert not recorded_values or fixture["status"].startswith(
            ("RECORDED", "DRAFTED")
        ), name

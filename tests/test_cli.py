"""The command's exit codes: 0 all match, 1 to review, 2 cannot run."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import RECORD, annex_text

from mathlex_isda.cli import main


def files(tmp_path: Path, text: str | None = None, **changed: str) -> list[str]:
    agreement, record = tmp_path / "annex.txt", tmp_path / "record.csv"
    agreement.write_text(text or annex_text(), encoding="utf-8")
    values = {**RECORD, **{name.replace("__", "."): v for name, v in changed.items()}}
    lines = ["term,value", *(f'{term},"{value}"' for term, value in values.items())]
    record.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [str(agreement), str(record)]


def test_all_match_exits_0_and_the_form_is_detected(tmp_path: Path, capsys):
    assert main(files(tmp_path)) == 0
    out = capsys.readouterr().out
    assert out.startswith("Form: csa-1994-ny\n")
    assert "mta.party_a: Match. Record: 250000" in out
    assert "21 terms checked: 21 Match." in out
    assert "warrants nothing" in out


def test_a_mismatch_exits_1_and_shows_both_sides(tmp_path: Path, capsys):
    assert main(files(tmp_path, mta__party_a="300000")) == 1
    out = capsys.readouterr().out
    assert "mta.party_a: Mismatch. Record: 300000" in out
    assert 'agreement: "$250,000" (body p ' in out
    assert "Mismatch: the agreement states a different value." in out


def test_json_carries_the_same_content(tmp_path: Path, capsys):
    assert main([*files(tmp_path, mta__party_a="300000"), "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["form"] == "csa-1994-ny"
    assert data["counts"] == {"Match": 20, "Mismatch": 1}
    wrong = next(f for f in data["findings"] if f["term"] == "mta.party_a")
    assert (wrong["result"], wrong["record"]) == ("Mismatch", "300000")
    assert wrong["agreement"][0]["quote"] == "$250,000"
    assert "warrants nothing" in data["notice"]


def test_bundle_keeps_the_bundle_and_the_verdict(tmp_path: Path):
    kept = tmp_path / "kept"
    assert main([*files(tmp_path), "--bundle", str(kept)]) == 0
    assert (kept / "bundle.json").exists()
    assert (kept / "verdict.json").exists()


def test_a_file_that_cannot_be_read_exits_2(tmp_path: Path, capsys):
    arguments = files(tmp_path)
    arguments[0] = str(tmp_path / "missing.txt")
    assert main(arguments) == 2
    assert "Cannot run the check" in capsys.readouterr().err


def test_another_form_exits_2_with_the_reason(tmp_path: Path, capsys):
    text = annex_text(law="English Law")
    assert main(files(tmp_path, text)) == 2
    assert "this looks like an English law document" in capsys.readouterr().err


def test_form_overrides_a_heading_that_does_not_say(tmp_path: Path, capsys):
    text = annex_text().replace(
        "(Agreements Subject to New York Law Only)", "(Bilateral)"
    )
    assert main(files(tmp_path, text)) == 2
    capsys.readouterr()
    assert main([*files(tmp_path, text), "--form", "csa-1994-ny"]) == 1
    assert "governing_law: Not found" in capsys.readouterr().out

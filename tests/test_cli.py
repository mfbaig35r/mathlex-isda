"""The command's exit codes: 0 all match, 1 to review, 2 cannot run."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import ANNEX, cdm

from mathlex_isda.cli import main


def files(tmp_path: Path, amount: int) -> list[str]:
    agreement, record = tmp_path / "annex.txt", tmp_path / "record.json"
    agreement.write_text(ANNEX.format(party_a="$100,000"), encoding="utf-8")
    record.write_text(json.dumps(cdm(amount)))
    return [str(agreement), str(record), "--form", "csa-1994-ny"]


def test_all_match_exits_0(tmp_path: Path, capsys):
    assert main(files(tmp_path, 100000)) == 0
    out = capsys.readouterr().out
    assert "mta.party_a: Match. Record: 100000" in out
    assert "warrants nothing" in out


def test_a_mismatch_exits_1_and_shows_both_sides(tmp_path: Path, capsys):
    assert main(files(tmp_path, 250000)) == 1
    out = capsys.readouterr().out
    assert "mta.party_a: Mismatch. Record: 250000" in out
    assert 'agreement: "100,000" (body p 2, characters ' in out


def test_a_file_that_cannot_be_read_exits_2(tmp_path: Path, capsys):
    arguments = files(tmp_path, 100000)
    arguments[0] = str(tmp_path / "missing.txt")
    assert main(arguments) == 2
    assert "Cannot run the check" in capsys.readouterr().err

"""The finder never sees the record's values (requirements, section 3, rule 1)."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from conftest import RECORD, annex, planted

import mathlex_isda.find
from mathlex_isda.check import check, locate
from mathlex_isda.find import Finder, Found
from mathlex_isda.find.patterns import PatternFinder
from mathlex_isda.record import Record
from mathlex_isda.terms import CSA_1994

FINDERS = Path(mathlex_isda.find.__file__).parent


def test_a_finder_is_given_a_term_name_and_the_agreement_only():
    for finder in (Finder, PatternFinder):
        parameters = list(inspect.signature(finder.find).parameters)
        assert parameters == ["self", "term_id", "agreement"]


def test_no_finder_module_imports_the_record_or_the_check():
    for module in [*FINDERS.glob("*.py"), FINDERS.parent / "forms.py"]:
        tree = ast.parse(module.read_text(encoding="utf-8"))
        imported = {
            name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import | ast.ImportFrom)
            for name in [getattr(node, "module", None), *(a.name for a in node.names)]
            if name
        }
        banned = [
            n for n in imported if n.split(".")[-1] in ("record", "check", "bundle")
        ]
        assert not banned, module.name


def test_the_check_hands_the_finder_names_and_never_values():
    assert list(inspect.signature(locate).parameters) == [
        "agreement",
        "term_ids",
        "finder",
    ]


def test_the_finder_is_asked_the_same_whatever_the_record_says():
    """Run the check on the true record and on one wrong in every term. The
    finder must receive identical calls and return identical places."""

    class Recording:
        def __init__(self) -> None:
            self.calls: list[tuple[str, int, tuple[Found, ...]]] = []

        def find(self, term_id, agreement) -> list[Found]:
            found = PatternFinder().find(term_id, agreement)
            self.calls.append((term_id, id(agreement), tuple(found)))
            return found

    agreement = annex()
    true, wrong = Recording(), Recording()
    check(agreement, Record(RECORD), CSA_1994, finder=true)
    changed = {term: planted(term, value)[0] for term, value in RECORD.items()}
    report = check(agreement, Record(changed), CSA_1994, finder=wrong)
    assert true.calls == wrong.calls
    assert {f.result.value for f in report.findings} == {"Mismatch"}

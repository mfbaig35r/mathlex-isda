"""The finder never sees the record's values (requirements, section 3, rule 1)."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from conftest import annex

import mathlex_isda.find
from mathlex_isda.check import locate
from mathlex_isda.find import Finder, Found
from mathlex_isda.find.patterns import PatternFinder

FINDERS = Path(mathlex_isda.find.__file__).parent


def test_a_finder_is_given_a_term_name_and_the_agreement_only():
    for finder in (Finder, PatternFinder):
        parameters = list(inspect.signature(finder.find).parameters)
        assert parameters == ["self", "term_id", "agreement"]


def test_no_finder_module_imports_the_record():
    for module in FINDERS.glob("*.py"):
        tree = ast.parse(module.read_text())
        imported = {
            name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import | ast.ImportFrom)
            for name in [getattr(node, "module", None), *(a.name for a in node.names)]
            if name
        }
        assert not any("record" in name for name in imported), module.name


def test_the_check_hands_the_finder_names_and_never_values():
    seen = []

    class Recording:
        def find(self, term_id, agreement) -> list[Found]:
            seen.append((term_id, agreement))
            return []

    agreement = annex()
    locate(agreement, ["mta.party_a"], Recording())
    assert seen == [("mta.party_a", agreement)]
    assert list(inspect.signature(locate).parameters) == [
        "agreement",
        "term_ids",
        "finder",
    ]

"""Write the rule package's document type definitions from the term list.

    python scripts/build_package.py

The definitions are committed. A test fails when they differ from what this
script would write, so the package and the term list cannot drift apart.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mathlex_isda import terms

PACKAGE = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "mathlex_isda"
    / "package"
    / "finance.isda"
)


def rendered(form: str) -> str:
    return json.dumps(terms.definition(form), indent=2) + "\n"


def main() -> int:
    for form in terms.FORMS:
        (PACKAGE / f"{form}.json").write_text(
            rendered(form), encoding="utf-8", newline="\n"
        )
        sys.stdout.write(f"wrote {form}.json\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

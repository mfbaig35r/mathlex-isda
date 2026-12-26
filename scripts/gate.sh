#!/usr/bin/env bash
# The local gate: every check CI runs, on a clean copy of the working tree.
#
#     scripts/gate.sh
#
# It copies the files git would track (committed or not, ignored files left
# out) to a fresh folder, installs from the lock file there, and runs the
# linter, the formatter check, the tests with the samples required, and a
# wheel build. Needs uv, git, rsync and pdftotext.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
LOG="$WORK.log"

python3 "$ROOT/scripts/fetch_samples.py"

cd "$ROOT"
git ls-files -co --exclude-standard -z | rsync -a --from0 --files-from=- . "$WORK"
cd "$WORK"

run() {
  echo "== $*" | tee -a "$LOG"
  "$@" >>"$LOG" 2>&1 || { echo "FAILED: $*  (log: $LOG)"; tail -40 "$LOG"; exit 1; }
}

run uv sync --locked --python 3.13
run uv run ruff check .
run uv run ruff format --check .
export MATHLEX_ISDA_REQUIRE_SAMPLES=1
export MATHLEX_ISDA_SAMPLES="$ROOT/.samples/common-domain-model"
# The SEC filings, where they have been fetched. Their tests skip otherwise.
export MATHLEX_ISDA_FILINGS="$ROOT/.samples/edgar"
run uv run pytest
run uv build --wheel --out-dir dist
run sh -c 'unzip -l dist/*.whl | grep -q "mathlex_isda/package/finance.isda/package.json"'

grep -E "passed|failed|skipped" "$LOG" | tail -1
echo "GATE PASSED on a clean copy at $WORK (log: $LOG)"

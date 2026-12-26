"""Fetch the public sample agreements into .samples/, at one pinned commit.

    python scripts/fetch_samples.py

The samples are the invented credit support documents in the Common Domain
Model repository, each a PDF with its data file. They are fetched, never
committed here, because some PDFs contain ISDA form text. Needs git.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPOSITORY = "https://github.com/finos/common-domain-model"
COMMIT = "905daee3ae779a49e04f30e11e07bce744cde3ea"
FOLDER = "examples/samples/legal-agreements"
TARGET = Path(__file__).resolve().parents[1] / ".samples" / "common-domain-model"


def git(*arguments: str) -> None:
    subprocess.run(["git", "-C", str(TARGET), *arguments], check=True)


def at_commit() -> bool:
    if not (TARGET / ".git").exists():
        return False
    head = subprocess.run(
        ["git", "-C", str(TARGET), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return head.stdout.strip() == COMMIT and (TARGET / FOLDER).is_dir()


def main() -> int:
    if at_commit():
        sys.stdout.write(f"Samples already at {COMMIT[:7]}: {TARGET / FOLDER}\n")
        return 0
    TARGET.mkdir(parents=True, exist_ok=True)
    if not (TARGET / ".git").exists():
        git("init", "--quiet")
        git("remote", "add", "origin", REPOSITORY)
    # Only the samples folder, and only this commit: the repository is large.
    git("sparse-checkout", "set", FOLDER)
    git("fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", COMMIT)
    git("checkout", "--quiet", "--detach", COMMIT)
    sys.stdout.write(f"Samples at {COMMIT[:7]}: {TARGET / FOLDER}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

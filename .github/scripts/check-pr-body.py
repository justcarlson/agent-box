#!/usr/bin/env python3
"""Check a PR body against the pr skill. Stdlib only.

Usage:
  check-pr-body.py BODY.md          read the body from a file
  check-pr-body.py -                read it from stdin
  PR_BODY="..." check-pr-body.py    read it from the environment

Checks: `## Summary` (with a visual), `## Evidence` (filled **Before:** and
**After:**), `## Merge Danger` (**Door:** and **Blast Radius:**), each once and
in that order, no template placeholders. With --require-new-tests, a diff that
adds net test lines also needs a `### New tests` section.

Exit codes: 0 ok, 1 body failed, 2 usage error. Errors print as GitHub
`::error` annotations, which also read fine in a terminal.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

TEMPLATE_URL = "https://github.com/mattpocock/skills/blob/main/skills/engineering/pr/SKILL.md"
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|[._-](test|spec)\.[A-Za-z0-9]+$")
PLACEHOLDERS = re.compile(
    r"<(?:diagram, diff-sketch, or tree|screenshot/output/[^>]*|one-way or two-way|one-word description|optional:[^>]*)>"
)


def check(body: str, require_new_tests: bool = False, net_test_loc: int = 0) -> list[str]:
    body = body.replace("\r\n", "\n")
    errors: list[str] = []
    # Headings inside fenced blocks do not count.
    text = re.sub(r"(?ms)^ {0,3}(```|~~~).*?^ {0,3}\1[^\n]*$", lambda m: re.sub(r"(?m)^#", " ", m.group(0)), body)
    headings = re.findall(r"(?m)^## +(.+?)\s*$", text)
    wanted = ["Summary", "Evidence", "Merge Danger"]
    if [h for h in headings if h in wanted] != wanted:
        errors.append("Use the headings ## Summary, ## Evidence, ## Merge Danger, once each and in that order.")
    if not body.lstrip().startswith("## Summary"):
        errors.append("Start the body at ## Summary, with no preamble.")

    def section(name: str) -> str:
        match = re.search(rf"(?ms)^## +{re.escape(name)}\s*$(.*?)(?=^## |\Z)", text)
        return match.group(1) if match else ""

    summary = section("Summary")
    if not re.search(r"(?m)^ {0,3}(```|~~~)", summary) and "![" not in summary:
        errors.append("Summary needs a visual: a fenced diagram, tree, diff, or code block.")
    evidence = section("Evidence")
    for label in ("Before", "After"):
        # Content may follow on the same line or below, up to the next label.
        match = re.search(rf"(?s)\*\*{label}:\*\*(.*?)(?=\*\*(?:Before|After):\*\*|\Z)", evidence)
        if not match or not match.group(1).strip():
            errors.append(f"Evidence needs a filled **{label}:** line.")
    danger = section("Merge Danger")
    if not re.search(r"\*\*Door:\*\* *(one|two)-way\b", danger, re.I):
        errors.append("Merge Danger needs **Door:** one-way or two-way.")
    if not re.search(r"\*\*Blast Radius:\*\* *\S", danger):
        errors.append("Merge Danger needs a filled **Blast Radius:** line.")
    placeholders = PLACEHOLDERS.findall(body)
    if placeholders:
        errors.append("Replace template placeholders: " + ", ".join(sorted(set(placeholders))))
    if require_new_tests and net_test_loc > 0:
        tests = re.search(r"(?ms)^### +New tests\s*$(.*?)(?=^#{1,3} |\Z)", text)
        if not tests or not tests.group(1).strip():
            errors.append(f"The diff adds {net_test_loc} net test lines: add a filled ### New tests section naming the invariant each one guards.")
    return errors


def net_test_lines(base: str) -> int:
    """Net added lines in test files for `git diff base...HEAD`. 0 when git cannot say."""
    try:
        proc = subprocess.run(
            ["git", "diff", "--numstat", "--no-renames", f"{base}...HEAD"], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    if proc.returncode != 0:
        return 0
    total = 0
    for line in proc.stdout.splitlines():
        added, removed, path = (line.split("\t", 2) + ["", "", ""])[:3]
        if added.isdigit() and removed.isdigit() and TEST_PATH.search(path):
            total += int(added) - int(removed)
    return max(total, 0)


def read_body(source: str | None) -> str | None:
    if source == "-":
        return sys.stdin.read()
    if source:
        try:
            with open(source, encoding="utf-8") as fh:
                return fh.read()
        except OSError as exc:
            print(f"error: cannot read {source}: {exc.strerror}", file=sys.stderr)
            return None
    return os.environ.get("PR_BODY") or ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check-pr-body.py", description="Check a PR body against the pr skill.")
    parser.add_argument("body", nargs="?", help="body file, or - for stdin (default: $PR_BODY)")
    parser.add_argument("--require-new-tests", action="store_true", help="need ### New tests when the diff adds net test lines")
    parser.add_argument("--base", default="origin/main", help="base ref for the test line count (default: origin/main)")
    parser.add_argument("--test-loc", type=int, help="net test lines, instead of reading git")
    args = parser.parse_args(argv)
    body = read_body(args.body)
    if body is None:
        return 2
    loc = args.test_loc if args.test_loc is not None else (net_test_lines(args.base) if args.require_new_tests else 0)
    errors = check(body, args.require_new_tests, loc)
    for error in errors:
        print(f"::error title=PR body::{error}")
    if errors:
        print(f"Template: {TEMPLATE_URL}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

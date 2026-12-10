#!/usr/bin/env python3
"""Verify that a skill's SKILL.md version matches its target script SKILL_VERSION."""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL_VERSION = "3.0.0"


def extract_skill_md_version(path: Path) -> str | None:
    text = path.read_text(encoding="utf-8-sig")
    m = re.match(r"^---\s*\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not m:
        return None
    vm = re.search(r'^version:\s*["\x27]?([^"\x27\r\n]+)["\x27]?', m.group(1), re.MULTILINE)
    return vm.group(1).strip() if vm else None


def extract_script_version(path: Path) -> str | None:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    m = re.search(r'(?:^|\n)\s*(?:[%#]\s*)?\$?SKILL_VERSION\s*=\s*["\x27]([^"\x27]+)["\x27]', text)
    return m.group(1).strip() if m else None


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] in ("--version", "-V"):
        print(f"{Path(__file__).name} {SKILL_VERSION}")
        return 0
    if len(argv) < 3:
        print("Usage: verify_skill_version.py <SKILL.md> <script1> [<script2> ...]", file=sys.stderr)
        return 1

    skill_md = Path(argv[1])
    if not skill_md.is_file():
        print(f"ERROR: SKILL.md not found: {skill_md}", file=sys.stderr)
        return 1

    expected = extract_skill_md_version(skill_md)
    if not expected:
        print(f"VERSION MISMATCH: no version found in {skill_md}", file=sys.stderr)
        return 2

    mismatches: list[str] = []
    checked = 0
    for raw in argv[2:]:
        sp = Path(raw)
        if not sp.is_file():
            mismatches.append(f"{sp}: file not found")
            continue
        actual = extract_script_version(sp)
        checked += 1
        if actual != expected:
            mismatches.append(f"{sp}: script={actual!r} != skill={expected!r}")

    if mismatches:
        for item in mismatches:
            print(f"VERSION MISMATCH: {item}", file=sys.stderr)
        return 2

    print(f"VERSION OK: {expected} ({checked} script(s) verified against {skill_md.name})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

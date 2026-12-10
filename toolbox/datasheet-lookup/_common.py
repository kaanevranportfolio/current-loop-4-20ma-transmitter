"""Shared helpers for the datasheet-lookup scripts: variant gate, printed page, report line."""

SKILL_VERSION = "3.0.0"
import json
import os
import pathlib
import re
import sys

import pymupdf

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

SKILL = pathlib.Path(__file__).resolve().parent
MAX_LINES = 60


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def load_registry():
    return json.loads((SKILL / "doc_registry.json").read_text(encoding="utf-8"))


def entry_parts(e):
    """Devices a registry entry covers: its `parts` list, or the single `part` (entries without `parts` are single-device)."""
    return list(e.get("parts") or [e["part"]])


def gate(pdf_path, doc, part=None, need_part=False):
    """Stop (exit 2) unless the document matches its registry entry; returns the entry.

    Prints one GATE line. Documents not in the registry are refused. Only the pages needed are read: `require` strings
    are looked for page by page and the scan stops as soon as all are found (and pages 1-3 are read), so a 1000-page
    reference manual is not read into memory by the gate.

    Device scope (T-027): a document whose entry has several `parts` (ST LM217/LM317, MCU family) is refused with exit 2
    when `need_part` is set and no `part` is given; a `part` that is not in `parts` is refused in every case."""
    e = load_registry().get(pathlib.Path(pdf_path).name)
    name = pathlib.Path(pdf_path).name
    if e is None:
        fail(f"GATE FAIL: {name} is not in doc_registry.json. Identify part, variant and "
                 "revision from the document, then add it. Lookup stopped.")
    problems = []
    missing = set(e.get("require", []))
    texts = []
    for i in range(len(doc)):
        if i >= 3 and not missing:
            break
        t = doc[i].get_text()
        if i < 3:
            texts.append(t)
        missing = {s for s in missing if s not in t}
    for s in e.get("require", []):
        if s in missing:
            problems.append(f"required text '{s}' not in document")
    head = "\n".join(texts[:3])
    for s in e.get("forbid", []):
        if s in head:
            problems.append(f"forbidden text '{s}' on pages 1-3 (different part?)")
    rev = [s for s in e.get("revision", []) if s in "\n".join(texts[:2])]
    if e.get("revision") and not rev:
        problems.append(f"revision {e['revision']} not on pages 1-2")
    if problems:
        fail("GATE FAIL: " + "; ".join(problems) + ". Lookup stopped; report to the engineer.")
    parts = entry_parts(e)
    chosen = None
    if part is not None:
        chosen = next((p for p in parts if p.upper() == part.upper()), None)
        if chosen is None:
            fail(f"GATE FAIL: --part {part} is not a device of {name}; parts: {', '.join(parts)}.")
    elif need_part and len(parts) > 1:
        fail(f"GATE FAIL: {name} covers several devices ({', '.join(parts)}); give --part <device>. "
             "Reading without a device would mix their values.")
    print(f"GATE OK: {name} = {e['part']}; revision {', '.join(rev) or 'not required'}; "
          f"{len(doc)} PDF pages" + (f"; device {chosen}" if chosen and len(parts) > 1 else ""))
    return e


class Scope:
    """Device scope of one read of a multi-device document: `parts` = the family, `part` = the chosen device."""

    def __init__(self, parts, part):
        self.parts = list(parts)
        self.part = next(p for p in parts if p.upper() == part.upper())

    def named(self, text):
        """Family devices named in `text` as whole tokens ('LM317' does not match 'LM317B')."""
        return [p for p in self.parts
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(p)}(?![A-Za-z0-9])", text or "", re.I)]

    def header(self):
        return f"Cihaz: {self.part} (belge ailesi: {'/'.join(self.parts)})"


def make_scope(entry, part):
    """Scope for a multi-device registry entry and a chosen part; None for a single-device document (behaviour unchanged)."""
    if not entry:
        return None
    parts = entry_parts(entry)
    return Scope(parts, part) if len(parts) > 1 and part else None


def printed_page(doc, n):
    """Printed page label of PDF page n, or None when it cannot be determined."""
    t = doc[n - 1].get_text()
    m = re.search(r"Page (\d+) of \d+", t)
    if m:
        return m.group(1)
    lines = [x.strip() for x in t.splitlines() if x.strip()]
    for x in reversed(lines[-6:]):
        if re.fullmatch(r"\d{1,3}", x):
            return x
    return None


def page_tag(doc, n):
    p = printed_page(doc, n)
    if p is None:
        return f"PDF p.{n} (printed page: not determinable)"
    return f"PDF p.{n}" + ("" if p == str(n) else f" (printed p.{p})") + ("" if p != str(n) else " (printed same)")


def report(lines=0, tables=0, images=0):
    print(f"REPORT: lines_read={lines} tables_used={tables} images_used={images}")

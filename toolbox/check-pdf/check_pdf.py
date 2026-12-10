"""check_pdf.py: turn a markdown check table into a PDF for the engineer, with a clickable Crop column.

Usage (from the project root):
    python toolbox\\check-pdf\\check_pdf.py docs\\FOOTPRINTS.md            -> docs\\FOOTPRINTS.pdf
    python toolbox\\check-pdf\\check_pdf.py docs\\review\\erc_findings.md --out docs\\review\\erc_findings.pdf
    python toolbox\\check-pdf\\check_pdf.py <md> --crops docs\\ref\\_crops docs\\figures docs\\review\\crops

Rules (kit CLAUDE.md "Human reading" and "PDF crop link"):
- The md file stays the source; the PDF is generated output and is never edited by hand.
- Every table row that names a crop PNG anywhere in its cells (datasheet crop D<nn>_p<page>_<topic>.png, or a kicad-cli
  schematic/board export PNG) gets a "Crop" cell: crop name + PDF page number, an internal link to that page.
- Each distinct crop is placed once on its own page (after the tables), with a caption and "back to table" links
  (one per table row that cites the crop, up to 12; each jumps to that row).
- A named crop that is not found in any crops folder is printed on the page and in the script output (no failure).
- Grouped header (pdf_tables.py header tree): columns named by path, outside in: `Legacy chip / MIN`, `Legacy chip / TYP`,
  `Legacy chip / MAX`, `New chip / MIN` ... or `VALUE / Legacy Chip`, `VALUE / New Chip`; plain `UNIT` is shared by all groups.
  Every group is checked on its own with the rules below (all roles present, no empty cell, UNIT shift).
- Datasheet value table (a header column like "D01 p."): must have MIN, TYP, MAX, UNIT columns, no empty MIN/TYP/MAX cell
  ("not found" is a value), no two consecutive rows with identical parameter/symbol/condition. Violation: CHECK FAIL on
  stderr, exit code 2, no PDF. Other tables are not checked, except: in ANY table a cell or Note that still carries
  an [AMBIGUOUS ...] marker (pdf_tables.py: merged cell not split yet) is a CHECK FAIL too. A [NON-PARAMETER TABLE ...]
  marker anywhere (pdf_tables.py: package outline table) is a CHECK FAIL (non-parameter table).
- Multi-device document (T-027): when the registry entry of the document a value table cites (`D04 p.` -> D04_*.pdf in
  toolbox\\datasheet-lookup\\doc_registry.json) has several `parts`, the md needs a `Cihaz: <device> (belge ailesi: A/B/C)` line
  (pdf_tables.py --part prints it) above that table, naming one of the parts; otherwise CHECK FAIL. A cell or Note that still
  carries [DEVICE SCOPE UNKNOWN ...] is a CHECK FAIL too. Single-device and unregistered documents: no change.
- Same inputs -> same output (reportlab invariant mode: no creation date).
Needs: reportlab (pip install reportlab). Arial is used when present (Windows), else Helvetica.
"""

SKILL_VERSION = "3.0.0"
import argparse
import json
import pathlib
import re
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)

ROOT = pathlib.Path.cwd()  # project root (run from the project root)
REGISTRY = pathlib.Path(__file__).resolve().parent.parent / "datasheet-lookup" / "doc_registry.json"
DEFAULT_CROPS = ["docs/ref/_crops", "docs/figures", "docs/review/crops", "docs/review"]
PAGE = landscape(A4)
MARGIN = 14 * mm
FRAME_W = PAGE[0] - 2 * MARGIN
FRAME_H = PAGE[1] - 2 * MARGIN - 8 * mm
CROP_RE = re.compile(r"([A-Za-z0-9][\w.\-]*\.png)", re.I)

WIN = pathlib.Path(r"C:\Windows\Fonts")
FONT, FONTB = "Helvetica", "Helvetica-Bold"
if (WIN / "arial.ttf").exists() and (WIN / "arialbd.ttf").exists():
    pdfmetrics.registerFont(TTFont("Arial", str(WIN / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(WIN / "arialbd.ttf")))
    pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial", boldItalic="Arial-Bold")
    FONT, FONTB = "Arial", "Arial-Bold"

S_CELL = ParagraphStyle("cell", fontName=FONT, fontSize=9, leading=11.2)
S_HEAD = ParagraphStyle("head", fontName=FONTB, fontSize=9, leading=11.2, textColor=colors.white)
S_TITLE = ParagraphStyle("title", fontName=FONTB, fontSize=17, leading=21, spaceAfter=4)
S_H2 = ParagraphStyle("h2", fontName=FONTB, fontSize=13, leading=16, spaceBefore=8, spaceAfter=3)
S_BODY = ParagraphStyle("body", fontName=FONT, fontSize=10, leading=13)
S_CAP = ParagraphStyle("cap", fontName=FONT, fontSize=10, leading=13, textColor=colors.HexColor("#334155"))
S_MISS = ParagraphStyle("miss", fontName=FONTB, fontSize=9, leading=11, textColor=colors.HexColor("#b91c1c"))


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def md(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`(.+?)`", r"<font name='Courier'>\1</font>", s)


def anchor(name):
    return "crop_" + re.sub(r"\W", "_", name)


def split_cells(line):
    """md table row -> cells. A '\\|' inside a cell is not a column separator and shows as '|'."""
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def parse(text):
    """-> list of blocks: ("h", level, text) | ("p", text) | ("t", header, rows)."""
    blocks, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("#"):
            lvl = len(ln) - len(ln.lstrip("#"))
            blocks.append(("h", lvl, ln.lstrip("#").strip()))
        elif ln.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            head, rows = split_cells(ln), []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_cells(lines[i]))
                i += 1
            blocks.append(("t", head, rows))
            continue
        elif ln.strip():
            blocks.append(("p", ln.strip()))
        i += 1
    return blocks


DS_PAGE_RE = re.compile(r"^(d\s*\d+|d?\s*<nn>)\s*p\.$", re.I)
DS_COLS = ("MIN", "TYP", "MAX", "UNIT")
VALUE_COLS = ("VALUE", "UNIT")
DASHES = "-−–—"          # hyphen, minus sign, en dash, em dash: a dash ALONE is an unprinted cell
EMPTY_CELLS = {"", "n/a", "yok"} | set(DASHES)
NO_CONDITION = "[NO CONDITION: crop checked]"   # written by the engineer by hand, never generated
RULE_HINT = ("; expected header: Parametre | Symbol | Condition | MIN | TYP | MAX | UNIT | D<nn> p. | Crop | Note"
             " (single-value tables: Parametre | Symbol | Condition | VALUE | UNIT | D<nn> p. | Crop | Note)"
             " (grouped header: one column per group and role, path outside in: Legacy chip / MIN | Legacy chip / TYP |"
             " Legacy chip / MAX | New chip / MIN | ... | UNIT, or VALUE / Legacy Chip | VALUE / New Chip | UNIT)"
             "; MIN/TYP/MAX of one printed row go in ONE row; unprinted cell = not found")


ROLES = ("min", "typ", "max", "value", "unit")


def role_columns(head, shown):
    """Header cells (lower case: head, as written: shown) -> {role: [(column index, group)]}. Role = first ' / ' segment
    that is MIN/TYP/MAX/VALUE/UNIT; group = the other segments as written ('' for a plain 'MIN'). Cells without a role
    word are not listed."""
    out = {}
    for i, (h, sh) in enumerate(zip(head, shown)):
        segs, orig = [x.strip() for x in h.split(" / ")], [x.strip() for x in sh.split(" / ")]
        r = next((k for k, x in enumerate(segs) if x in ROLES), None)
        if r is not None:
            out.setdefault(segs[r], []).append((i, " / ".join(orig[:r] + orig[r + 1:])))
    return out


def check_grouped_table(head, rows, cols, shown):
    """Grouped header (T-023): every group has all roles of its table kind (MIN+TYP+MAX, or VALUE), each group's cells are
    checked on their own with the same rules as a flat table; a plain UNIT column is shared by all groups, or every group
    has its own UNIT. head = lower-case header, shown = header as written (for the messages). -> CHECK FAIL messages."""
    errors = []
    is_value = "value" in cols and not any(c in cols for c in ("min", "typ", "max"))
    roles = ("value",) if is_value else ("min", "typ", "max")
    groups = []
    for r in roles:
        for _, g in cols.get(r, []):
            if g not in groups:
                groups.append(g)
    for g in groups:
        miss = [r.upper() for r in roles if not any(gg == g for _, gg in cols.get(r, []))]
        if miss:
            errors.append(f"CHECK FAIL: datasheet value table: group '{g or '-'}' lacks column(s): {', '.join(miss)}{RULE_HINT}")
    if "unit" not in cols:
        errors.append(f"CHECK FAIL: datasheet value table lacks column(s): UNIT{RULE_HINT}")
    elif len(cols["unit"]) > 1:
        ug = {g for _, g in cols["unit"]}
        if "" not in ug and not set(groups) <= ug:
            errors.append(f"CHECK FAIL: datasheet value table: UNIT is given for some groups only{RULE_HINT}")
    if errors:
        return errors
    cell = lambda r, i: r[i].strip() if i < len(r) else ""
    for n, r in enumerate(rows, 1):
        for role in roles:
            for i, g in cols[role]:
                if cell(r, i).lower() in EMPTY_CELLS:
                    errors.append(f"CHECK FAIL: row {n}: empty {shown[i]} cell (write 'not found'){RULE_HINT}")
        for i, g in cols["unit"]:
            unit = cell(r, i)
            if re.match(r"^[-+±−–—]?\s*\d", unit):
                errors.append(f"CHECK FAIL: row {n}: {shown[i]} cell holds a value ('{unit}'); fix the column shift{RULE_HINT}")
        if "note" in head and "[VALUE IN UNIT COLUMN" in (r[head.index("note")] if head.index("note") < len(r) else ""):
            errors.append(f"CHECK FAIL: row {n}: Note still carries [VALUE IN UNIT COLUMN ...]; "
                          f"fix the column shift and remove the marker{RULE_HINT}")
    return errors


def check_names_and_repeats(head, rows):
    """Parametre / Condition cells that are 'not found' and consecutive rows repeating parameter/symbol/condition (same
    rules for flat and grouped value tables). -> CHECK FAIL messages."""
    errors = []
    cell = lambda r, name: r[head.index(name)].strip() if head.index(name) < len(r) else ""
    for n, r in enumerate(rows, 1):
        if all(c in head for c in ("parametre", "condition")):
            if cell(r, "parametre").lower() in EMPTY_CELLS | {"not found"}:
                errors.append(f"CHECK FAIL: row {n}: Parametre cell is 'not found'; a value row has a name, "
                              f"read it from the crop{RULE_HINT}")
            if cell(r, "condition").lower() == "not found" and not (
                    "note" in head and NO_CONDITION in cell(r, "note")):
                errors.append(f"CHECK FAIL: row {n}: Condition cell is 'not found'; read the condition from the "
                              f"crop, or (only if the crop shows none) the engineer writes {NO_CONDITION} in "
                              f"Note{RULE_HINT}")
    keys = [tuple(cell(r, c) for c in ("parametre", "symbol", "condition")) if all(
        c in head for c in ("parametre", "symbol", "condition")) else None for r in rows]
    for n in range(1, len(rows)):
        k = keys[n - 1]
        if k and all(k) and k == keys[n]:
            errors.append(f"CHECK FAIL: rows {n} and {n + 1} repeat parameter/symbol/condition; "
                          f"one printed row must be one table row{RULE_HINT}")
    return errors


def check_datasheet_tables(blocks):
    """Datasheet value tables (header has a 'D<nn> p.' column): MIN/TYP/MAX/UNIT columns present, no empty
    MIN/TYP/MAX cell, no two consecutive rows repeating parameter/symbol/condition. Other tables are not checked.
    -> list of CHECK FAIL messages."""
    errors = []
    for b in blocks:
        if b[0] != "t" or not any(DS_PAGE_RE.match(h.strip()) for h in b[1]):
            continue
        head = [h.strip().lower() for h in b[1]]
        is_value = "value" in head and not any(c in head for c in ("min", "typ", "max"))
        need = VALUE_COLS if is_value else DS_COLS
        shown = [h.strip() for h in b[1]]
        cols = role_columns(head, shown)
        if any(g for lst in cols.values() for _, g in lst):
            got = check_grouped_table(head, b[2], cols, shown)
            errors += got or check_names_and_repeats(head, b[2])
            continue
        lacking = [c for c in need if c.lower() not in head]
        if lacking:
            errors.append(f"CHECK FAIL: datasheet value table lacks column(s): {', '.join(lacking)}{RULE_HINT}")
            continue
        cell = lambda r, name: r[head.index(name)].strip() if head.index(name) < len(r) else ""
        rows = b[2]
        for n, r in enumerate(rows, 1):
            cols = ("value",) if is_value else ("min", "typ", "max")
            if any(cell(r, c).lower() in EMPTY_CELLS for c in cols):
                errors.append(f"CHECK FAIL: row {n}: empty {'VALUE' if is_value else 'MIN/TYP/MAX'} cell "
                              f"(write 'not found'){RULE_HINT}")
        for n, r in enumerate(rows, 1):
            unit = cell(r, "unit")
            if re.match(r"^[-+±−–—]?\s*\d", unit):
                errors.append(f"CHECK FAIL: row {n}: UNIT cell holds a value ('{unit}'); fix the column shift{RULE_HINT}")
            if "note" in head and "[VALUE IN UNIT COLUMN" in cell(r, "note"):
                errors.append(f"CHECK FAIL: row {n}: Note still carries [VALUE IN UNIT COLUMN ...]; "
                              f"fix the column shift and remove the marker{RULE_HINT}")
        errors += check_names_and_repeats(head, rows)
    return errors


MARKERS = (("[AMBIGUOUS", "[AMBIGUOUS ...]", "split the cell by hand into MIN/TYP/MAX and remove the marker"),
           ("[BAD GLYPH", "[BAD GLYPH ...]", "fix the character by hand and remove the marker"),
           ("[DEVICE SCOPE UNKNOWN", "[DEVICE SCOPE UNKNOWN ...]",
            "check on the page which device the table belongs to and remove the marker"))


def check_ambiguous_marker(blocks):
    """Any table (datasheet value table or not): a cell or Note still carrying an extractor marker ([AMBIGUOUS ...]: a
    merged cell nobody has split by hand yet; [BAD GLYPH ...]: a character the PDF font could not give).
    -> list of CHECK FAIL messages."""
    errors = []
    for b in blocks:
        if b[0] != "t":
            continue
        for n, r in enumerate(b[2], 1):
            for key, shown, todo in MARKERS:
                if any(key in c for c in r):
                    errors.append(f"CHECK FAIL: row {n}: Note still carries {shown}; read the crop, {todo}{RULE_HINT}")
    return errors


NON_PARAM = "[NON-PARAMETER TABLE"


def check_non_parameter(blocks):
    """The marker pdf_tables.py puts on a package outline table (INCHES / MILLIMETERS ...) anywhere in the md (heading,
    paragraph, table header or cell): that table is not a datasheet value table. -> list of CHECK FAIL messages."""
    texts = []
    for b in blocks:
        texts += [b[2]] if b[0] == "h" else [b[1]] if b[0] == "p" else b[1] + [c for r in b[2] for c in r]
    return [f"CHECK FAIL: {NON_PARAM} ...] is still in the md: a dimensions table is a non-parameter table, not a "
            f"datasheet value table; remove it from the md (read it from the drawing by hand){RULE_HINT}"
            for t in texts if NON_PARAM in t][:1]


DEVICE_LINE_RE = re.compile(r"^Cihaz:\s*(\S+)")
DS_ID_RE = re.compile(r"^d\s*(\d+)\s*p\.$", re.I)


def doc_parts(registry, doc_id):
    """Devices of the registry entry D<nn>_*.pdf; None when the document is not registered."""
    for name, e in registry.items():
        if isinstance(e, dict) and name.upper().startswith(doc_id.upper() + "_"):
            return list(e.get("parts") or [e["part"]])
    return None


def check_device_lines(blocks, registry):
    """Multi-device documents (registry `parts` > 1): a datasheet value table that cites such a document needs a
    `Cihaz: <device> (belge ailesi: ...)` paragraph after the previous table, and the device must be one of the parts.
    -> list of CHECK FAIL messages."""
    errors, device, tno = [], None, 0
    for b in blocks:
        if b[0] == "p" and DEVICE_LINE_RE.match(b[1]):
            device = DEVICE_LINE_RE.match(b[1]).group(1)
            continue
        if b[0] != "t":
            continue
        tno += 1
        ids = [DS_ID_RE.match(h.strip()) for h in b[1]]
        ids = [m for m in ids if m]
        parts = doc_parts(registry, f"D{ids[0].group(1)}") if ids else None
        if parts and len(parts) > 1:
            if device is None:
                errors.append(f"CHECK FAIL: table {tno}: multi-device document; add the device line "
                              f"`Cihaz: <device> (belge ailesi: {'/'.join(parts)})` above the table "
                              f"(pdf_tables.py --part <device> prints it){RULE_HINT}")
            elif device.upper() not in [x.upper() for x in parts]:
                errors.append(f"CHECK FAIL: table {tno}: device line names '{device}', not a device of "
                              f"D{ids[0].group(1)} (parts: {', '.join(parts)}){RULE_HINT}")
        device = None
    return errors


def find_crop(name, dirs):
    for d in dirs:
        p = d / name
        if p.exists():
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("--out")
    ap.add_argument("--crops", nargs="*")
    ap.add_argument("--registry", help="doc_registry.json (default: toolbox/datasheet-lookup/doc_registry.json)")
    a = ap.parse_args()
    src = pathlib.Path(a.md)
    src = src if src.is_absolute() else ROOT / src
    out = pathlib.Path(a.out) if a.out else src.with_suffix(".pdf")
    out = out if out.is_absolute() else ROOT / out
    dirs = [ROOT / d for d in (a.crops or DEFAULT_CROPS)]
    blocks = parse(src.read_text(encoding="utf-8"))
    reg_path = pathlib.Path(a.registry) if a.registry else REGISTRY
    try:
        registry = json.loads(reg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        registry = {}
    errors = (check_datasheet_tables(blocks) + check_device_lines(blocks, registry) + check_ambiguous_marker(blocks)
              + check_non_parameter(blocks))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 2

    # pass 1: which crops, in order of first use
    order = []
    for b in blocks:
        if b[0] == "t":
            for r in b[2]:
                for n in CROP_RE.findall(" ".join(r)):
                    if n not in order:
                        order.append(n)
    # table pages are counted by a first build; crop page numbers = table pages + 1 + index
    def build(table_pages):
        story, page_of = [], {n: table_pages + 1 + k for k, n in enumerate(order)}
        uses, tno = {}, 0  # crop name -> [(row anchor, label)] for the "back to table" links
        title = next((b[2] for b in blocks if b[0] == "h"), src.stem)
        story.append(Paragraph(esc(title), S_TITLE))
        story.append(Paragraph(f"Generated from {esc(src.name)}; edit the md, regenerate the PDF. Crops: {len(order)}.", S_CAP))
        first_h = True
        for b in blocks:
            if b[0] == "h":
                if first_h:
                    first_h = False
                    continue
                story.append(Paragraph(md(b[2]), S_H2))
            elif b[0] == "p":
                story.append(Paragraph(md(b[1]), S_BODY))
                story.append(Spacer(1, 2))
            else:
                head, rows = b[1], b[2]
                tno += 1
                data = [[Paragraph(esc(h), S_HEAD) for h in head] + [Paragraph("Crop", S_HEAD)]]
                for ri, r in enumerate(rows, 1):
                    rid = f"row_{tno}_{ri}"
                    names = []
                    for n in CROP_RE.findall(" ".join(r)):
                        if n not in names:
                            names.append(n)
                    links = []
                    for n in names:
                        if find_crop(n, dirs):
                            links.append(f'<link href="#{anchor(n)}" color="#1d4ed8"><u>{esc(n)}</u></link> (p.{page_of[n]})')
                        else:
                            links.append(f"{esc(n)} (MISSING)")
                    for n in names:
                        uses.setdefault(n, []).append((rid, f"T{tno} r{ri}: {r[0][:50]}"))
                    cells = [Paragraph(md(c), S_CELL) for c in r]
                    if cells:
                        cells[0] = Paragraph(f'<a name="{rid}"/>' + md(r[0]), S_CELL)
                    data.append(cells + [Paragraph("<br/>".join(links) or "-", S_CELL)])
                t = Table(data, repeatRows=1)
                t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                                       ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94a3b8")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                       ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")])]))
                story.append(t)
                story.append(Spacer(1, 6))
        for k, n in enumerate(order):
            story.append(PageBreak())
            p = find_crop(n, dirs)
            use = uses.get(n, [])
            back = " &nbsp;|&nbsp; ".join(f'<link href="#{rid}" color="#1d4ed8"><u>{esc(lbl)}</u></link>'
                                         for rid, lbl in use[:12])
            if len(use) > 12:
                back += f" &nbsp;|&nbsp; (+{len(use) - 12} more rows)"
            head = [Paragraph(f'<a name="{anchor(n)}"/>{esc(n)}', S_H2),
                    Paragraph("&#8592; Tabloya dön: " + (back or "-"), S_BODY)]
            story.extend(head)
            if p is None:
                story.append(Paragraph(f"MISSING: {esc(n)} not found in {', '.join(str(d.relative_to(ROOT)) for d in dirs)}", S_MISS))
                continue
            from reportlab.lib.utils import ImageReader
            iw, ih = ImageReader(str(p)).getSize()
            cap = Paragraph(f"Source file: {esc(str(p.relative_to(ROOT)))}", S_CAP)
            # reserve the real height of heading, back links and caption (the link line wraps with many rows)
            used = sum(x.wrap(FRAME_W, FRAME_H)[1] + x.getSpaceBefore() + x.getSpaceAfter() for x in head + [cap]) + 12
            sc = min(FRAME_W / iw, (FRAME_H - used) / ih)
            story.append(Image(str(p), width=iw * sc, height=ih * sc))
            story.append(cap)
        return story

    def run(table_pages):
        doc = BaseDocTemplate(str(out), pagesize=PAGE, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
                              bottomMargin=MARGIN, invariant=1, title=src.stem)
        doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(MARGIN, MARGIN, FRAME_W, FRAME_H + 8 * mm, id="f")])])
        doc.build(build(table_pages))
        return doc.page

    # table page count: build once with a guess, then rebuild until stable (page numbers in links depend on it)
    guess = 1
    for _ in range(4):
        total = run(guess)
        tp = total - len(order)
        if tp == guess:
            break
        guess = tp
    missing = [n for n in order if find_crop(n, dirs) is None]
    print(f"OK {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: {total} pages, {len(order)} crops, {len(missing)} missing")
    for n in missing:
        print("MISSING crop:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())

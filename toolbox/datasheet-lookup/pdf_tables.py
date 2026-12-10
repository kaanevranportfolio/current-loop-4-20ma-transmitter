"""Parameter tables of one PDF page as rows with their column headers (PyMuPDF find_tables).

  pdf_tables.py <pdf> <page> [--table K] [--grep TEXT] [--md [--topic NAME]]

Lists the tables found on the page (index, size, first header cells). With --table K (or when the
page has exactly one real table) prints each row as `header=value; ...` (empty cells skipped), so
min/typ/max/unit/conditions stay attached to the value. --grep keeps only rows containing TEXT.
--md (off by default) prints the selected rows as a markdown datasheet value table instead:
`Parametre | Symbol | Condition | MIN | TYP | MAX | UNIT | D<nn> p. | Crop | Note`, one md row per printed
row, unprinted cell = `not found`, page = `PDF p.N`, Crop = `D<nn>_p<page>_<topic>.png` with --topic else `-`,
Note = the [MERGED CELL]/[AMBIGUOUS]/[single value under MIN only] flag. Nothing is guessed.
A value cell merged across the MIN/TYP/MAX columns is split by the x position of each number (header cell ranges), one md
row per printed line; the continuation lines (empty name) inherit the name (Note: [CONTINUATION ROW ...]); a number whose
column is not unique stays [AMBIGUOUS].
A package outline table (INCHES / MILLIMETERS, DIM without UNIT) prints [NON-PARAMETER TABLE ...] and no --md rows.
Multi-device documents (registry `parts`, T-027): --part <device> is required (refused without it or with a device that is not in
`parts`). Scope: a table whose caption (`Table 5. Electrical characteristics for LM217`) names only another device is skipped
(`Cihaz kapsamı: ...` line); one that names the device is used; a column group labelled with a device name keeps only the chosen
device's columns; a row that names another device is skipped; a table whose caption names no device gets rows marked
[DEVICE SCOPE UNKNOWN ...] (nothing is guessed). --md starts with `Cihaz: <device> (belge ailesi: A/B/C)`.
Output is capped at 60 lines. A row whose unit or column is in doubt is checked against the page
image (pdf_crop.py). Notes letters (a, b, ...) point to the footnotes under the table (read them
with pdf_search.py --page).
"""

SKILL_VERSION = "3.0.0"
import argparse
import pathlib
import re
import sys
import tempfile

import pymupdf

from _common import MAX_LINES, gate, make_scope, page_tag, report


def clean(c):
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def split_merged(head, cells):
    """Some tables put min/typ/max in one cell ('1.238 1.25 1.262'). Never guess silently:
    split three numbers (min, typ, max), flag two as ambiguous (typ may be missing)."""
    hl = [h.upper() for h in head]
    try:
        i_min = next(i for i, h in enumerate(hl) if h.startswith("MIN"))
        i_typ = next(i for i, h in enumerate(hl) if h.startswith("TYP"))
        i_max = next(i for i, h in enumerate(hl) if h.startswith("MAX"))
    except StopIteration:
        return cells, ""
    toks = cells[i_min].split()
    if len(toks) == 1 and not cells[i_typ] and not cells[i_max] and any(c.isdigit() for c in toks[0]):
        cells = list(cells)
        return cells, "  [single value under MIN only: column may be wrong if the table merges cells; verify in image]"
    if len(toks) >= 2 and not cells[i_typ] and not cells[i_max]:
        cells = list(cells)
        if len(toks) == 3:
            cells[i_min], cells[i_typ], cells[i_max] = toks
            return cells, "  [MERGED CELL split into min/typ/max: verify in image]"
        return cells, f"  [AMBIGUOUS: '{cells[i_min]}' is one cell holding {len(toks)} values; min/typ/max unknown: verify in image]"
    return cells, ""


UNIT_SHIFT_FLAG = "  [VALUE IN UNIT COLUMN: shifted? verify on crop]"


def unit_shift(head, cells):
    """Flag a row whose UNIT cell starts with a number ('2 A'): the extractor most likely shifted the value into the
    UNIT column. Only flagged, cells are never moved. Bare units ('A', 'µA', '%', 'mV/°C') are not flagged."""
    i_unit = next((i for i, h in enumerate(head) if h.upper().startswith("UNIT")), None)
    if i_unit is not None and i_unit < len(cells) and re.match(r"^[-+±]?\s*\d", cells[i_unit]):
        return UNIT_SHIFT_FLAG
    return ""


SPLIT_FLAG = "  [SPLIT BY X POSITION: verify in image]"
CONT_FLAG = "  [CONTINUATION ROW: name inherited from previous row; verify on crop]"


def value_spans(head, tab):
    """x range of the MIN/TYP/MAX header cells (header row cell boxes) -> {'MIN': (x0, x1), ...} or None."""
    hc = tab.rows[0].cells
    spans = {}
    for key in ("MIN", "TYP", "MAX"):
        i = next((i for i, h in enumerate(head) if h.upper().startswith(key)), None)
        if i is None or i >= len(hc) or hc[i] is None:
            return None
        spans[key] = (hc[i][0], hc[i][2])
    return spans


def geometry_lines(pg, tab, i, head, cells, spans):
    """A value cell that the table builder merged across several MIN/TYP/MAX columns (and/or several printed lines):
    place every number by its OWN x position (word centre inside the header cell's x range of MIN, TYP or MAX) and
    group the numbers into printed lines by y. Returns [{'MIN': v, 'TYP': v, 'MAX': v}, ...] (one dict per printed
    line, top to bottom) or None when anything is unclear (word not inside exactly one column, two numbers in one
    column of one line, words differ from the cell text): the caller then keeps the old behaviour and flags."""
    i_min = next((k for k, h in enumerate(head) if h.upper().startswith("MIN")), None)
    rc = tab.rows[i].cells
    if i_min is None or i_min >= len(rc) or rc[i_min] is None:
        return None
    cb = rc[i_min]
    if not (cb[0] <= spans["MIN"][0] + 1 and cb[2] >= spans["MAX"][1] - 1):      # cell must span MIN..MAX
        return None
    want = cells[i_min].split()
    if len(want) < 2:
        return None
    words = [w for w in pg.get_text("words")
             if cb[0] - 1 <= (w[0] + w[2]) / 2 <= cb[2] + 1 and cb[1] - 1 <= (w[1] + w[3]) / 2 <= cb[3] + 1]
    if sorted(w[4] for w in words) != sorted(want):
        return None
    lines = []
    for w in sorted(words, key=lambda w: (w[1], w[0])):
        if lines and abs((w[1] + w[3]) / 2 - lines[-1][0]) <= 4.5:
            lines[-1][1].append(w)
        else:
            lines.append([(w[1] + w[3]) / 2, [w]])
    out = []
    for _, ws in lines:
        row = {}
        for w in ws:
            cx = (w[0] + w[2]) / 2
            hit = [k for k, (x0, x1) in spans.items() if x0 - 1 <= cx <= x1 + 1]
            if len(hit) != 1 or hit[0] in row:
                return None
            row[hit[0]] = w[4]
        out.append(row)
    return out


def continuation_rows(tab, ex, i, n):
    """The n rows right after row i that are printed inside its y range with an empty name cell and only one filled
    cell (the row-span continuation lines of the same parameter). Returns their indexes or None."""
    top, bot = tab.rows[i].bbox[1], tab.rows[i].bbox[3]
    idx = []
    for j in range(i + 1, len(ex)):
        b = tab.rows[j].bbox
        if len(idx) == n or not (b[1] >= top - 1 and b[3] <= bot + 1):
            break
        if clean(ex[j][0]) or sum(1 for c in ex[j] if clean(c)) != 1:
            return None
        idx.append(j)
    return idx if len(idx) == n else None


def around(pg, bb):
    """Text just above the table (table-wide conditions) and footnotes below it (a. b. ...)."""
    above, notes = [], []
    for b in pg.get_text("blocks"):
        x0, y0, x1, y1, txt = b[:5]
        t = clean(txt)
        if not t:
            continue
        if y1 <= bb[1] + 1 and y0 >= bb[1] - 70 and "Page " not in t and "Revision" not in t:
            above.append(t)
        elif y0 >= bb[3] - 1 and y0 <= bb[3] + 90 and re.match(r"^[a-z]\. ", t):
            notes.append(t)
    out = [f"above table (conditions?): {t}" for t in above[-2:]]
    out += [f"footnote: {t}" for t in notes]
    return out


COND_RE = re.compile(r"=|unless otherwise|\bover\b", re.I)
TITLE_RE = re.compile(r"^\d+(\.\d+)*\s+\S")


def md_context(ctx):
    """md lines above the table from the text printed above it (T-024): `Tablo: <section title>` (a numbered heading such
    as '6.2 ESD Ratings' is the table's name, not a condition) and `Tablo geneli koşul: <real common condition>`
    (a text with '=' / 'unless otherwise' / 'over', e.g. 'unless otherwise specified, TJ = 25°C'); none printed =
    `not found`. Other texts (page header, '(continued)') are dropped."""
    above = [c.split(": ", 1)[1] for c in ctx if c.startswith("above table")]
    conds = [t for t in above if COND_RE.search(t)]
    names = [t for t in above if TITLE_RE.match(t) and not COND_RE.search(t)]
    out = [f"Tablo: {names[-1]}"] if names else []
    return out + [f"Tablo geneli koşul: {conds[-1] if conds else 'not found'}", ""]


MD_HEAD = ["Parametre", "Symbol", "Condition", "MIN", "TYP", "MAX", "UNIT", "{doc} p.", "Crop", "Note"]


def md_cell(c):
    return (c or "not found").replace("|", "\\|")


def md_row(head, cells, flag, doc_id, page, topic):
    """One printed row -> one md row (cells in MD_HEAD order). Unprinted cell = 'not found'. flag may hold several markers."""
    hl = [h.upper() for h in head]
    find = lambda pred: next((i for i, h in enumerate(hl) if pred(h)), None)
    idx = [find(lambda h: h.startswith("PARAM")),
           find(lambda h: h.startswith("SYMBOL") or h == ""),  # TI tables: symbol column has no header
           find(lambda h: "CONDITION" in h),
           find(lambda h: h.startswith("MIN")), find(lambda h: h.startswith("TYP")),
           find(lambda h: h.startswith("MAX")), find(lambda h: h.startswith("UNIT"))]
    vals = [cells[i] if i is not None and i < len(cells) else "" for i in idx]
    crop = f"{doc_id}_p{page}_{topic}.png" if topic else "-"
    return [md_cell(v) for v in vals] + [f"PDF p.{page}", crop, re.sub(r"\s{2,}", " ", flag).strip().replace("|", "\\|")]


# ---------------------------------------------------------------------------------------------------------------------
# Coordinate reader (T-018). Primary path: columns come from the header words (MIN/TYP/MAX/VALUE/UNIT x ranges) and the
# full-height vertical rules, printed lines from the y of the words, logical rows from the full-width horizontal rules.
# find_tables (legacy path above) is only the fallback when the page has no header line. Nothing is placed by guessing:
# a word that cannot be put into exactly one column, or a text line that cannot be tied to one value line, is flagged.
# ---------------------------------------------------------------------------------------------------------------------
DASHES = set("-−–—‒―")
VALKEY = {"MIN": "MIN", "MINIMUM": "MIN", "TYP": "TYP", "TYPICAL": "TYP", "MAX": "MAX", "MAXIMUM": "MAX",
          "VALUE": "VALUE", "VALUES": "VALUE", "UNIT": "UNIT", "UNITS": "UNIT"}
VALUE_KINDS = ("MIN", "TYP", "MAX", "VALUE")
NUMERIC_KINDS = VALUE_KINDS + ("UNIT", "FIGURE")
# Control codes that the PDF font maps to no Unicode (words() drops them). Keyed by (font name without subset prefix,
# code); each entry was checked against the page image (onsemi LM317 D03 p.2: u in uA/uF, theta in thetaJA, Delta in
# DeltaIAdj). A code that is not listed stays a BAD GLYPH (flagged), never a guess.
GLYPHS = {("IntDutch801G-Roman", 2): "μ", ("IntDutch801G-Roman", 3): "θ", ("IntDutch801G-Roman", 4): "Δ"}
NOTE_RE = re.compile(r"\(\s*(Note\s*\d+)\s*\)", re.I)
BAD_RE = re.compile(r"\x00([0-9a-f]{2})")


def is_dash(t):
    return bool(t) and all(c in DASHES for c in t)


def page_words(pg):
    """[x0, y0, x1, y1, text] per word. Control characters that get_text('words') drops (font without ToUnicode) are put
    back from rawdict: mapped through GLYPHS, otherwise kept as \\x00<hex> (BAD GLYPH)."""
    ws = [list(w[:5]) for w in pg.get_text("words")]
    for b in pg.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                base = re.sub(r"^[A-Z]{6}\+", "", sp["font"])
                for ch in sp["chars"]:
                    o = ord(ch["c"])
                    if o >= 32 or ch["c"] in "\t\n\r":
                        continue
                    x0, y0, x1, y1 = ch["bbox"]
                    g = GLYPHS.get((base, o), f"\x00{o:02x}")
                    yc = (y0 + y1) / 2
                    best = None
                    for w in ws:
                        if not w[1] - 1 <= yc <= w[3] + 1:
                            continue
                        if -0.5 <= w[0] - x1 <= 2.0:
                            best = (w, True)
                            break
                        if -0.5 <= x0 - w[2] <= 2.0 and best is None:
                            best = (w, False)
                    if best is None:
                        ws.append([x0, y0, x1, y1, g])
                    elif best[1]:
                        best[0][0], best[0][4] = x0, g + best[0][4]
                    else:
                        best[0][2], best[0][4] = x1, best[0][4] + g
    return ws


def line_groups(ws, tol):
    """Words -> printed lines (list of word lists, top to bottom, each sorted by x); words join a line when their
    y centre is within tol of the line's running centre (subscripts sit a few points off the baseline)."""
    groups = []
    for w in sorted(ws, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        yc = (w[1] + w[3]) / 2
        if groups and abs(yc - groups[-1][0]) <= tol:
            g = groups[-1]
            g[1].append(w)
            g[0] = sum((x[1] + x[3]) / 2 for x in g[1]) / len(g[1])
        else:
            groups.append([yc, [w]])
    return [sorted(g[1], key=lambda w: w[0]) for g in groups]


FOOT_RE = re.compile(r"^\(\w{1,2}\)$")


def join_words(ws):
    """Reading order text of words (line by line, x order); a gap under 1 pt (subscript, no space) joins without space.
    A line holding only footnote markers '(5)' is a superscript printed above its word: it joins the nearest line.
    A line that ends in a hyphen right after a letter or digit ('JESD22-') continues without space."""
    lines = [list(ln) for ln in line_groups(ws, 3.5)]
    yc = lambda ln: sum((w[1] + w[3]) / 2 for w in ln) / len(ln)
    k = 0
    while k < len(lines):
        if len(lines) > 1 and all(FOOT_RE.match(w[4]) for w in lines[k]):
            j = min((j for j in (k - 1, k + 1) if 0 <= j < len(lines)), key=lambda j: abs(yc(lines[j]) - yc(lines[k])))
            lines[j] = sorted(lines[j] + lines[k], key=lambda w: w[0])
            del lines[k]
            k = max(k - 1, 0)
            continue
        k += 1
    out = ""
    for ln in lines:
        s = ""
        for i, w in enumerate(ln):
            s += (" " if i and w[0] - ln[i - 1][2] >= 1.0 else "") + w[4]
        if out and len(out) > 1 and out.endswith("-") and out[-2].isalnum() and s[:1].isalnum():
            out += s
        else:
            out += (" " if out else "") + s
    return out.strip()


def rule_segments(pg):
    """Merged horizontal ((x0, x1, y)) and vertical ((x, y0, y1)) rules of the page: lines, thin filled rectangles and the
    edges of stroked rectangles, collinear pieces joined."""
    H, V = [], []
    for s in pg.get_drawings():
        stroked = "s" in (s.get("type") or "")
        for it in s["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 0.6:
                    H.append((min(a.x, b.x), max(a.x, b.x), (a.y + b.y) / 2))
                elif abs(a.x - b.x) < 0.6:
                    V.append(((a.x + b.x) / 2, min(a.y, b.y), max(a.y, b.y)))
            elif it[0] == "re":
                r = it[1]
                if r.height <= 1.5 and r.width > 3:
                    H.append((r.x0, r.x1, (r.y0 + r.y1) / 2))
                elif r.width <= 1.5 and r.height > 3:
                    V.append(((r.x0 + r.x1) / 2, r.y0, r.y1))
                elif stroked and r.width > 3 and r.height > 3:
                    H += [(r.x0, r.x1, r.y0), (r.x0, r.x1, r.y1)]
                    V += [(r.x0, r.y0, r.y1), (r.x1, r.y0, r.y1)]

    def merge(items):
        out = []
        for c, a, b in sorted(items, key=lambda t: (round(t[0] / 0.7), t[1])):
            if out and abs(out[-1][0] - c) <= 0.7 and a <= out[-1][2] + 1.5:
                out[-1][2] = max(out[-1][2], b)
            else:
                out.append([c, a, b])
        return out

    h = [(a, b, c) for c, a, b in merge([(y, x0, x1) for x0, x1, y in H])]
    v = [(c, a, b) for c, a, b in merge(V)]
    return h, v


def key_of(t):
    u = re.sub(r"\(\w{1,2}\)$", "", t.upper()).strip(".:,")
    return VALKEY.get(u)


def find_headers(ws, H=()):
    """Header lines: a printed line holding at least two of MIN/TYP/MAX/VALUE/UNIT (one of them not UNIT). -> list of
    dicts {y0, y1, labels:[{kind, text, x0, x1}]} top to bottom."""
    heads = []
    for ln in line_groups(ws, 3.5):
        ks = [key_of(w[4]) for w in ln]
        got = [k for k in ks if k]
        if len({k for k in got if k in ("MIN", "TYP", "MAX")}) >= 2 or ("VALUE" in got and "UNIT" in got):
            labels, cur = [], None
            for w, k in zip(ln, ks):
                if k:
                    labels.append({"kind": k, "text": w[4], "x0": w[0], "x1": w[2]})
                    cur = None
                elif cur is not None and w[0] - cur["x1"] <= 6:
                    cur["text"] += " " + w[4]
                    cur["x1"] = w[2]
                else:
                    cur = {"kind": "", "text": w[4], "x0": w[0], "x1": w[2]}
                    labels.append(cur)
            for lb in labels:
                if not lb["kind"]:
                    u = lb["text"].upper()
                    lb["kind"] = ("SYMBOL" if u.startswith("SYMBOL") else "FIGURE" if u.startswith(("FIG", "NOTE"))
                                  else "COND" if ("COND" in u or u.startswith("TEST")) else "NAME")
            heads.append({"y0": min(w[1] for w in ln), "y1": max(w[3] for w in ln), "labels": labels})
    heads += split_value_headers(ws, H, heads)
    for hd in heads:
        group_labels(ws, H, hd)
    return sorted(heads, key=lambda h: h["y0"])


def merge_words(ln, gap=6):
    """Words of one printed line -> labels [{text, x0, x1}]: words closer than gap pt form one label."""
    out = []
    for w in ln:
        if out and w[0] - out[-1]["x1"] <= gap:
            out[-1]["text"] += " " + w[4]
            out[-1]["x1"] = w[2]
        else:
            out.append({"text": w[4], "x0": w[0], "x1": w[2]})
    return out


def amb_header(lb, name):
    msg = f"[AMBIGUOUS: header '{name}' spans columns unclearly]"
    if msg not in lb["amb"]:
        lb["amb"].append(msg)


def group_labels(ws, H, hd):
    """Header tree, horizontal branching (T-023). Labels printed ABOVE the leaf header line (MIN/TYP/MAX/VALUE/UNIT) inside
    the table (between the full-width rule on top of the table and the leaf line) are group labels. A label's x range is
    its width, widened to the rule right under it (a rule shared by several labels is cut at the middle of the gaps between them). Going up level by level, a
    label becomes the parent of a unit (leaf or already grouped leaves) when it covers MORE THAN 75 % of the unit's leaf
    centres; a label that covers less, only touches a leaf, or whose unit is claimed by a second label marks the touched
    leaves [AMBIGUOUS: header '...' spans columns unclearly] (lb['amb']). When some label of a level covers a MIN/TYP/MAX/
    VALUE leaf, every such leaf must be covered at that level too. Result on the leaf labels: lb['path'] = labels from
    outside in ending with the leaf (flat header: no change but an empty lb['amb'])."""
    lv = [lb for lb in hd["labels"] if lb["kind"] in VALUE_KINDS + ("UNIT",)]
    for lb in lv:
        lb.setdefault("path", [lb["text"]])
        lb["amb"] = []
    if len(lv) < 2:
        return
    ax0, ax1 = min(lb["x0"] for lb in hd["labels"]), max(lb["x1"] for lb in hd["labels"])
    full = lambda x0, x1: x0 <= ax0 + 1 and x1 >= ax1 - 1
    tops = [y for x0, x1, y in H if full(x0, x1) and 0.5 < hd["y0"] - y <= 70]
    if not tops:
        return
    R = max(tops)
    lo, hi = min(lb["x0"] for lb in lv), max(lb["x1"] for lb in lv)
    cand = [w for w in ws if w[1] >= R - 0.5 and w[3] <= hd["y0"] + 1 and lo - 2 <= (w[0] + w[2]) / 2 <= hi + 2]
    if not cand:
        return
    lines = line_groups(cand, 3.5)
    top = min(w[1] for ln in lines for w in ln)
    if top - R > 12:                                  # text floating below the table top is not part of the header
        return
    cx = [(lb["x0"] + lb["x1"]) / 2 for lb in lv]
    units, used = [[i] for i in range(len(lv))], False
    for ln in reversed(lines):                        # bottom level first
        labs = merge_words(ln)
        bot = max(w[3] for w in ln)
        rs = [(x0, x1) for x0, x1, y in H if bot - 1 <= y <= bot + 10 and not full(x0, x1)]
        for L in labs:
            L["a"], L["b"] = L["x0"], L["x1"]
            near = [r for r in rs if overlap(r[0], r[1], L["x0"], L["x1"]) > 0]
            if near:
                r = min(near, key=lambda r: abs((r[0] + r[1]) / 2 - (L["x0"] + L["x1"]) / 2))
                sh = [M for M in labs if overlap(r[0], r[1], M["x0"], M["x1"]) > 0]    # labels sharing this rule
                k = sh.index(L)
                L["a"] = min(L["x0"], r[0]) if k == 0 else (sh[k - 1]["x1"] + L["x0"]) / 2
                L["b"] = max(L["x1"], r[1]) if k == len(sh) - 1 else (L["x1"] + sh[k + 1]["x0"]) / 2
        claims, touched = {}, False
        for L in labs:
            for ui, U in enumerate(units):
                inside = [i for i in U if L["a"] <= cx[i] <= L["b"]]
                touch = [i for i in U if overlap(lv[i]["x0"], lv[i]["x1"], L["a"], L["b"]) > 0.5]
                if not inside and not touch:
                    continue
                touched = True
                if len(inside) / len(U) > 0.75:
                    claims.setdefault(ui, []).append(L)
                    for i in U:
                        if i not in inside:
                            amb_header(lv[i], L["text"])
                else:
                    for i in U:
                        amb_header(lv[i], L["text"])
        if not touched:
            continue
        used = True
        bylab, nxt = {}, []
        for ui, U in enumerate(units):
            ls = claims.get(ui, [])
            if len(ls) == 1:
                bylab.setdefault(id(ls[0]), (ls[0], []))[1].extend(U)
                continue
            for L in ls:                              # two labels of one level claim the same columns
                for i in U:
                    amb_header(lv[i], L["text"])
            if not ls:
                for i in U:
                    if lv[i]["kind"] in VALUE_KINDS and claims:
                        amb_header(lv[i], lv[i]["text"])
            nxt.append(U)
        for L, idx in bylab.values():
            for i in idx:
                lv[i]["path"] = [L["text"]] + lv[i]["path"]
            nxt.append(sorted(idx))
        units = nxt
    if used:
        hd["y0"] = min(hd["y0"], top)


def split_value_headers(ws, H, heads):
    """Header whose VALUE and UNIT are printed on different lines (TI ESD table: VALUE over two sub-columns 'Legacy
    Chip' / 'New Chip', UNIT centred beside them). A line with VALUE and no UNIT is such a header when a UNIT word sits
    to its right within 45 pt below and a horizontal rule under it spans VALUE..UNIT. The words between are the
    sub-column labels (kind VALUE, text = label); without them VALUE itself is the label."""
    out = []
    taken = [(h["y0"], h["y1"]) for h in heads]
    for ln in line_groups(ws, 3.5):
        vw = [w for w in ln if key_of(w[4]) == "VALUE"]
        if len(ln) != 1 or len(vw) != 1:                 # VALUE alone on its line (not 'typical values are ...')
            continue
        v = vw[0]
        y0, y1 = min(w[1] for w in ln), max(w[3] for w in ln)
        if any(a - 1 <= y0 <= b + 1 for a, b in taken):
            continue
        us = [w for w in ws if key_of(w[4]) == "UNIT" and w[0] >= v[2] and y0 < w[1] < y0 + 45]
        if not us:
            continue
        u = min(us, key=lambda w: w[1])
        cand = [y for x0, x1, y in H if y > max(u[3], y1) - 1 and x0 <= v[0] + 1 and x1 >= u[2] - 1]
        if not cand:
            continue
        bot = min(cand)
        band = [w for w in ws if w[1] >= y0 - 1 and w[3] <= bot + 0.5 and w is not v and w is not u
                and v[0] - 40 <= (w[0] + w[2]) / 2 < u[0] - 1]
        cols = []
        for w in sorted(band, key=lambda w: w[0]):
            if cols and w[0] - cols[-1]["x1"] <= 6:
                cols[-1]["ws"].append(w)
                cols[-1]["x1"] = max(cols[-1]["x1"], w[2])
            else:
                cols.append({"ws": [w], "x0": w[0], "x1": w[2]})
        labels = [{"kind": "VALUE", "text": " ".join(x[4] for x in sorted(c["ws"], key=lambda w: (w[1], w[0]))),
                   "x0": c["x0"], "x1": c["x1"]} for c in cols] or [{"kind": "VALUE", "text": v[4], "x0": v[0], "x1": v[2]}]
        if cols:                                          # VALUE is the parent of the sub-column labels (header tree)
            for lb in labels:
                lb["path"] = [v[4], lb["text"]]
        labels.append({"kind": "UNIT", "text": u[4], "x0": u[0], "x1": u[2]})
        out.append({"y0": v[1], "y1": max([u[3]] + [w[3] for w in band]), "labels": labels})
    return out


def coverage(segs, lo, hi):
    """Length of [lo, hi] covered by the (a, b) intervals."""
    tot, cur = 0.0, lo
    for a, b in sorted(segs):
        a, b = max(a, cur), min(b, hi)
        if b > a:
            tot += b - a
            cur = b
    return tot


def build_bands(labels, colrules, body):
    """Column bands [(kind, text, left, right)] left to right. Boundary between two header labels: a full-height rule
    between their centres (nearest to the middle), else for two value-like columns the middle of the centres, else the
    widest word-free gap. A leftmost unlabelled region with words is the (header-less) SYMBOL column."""
    cx = [(lb["x0"] + lb["x1"]) / 2 for lb in labels]
    cuts = []
    for i in range(len(labels) - 1):
        a, b = labels[i], labels[i + 1]
        mid = (cx[i] + cx[i + 1]) / 2
        cand = [r for r in colrules if cx[i] < r < cx[i + 1]]
        if cand:
            cuts.append(min(cand, key=lambda r: abs(r - (a["x1"] + b["x0"]) / 2)))
        elif a["kind"] in NUMERIC_KINDS and b["kind"] in NUMERIC_KINDS:
            cuts.append(mid)
        else:
            lo, hi = a["x1"], b["x0"]
            gaps, x = [], lo
            for w in sorted((w for w in body if w[2] > lo and w[0] < hi), key=lambda w: w[0]):
                if w[0] > x:
                    gaps.append((w[0] - x, (x + w[0]) / 2))
                x = max(x, w[2])
            if hi > x:
                gaps.append((hi - x, (x + hi) / 2))
            cuts.append(max(gaps)[1] if gaps else mid)
    first = labels[0]
    left = [r for r in colrules if r <= first["x0"] + 0.5]
    b0 = max(left) if left else -1e9
    bands = left_bands(left, b0, body, labels)
    edges = [b0] + cuts + [1e9]
    for i, lb in enumerate(labels):
        bands.append((lb["kind"], lb["text"], edges[i], edges[i + 1]))
    return bands


def left_bands(left, b0, body, labels):
    """Bands of the unlabelled region left of the first header label. The full-height rules inside it cut it into
    regions. All regions holding words and 2 or 3 of them: by text length (a symbol column is short, names longer, conditions
    longest) SYMBOL | NAME [| COND], left to right; one region: SYMBOL, or NAME when every line is a multi-word phrase
    (a name column without header). Anything else stays one SYMBOL band. A NAME band made here has text '' (no
    printed label: its comma is not a name/condition separator)."""
    wl = [w for w in body if (w[0] + w[2]) / 2 < b0]
    if not left or not wl:
        return []
    if any(lb["kind"] not in NUMERIC_KINDS for lb in labels):     # printed text-column labels: keep the old reading
        return [("SYMBOL", "SYMBOL", -1e9, b0)]
    lr = sorted(left)
    regs = list(zip([-1e9] + lr[:-1], lr))
    ne = [(a, b, [w for w in wl if a <= (w[0] + w[2]) / 2 < b]) for a, b in regs]
    ne = [r for r in ne if r[2]]                      # regions with words (the table's own edge rule leaves one empty)
    edges = [-1e9] + [r[1] for r in ne[:-1]] + [b0]

    def avg(ws):
        t = [len(join_words(g)) for g in line_groups(ws, 3.5)]
        return sum(t) / len(t)

    if len(ne) in (2, 3):
        m = [avg(r[2]) for r in ne]
        if (all(a < b for a, b in zip(m, m[1:])) and m[0] <= 8
                and max(len(join_words(g)) for g in line_groups(ne[0][2], 3.5)) <= 12):
            kinds = [("SYMBOL", "SYMBOL"), ("NAME", ""), ("COND", "")][:len(ne)]
            return [(k, t, edges[i], edges[i + 1]) for i, (k, t) in enumerate(kinds)]
    if len(ne) == 1:
        texts = [join_words(g) for g in line_groups(wl, 3.5)]
        if len(texts) > 1 and all(" " in t for t in texts) and sum(map(len, texts)) / len(texts) >= 12:
            return [("NAME", "", -1e9, b0)]
    return [("SYMBOL", "SYMBOL", -1e9, b0)]


def parse_page(pg):
    """All tables of the page as dicts {labels, bands, bbox, rows, debug}; [] when no header line is found."""
    ws = page_words(pg)
    H, V = rule_segments(pg)
    heads = find_headers(ws, H)
    if not heads:
        return []
    tables = []
    for hi, hd in enumerate(heads):
        nxt = heads[hi + 1]["y0"] - 1 if hi + 1 < len(heads) else pg.rect.y1
        labels = hd["labels"]
        xl, xr = labels[0]["x0"], labels[-1]["x1"]
        hrs = sorted(y for x0, x1, y in H if x0 <= xl + 1 and x1 >= xr - 1 and hd["y1"] - 2 <= y < nxt)
        top_rule = max([y for x0, x1, y in H if x0 <= xl + 1 and x1 >= xr - 1 and hd["y0"] - 8 <= y <= hd["y0"] + 1] or [hd["y0"] - 1])
        # chain of row separators below the header (stops at a gap > 150 pt: the rest is text under the table)
        chain = []
        for y in hrs:
            if not chain or y - chain[-1] <= 150:
                chain.append(y)
            else:
                break
        # a row block only belongs to the table while vertical rules run through it (text under the table has none)
        vin = [(x, a, b) for x, a, b in V if xl - 400 <= x <= xr + 60]
        if len(chain) >= 2 and len(vin) >= 2:
            ok = [chain[0]]
            for lo, hi in zip(chain, chain[1:]):
                if not any(coverage([(a, b) for xx, a, b in vin if abs(xx - x) <= 0.7], lo, hi) >= 0.7 * (hi - lo)
                           for x in {round(x, 1) for x, _, _ in vin}):
                    break
                ok.append(hi)
            chain = ok
        ruled = len(chain) >= 2
        words = [w for w in ws if w[1] >= hd["y1"] - 1 and w[3] <= nxt + 1]
        if ruled:
            end = chain[-1]
            words = [w for w in words if w[1] >= chain[0] - 1 and w[3] <= end + 1]
        else:
            lns = line_groups(words, 3.5)
            keep, last = [], hd["y1"]
            for ln in lns:
                if keep and min(w[1] for w in ln) - last > 30:
                    break
                keep += ln
                last = max(w[3] for w in ln)
            words, end = keep, last
        body_h = max(end - (chain[0] if ruled else hd["y1"]), 1)
        colrules = sorted(x for x, y0, y1 in V if coverage([(a, b) for xx, a, b in V if abs(xx - x) <= 0.7],
                                                         chain[0] if ruled else hd["y1"], end) >= 0.85 * body_h
                          and xl - 400 <= x <= xr + 60) if ruled else []
        colrules = sorted(set(round(x, 1) for x in colrules))
        bands = build_bands(labels, colrules, words)
        colkeys, valcols, hflags = column_keys(labels, len(bands) - len(labels))
        # blocks: logical rows between full-width rules (ruled) or by name-column starts (unruled)
        if ruled:
            blocks = [[w for w in words if lo - 0.5 <= (w[1] + w[3]) / 2 < hi + 0.5] for lo, hi in zip(chain, chain[1:])]
            spans = list(zip(chain, chain[1:]))
        else:
            blocks, spans = unruled_blocks(words, bands)
        partial = [(x, y0, y1) for x, y0, y1 in V if all(abs(x - c) > 0.8 for c in colrules) and xl - 400 <= x <= xr]
        rows, dbg = [], []
        section = ""
        kinds = [b[0] for b in bands]
        for (lo, hi), bw in zip(spans, blocks):
            if not bw:
                continue
            nested = any(y1 > lo + 2 and y0 < hi - 2 and
                         any(b[0] in ("NAME", "COND", "SYMBOL", "OTHER") and b[2] + 2 < x < b[3] - 2 for b in bands)
                         for x, y0, y1 in partial)
            inner = ruled and any(lo + 2 < y < hi - 2 and x1 > xl - 400 and x0 < xr + 60 for x0, x1, y in H)
            got = parse_block(bw, bands, nested, section, dbg, H, V, (lo, hi), grid=inner or nested,
                              colkeys=colkeys, hflags=hflags)
            if got is None:
                continue
            if isinstance(got, str):
                section = got
                continue
            rows += got
        bb = (min(b[2] for b in bands[:1]) if bands[0][2] > -1e8 else xl, top_rule, xr, end)
        tables.append({"labels": labels, "bands": bands, "bbox": (xl - 1, top_rule, xr + 1, end), "rows": rows,
                       "debug": dbg, "chain": chain, "colrules": colrules, "kinds": kinds,
                       "has_mtm": any(k in ("MIN", "TYP", "MAX") for k in kinds),
                       "grouped": any(g for _, _, g in valcols), "valcols": valcols,
                       "dimension": is_dimension_table(labels)})
    return tables


DIM_FLAG = "[NON-PARAMETER TABLE: dimensions; not a datasheet value table]"
DIM_WORDS = {"INCHES", "MILLIMETERS"}


def is_dimension_table(labels):
    """Package outline table (T-024): a header group or label INCHES / MILLIMETERS, or a DIM column with no UNIT column.
    Its values are lengths of a drawing, not parameter values: it is printed with DIM_FLAG and gives no --md rows."""
    segs = {sg.upper() for lb in labels for sg in (lb.get("path") or [lb["text"]])} | {lb["text"].upper() for lb in labels}
    return bool(segs & DIM_WORDS) or ("DIM" in segs and not any(lb["kind"] == "UNIT" for lb in labels))


def column_keys(labels, off):
    """Header tree -> value column keys (T-023). Returns ({band index: key}, [(key, column name, group)] left to right,
    header flags). The role (MIN/TYP/MAX/VALUE) is the first path segment that is one; the other segments are the group.
    key = role, or 'role:group' when there is a group; column name = path from outside in with the role written in
    capitals ('Legacy chip / MIN', 'VALUE / Legacy Chip'); a flat header gives the plain role name. The same role+group
    twice (a repeated MIN TYP MAX with no group label found) keeps both columns apart ('#2') and flags the header."""
    colkeys, cols, flags, seen = {}, [], [], {}
    for j, lb in enumerate(labels):
        for m in lb.get("amb", []):
            if m not in flags:
                flags.append(m)
        if lb["kind"] not in VALUE_KINDS:
            continue
        segs = list(lb.get("path") or [lb["text"]])
        r = next((i for i, sg in enumerate(segs) if key_of(sg)), None)
        if len(segs) == 1:
            group, name = "", lb["kind"]
        elif r is None:                                   # no segment is a role word: keep the printed path
            group, name = " / ".join(segs), " / ".join(segs)
        else:
            group = " / ".join(segs[:r] + segs[r + 1:])
            name = " / ".join(segs[:r] + [lb["kind"]] + segs[r + 1:])
        n = seen[(lb["kind"], group)] = seen.get((lb["kind"], group), 0) + 1
        if n > 1:
            group += f"#{n}"
            name += f" #{n}"
            m = f"[AMBIGUOUS: header '{lb['text']}' repeated without a group label; columns unclear]"
            if m not in flags:
                flags.append(m)
        key = lb["kind"] + (f":{group}" if group else "")
        colkeys[j + off] = key
        cols.append((key, name, group))
    units = [lb for lb in labels if lb["kind"] == "UNIT"]
    if len(units) > 1 and any(g for _, _, g in cols):
        flags.append("[AMBIGUOUS: several UNIT columns in a grouped header; verify on crop]")
    return colkeys, cols, flags


def unruled_blocks(words, bands):
    """No row rules: a new logical row starts at a name-column line that begins at the left margin of that column."""
    name = next((b for b in bands if b[0] in ("NAME", "SYMBOL")), None)
    lns = line_groups(words, 3.5)
    if name is None or not lns:
        return [words] if words else [], [(0, 1e9)] if words else []
    left = min(w[0] for w in words if name[2] <= (w[0] + w[2]) / 2 < name[3]) if any(
        name[2] <= (w[0] + w[2]) / 2 < name[3] for w in words) else None
    blocks, spans = [], []
    for ln in lns:
        y0, y1 = min(w[1] for w in ln), max(w[3] for w in ln)
        starts = left is not None and any(name[2] <= (w[0] + w[2]) / 2 < name[3] and w[0] <= left + 3 for w in ln)
        if starts or not blocks:
            blocks.append(list(ln))
            spans.append([y0, y1])
        else:
            blocks[-1] += ln
            spans[-1][1] = y1
    return blocks, [(a - 0.1, b + 0.1) for a, b in spans]


def split_name_cond(text):
    """'Load Regulation (Note 3), TA = +25 C, ...' -> ('Load Regulation (Note 3)', 'TA = +25 C, ...'): first comma outside
    parentheses; no comma = the whole text is the name."""
    depth = 0
    for i, c in enumerate(text):
        depth += c == "("
        depth -= c == ")"
        if c == "," and depth <= 0:
            return text[:i].strip(), text[i + 1:].strip()
    return text.strip(), ""


def overlap(a0, a1, b0, b1):
    return min(a1, b1) - max(a0, b0)


CELL_TOL = 1.5


class Node:
    """One node of the tree of a logical row (T-021). Level 0 is the row's name; below it come the condition cells
    (ruled cells of the condition column, or indented header lines when nothing is ruled), nested by the y range they
    cover; the leaves (k = value line index) are the printed value lines. text is what the node prints, y_top/y_bottom
    the range it covers."""

    def __init__(self, level, text, y_top, y_bottom, x0=0.0, k=None):
        self.level, self.text, self.y_top, self.y_bottom, self.x0, self.k = level, text, y_top, y_bottom, x0, k
        self.children = []


def tree_lines(root):
    """Indented text of a tree (one line per node, children by y then x), for --debug-grid."""
    out = []

    def rec(n, d):
        lab = f"value line {n.k + 1}: {n.text}" if n.k is not None else n.text
        out.append("  " * d + f"{lab}  [y {n.y_top:.1f}-{n.y_bottom:.1f}]")
        for c in sorted(n.children, key=lambda c: (c.y_top, c.x0)):
            rec(c, d + 1)

    rec(root, 0)
    return out


def grid_cells(words, H, V, left, right, tol=CELL_TOL):
    """Words -> ruled cells. The cell of a word is the box around its centre bounded by the nearest horizontal rule
    above and below (that spans the centre) and the nearest vertical rule to the left and right (that spans the
    centre's y), clipped to [left, right]. Words in the same box form one cell: [{x0, x1, y0, y1, words, text}]."""
    boxes = {}
    for w in words:
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        top = max([y for x0, x1, y in H if y <= cy and x0 - tol <= cx <= x1 + tol] or [-1e9])
        bot = min([y for x0, x1, y in H if y > cy and x0 - tol <= cx <= x1 + tol] or [1e9])
        lef = max([x for x, a, b in V if x <= cx and a - tol <= cy <= b + tol] + [left])
        rig = min([x for x, a, b in V if x > cx and a - tol <= cy <= b + tol] + [right])
        boxes.setdefault((round(lef, 1), round(rig, 1), round(top, 1), round(bot, 1)), []).append(w)
    return [{"x0": k[0], "x1": k[1], "y0": k[2], "y1": k[3], "words": ws, "text": cell_text(ws)}
            for k, ws in sorted(boxes.items(), key=lambda kv: (kv[0][0], kv[0][2]))]


MARK_END = re.compile(r"\(\d{1,2}\)$")


def cell_text(ws):
    """Text of one ruled cell. Printed lines are joined as in join_words, except that a line ending in a footnote
    marker ('... IMAX (4)') closes a condition: the next line starts another one, joined with '; '."""
    parts, cur = [], []
    for ln in line_groups(ws, 3.5):
        cur += ln
        if MARK_END.search(join_words(ln)):
            parts.append(cur)
            cur = []
    if cur:
        parts.append(cur)
    return "; ".join(join_words(p) for p in parts)


def build_cell_tree(root_text, lo, hi, cells, cover, vspan):
    """Tree of one ruled block. The parent of a cell is the smallest cell whose y range contains its own (equal ranges:
    the one further left is the parent, so a condition printed across a whole group sits above the cells it spans,
    whatever their column); no container = child of the root. Each value line (leaf) hangs under the deepest cell that
    covers it. cover[k] = indexes of the cells covering value line k. -> (root, leaf nodes, per-leaf condition path
    text, per-leaf flags). The path text lists the cells of the chain left to right, top to bottom. A leaf whose
    covering cells are not one chain gets [AMBIGUOUS ...]: no guess which cell belongs to it."""
    root = Node(0, root_text, lo, hi)
    nodes = [Node(0, c["text"], c["y0"], c["y1"], c["x0"]) for c in cells]
    h = lambda c: c["y1"] - c["y0"]
    parent = {}
    for ci, c in enumerate(cells):
        cand = [di for di, d in enumerate(cells) if di != ci
                and d["y0"] <= c["y0"] + CELL_TOL and d["y1"] >= c["y1"] - CELL_TOL
                and (h(d) > h(c) + 2 * CELL_TOL or (d["x0"] < c["x0"] - CELL_TOL and abs(h(d) - h(c)) <= 2 * CELL_TOL))]
        parent[ci] = min(cand, key=lambda di: (round(h(cells[di]) / (2 * CELL_TOL)), -cells[di]["x0"])) if cand else None

    def depth(ci):
        return 1 if parent[ci] is None else depth(parent[ci]) + 1

    for ci in range(len(cells)):
        nodes[ci].level = depth(ci)
        (nodes[parent[ci]] if parent[ci] is not None else root).children.append(nodes[ci])
    leaves, paths, flags = [], [], []
    for k, (a, b) in enumerate(vspan):
        cov = cover[k]
        chain, fl, owner = [], [], root
        if cov:
            deep = max(cov, key=lambda ci: (nodes[ci].level, cells[ci]["x0"]))
            p = deep
            while p is not None:
                chain.append(p)
                p = parent[p]
            if set(chain) != set(cov):
                fl.append("[AMBIGUOUS: the condition cells covering this value line do not nest; verify on crop]")
                chain = list(set(chain) | set(cov))
            owner = nodes[deep]
        chain.sort(key=lambda ci: (cells[ci]["x0"], cells[ci]["y0"]))
        leaf = Node(owner.level + 1, "", a, b, 1e9, k)
        owner.children.append(leaf)
        leaves.append(leaf)
        paths.append("; ".join(cells[ci]["text"] for ci in chain))
        flags.append(fl)
    return root, leaves, paths, flags


def grid_read(cols, bands, vspan, H, V, has_cond, lo, hi, root_text):
    """Ruled reading of one block that has partial rules inside (T-021). Every text band (SYMBOL, OTHER, COND) and the UNIT band is cut into ruled cells; a cell belongs to every value line it covers
    (>= 75 % of the line inside the cell), so a name, symbol, unit or upper condition spread over several value lines
    is inherited by all of them. COND cells are nested into a tree (build_cell_tree). A rule that cuts through a value
    line (25-75 %) or a cell that covers no value line is flagged on the affected leaves only.
    -> ({kind: [text per value line]}, per-leaf flags, tree root, leaf nodes)."""
    n = len(vspan)
    flags = [[] for _ in range(n)]

    def add(k, f):
        if f not in flags[k]:
            flags[k].append(f)

    def attach(cells):
        cover, used = [[] for _ in range(n)], set()
        for ci, c in enumerate(cells):
            for k, (a, b) in enumerate(vspan):
                ov = overlap(a, b, c["y0"], c["y1"]) / max(b - a, 0.1)
                if ov >= 0.75:
                    cover[k].append(ci)
                    used.add(ci)
                elif ov > 0.25:
                    add(k, f"[AMBIGUOUS: a rule of the cell '{c['text']}' cuts through this value line; verify on crop]")
        for ci, c in enumerate(cells):
            if ci not in used:
                for k in range(n):
                    add(k, f"[AMBIGUOUS: '{c['text']}' covers no value line; verify on crop]")
        return cover

    out, root, leaves = {}, None, []
    for kind in ("SYMBOL", "OTHER", "NAME", "COND", "UNIT"):
        if kind == "NAME":                       # the name stays the row's (cond column) or the indent reading's
            continue
        idx = [i for i, b in enumerate(bands) if b[0] == kind]
        idx = idx if kind == "UNIT" else idx[:1]
        if not idx:
            continue
        cells = [c for i in idx for c in grid_cells(cols.get(i, []), H, V, bands[i][2], bands[i][3])]
        cover = attach(cells)
        if kind == "COND":
            root, leaves, paths, fl = build_cell_tree(root_text, lo, hi, cells, cover, vspan)
            out[kind] = paths
            for k in range(n):
                for f in fl[k]:
                    add(k, f)
        else:
            out[kind] = ["; ".join(cells[ci]["text"] for ci in sorted(cover[k], key=lambda ci: (cells[ci]["x0"], cells[ci]["y0"])))
                         for k in range(n)]
    if root is None:
        root = Node(0, root_text, lo, hi)
        leaves = [Node(1, "", a, b, 1e9, k) for k, (a, b) in enumerate(vspan)]
        root.children += leaves
    return out, flags, root, leaves


def indent_read(lines, vspan):
    """Unruled name column of a block with several value lines (onsemi 'Power Dissipation' / 'Case 221A' / ...). Text
    lines that sit on no value line are headers; their x0 indentation gives the level (smallest x0 = the row's name,
    deeper = group headings). A header covers the value lines below it up to the next header of the same or a shallower
    level. -> (name, [group path + aligned text per value line], root node, leaf nodes) or None when the layout is not
    that simple (no header before the first value line, a second header at the name level, a header under no value
    line, a line on several value lines): the caller keeps the old reading (and its [AMBIGUOUS] marks)."""
    items = []
    for ln in lines:
        y0, y1 = min(w[1] for w in ln), max(w[3] for w in ln)
        hit = [k for k, (a, b) in enumerate(vspan) if overlap(y0, y1, a, b) >= 0.3 * min(y1 - y0, b - a)]
        items.append({"y0": y0, "y1": y1, "x0": min(w[0] for w in ln), "ws": ln, "hit": hit})
    if not items or items[0]["hit"] or any(len(it["hit"]) > 1 for it in items):
        return None
    seq = []
    for it in items:                       # a wrapped heading: adjacent unaligned lines at the same indent are one header
        last = seq[-1] if seq else None
        if (not it["hit"] and last is not None and not last["hit"] and abs(it["x0"] - last["x0"]) <= 2.5
                and it["y0"] - last["y1"] < 2.0):
            last["ws"] = last["ws"] + it["ws"]
            last["y1"] = it["y1"]
        else:
            seq.append(it)
    heads = [it for it in seq if not it["hit"]]
    levels = []
    for x in sorted(h["x0"] for h in heads):
        if not levels or x - levels[-1] > 2.5:
            levels.append(x)
    lev = lambda h: max(i for i, x in enumerate(levels) if h["x0"] >= x - 2.5)
    if sum(1 for h in heads if lev(h) == 0) != 1 or lev(seq[0]) != 0 or seq[0]["hit"]:
        return None
    if not seq[-1]["hit"]:                 # a header after the last value line covers nothing
        return None
    name = join_words(heads[0]["ws"])
    root = Node(0, name, heads[0]["y0"], vspan[-1][1])
    stack, aligned, paths, leaves = [root], {}, {}, {}
    for it in seq[1:]:
        if not it["hit"]:
            L = lev(it)
            while stack[-1].level >= L:
                stack.pop()
            node = Node(L, join_words(it["ws"]), it["y0"], vspan[-1][1], it["x0"])
            stack[-1].children.append(node)
            stack.append(node)
        else:
            k = it["hit"][0]
            aligned.setdefault(k, []).extend(it["ws"])
            paths[k] = [s.text for s in stack[1:]]
            if k not in leaves:
                leaves[k] = Node(stack[-1].level + 1, "", vspan[k][0], vspan[k][1], 1e9, k)
                stack[-1].children.append(leaves[k])
    if len(paths) != len(vspan):           # a value line with no text line of its own in the name column
        for k in range(len(vspan)):
            if k not in paths:
                return None
    texts = ["; ".join(p for p in paths[k] + ([join_words(aligned[k])] if k in aligned else []) if p)
             for k in range(len(vspan))]
    return name, texts, root, [leaves[k] for k in range(len(vspan))]


def is_expression(ws):
    """'VIN - 0.3' / 'VOUT − 0.3': a name, a dash or plus, a number: one value (a limit given relative to a voltage)."""
    t = [w[4] for w in ws]
    return (len(t) == 3 and re.fullmatch(r"[A-Za-z][A-Za-z0-9_()]*", t[0]) is not None and (is_dash(t[1]) or t[1] == "+")
            and re.fullmatch(r"\d+(\.\d+)?", t[2]) is not None)


def merge_wrapped(vlines, bands, H):
    """A value cell wrapped onto a second printed line (D01 p7: 'VOUT -' / '0.3' under MIN) is one value line. Line b joins
    the line a above it only when ALL hold: b holds words in exactly one value column; a ends in that column with a dash
    ('VOUT -'); b follows a within 3 pt (wrap leading, not a new row); no horizontal rule runs between them across that
    column. Anything else keeps two value lines (and the old flags)."""
    out = []
    for b in vlines:
        a = out[-1] if out else None
        if a is not None:
            cols = {i for w in b for i, bd in enumerate(bands) if bd[0] in VALUE_KINDS and bd[2] <= (w[0] + w[2]) / 2 < bd[3]}
            ina = [w for i in cols for w in a if bands[i][2] <= (w[0] + w[2]) / 2 < bands[i][3]]
            gap = min(w[1] for w in b) - max(w[3] for w in a)
            cut = any(max(w[3] for w in a) - 0.5 <= y <= min(w[1] for w in b) + 0.5
                      and x0 <= (ina[-1][0] + ina[-1][2]) / 2 <= x1 for x0, x1, y in H) if ina else False
            if len(cols) == 1 and ina and is_dash(ina[-1][4][-1:]) and gap < 3.0 and not cut:
                a.extend(b)
                continue
        out.append(list(b))
    return out


def parse_block(bw, bands, nested, section, dbg, H=(), V=(), span=None, grid=False, colkeys=None, hflags=()):
    """One logical row (words between two rules) -> list of row dicts (one per printed value line), a str (section
    label, no values) or None. grid: partial rules run through the block (T-021): the text bands are read as ruled
    cells in a tree (grid_read) instead of line by line."""
    edges = [b[3] for b in bands[:-1]]
    cols = {}
    flags = []
    for w in bw:
        cx = (w[0] + w[2]) / 2
        idx = next(i for i, b in enumerate(bands) if b[2] <= cx < b[3])
        kind = bands[idx][0]
        near = [(abs(cx - e), i) for i, e in enumerate(edges)
                if (bands[i][0] in NUMERIC_KINDS or bands[i + 1][0] in NUMERIC_KINDS)]
        cross = [i for i, e in enumerate(edges) if (bands[i][0] in NUMERIC_KINDS or bands[i + 1][0] in NUMERIC_KINDS)
                 and (abs(cx - e) < 0.8 or (w[0] < e - 1.2 and w[2] > e + 1.2))]
        if cross:
            i = cross[0]
            flags.append(f"[AMBIGUOUS: '{w[4]}' lies between {bands[i][0]} and {bands[i + 1][0]}; verify in image]")
            continue
        cols.setdefault(idx, []).append(w)
    vidx = [i for i, b in enumerate(bands) if b[0] in VALUE_KINDS]
    uidx = [i for i, b in enumerate(bands) if b[0] == "UNIT"]
    vwords = [w for i in vidx for w in cols.get(i, [])]
    uwords = [w for i in uidx for w in cols.get(i, [])]
    tol = 0.45 * (sorted(w[3] - w[1] for w in bw)[len(bw) // 2])
    vlines = merge_wrapped(line_groups(vwords, tol), bands, H)
    ulines = line_groups(uwords, tol)
    textidx = [i for i, b in enumerate(bands) if b[0] in ("NAME", "SYMBOL", "COND", "FIGURE", "OTHER") and b[0] != "FIGURE"]
    if not vlines and not uwords:
        txt = join_words([w for i in textidx for w in cols.get(i, [])])
        return txt if txt else None
    vspan = [(min(w[1] for w in ln), max(w[3] for w in ln)) for ln in vlines]
    n = max(len(vlines), 1)

    has_cond = any(b[0] == "COND" for b in bands)
    name_band = next((b for b in bands if b[0] == "NAME"), None)
    labelled_name = name_band is not None and name_band[1] != ""      # a printed name label (onsemi 'Characteristics')

    def per_col(i):
        """(block-level text, [per value line text], [between-lines texts]) of one text column."""
        lines = line_groups(cols.get(i, []), tol)
        if n == 1 or (has_cond and bands[i][0] == "NAME"):     # a name is the row's, wherever it is centred
            return join_words(cols.get(i, [])), [""] * n, []
        blk, per, between = [], [[] for _ in range(n)], []
        for ln in lines:
            y0, y1 = min(w[1] for w in ln), max(w[3] for w in ln)
            hit = [k for k, (a, b) in enumerate(vspan) if overlap(y0, y1, a, b) >= 0.3 * min(y1 - y0, b - a)]
            if len(hit) == 1:
                per[hit[0]] += ln
            elif bands[i][0] == "SYMBOL":
                blk += ln
            elif len(hit) > 1 or y0 >= vspan[0][0] - 0.2:
                between.append(join_words(ln))
            else:
                blk += ln
        return join_words(blk), [join_words(p) for p in per], between

    def col_of(kind):
        return next((i for i, b in enumerate(bands) if b[0] == kind), None)

    res = {}
    for kind in ("NAME", "SYMBOL", "COND", "OTHER"):
        i = col_of(kind)
        res[kind] = per_col(i) if i is not None else ("", [""] * n, [])
    lo, hi = span if span else (min(w[1] for w in bw), max(w[3] for w in bw))
    tree, leafnodes, leaf_flags, units_g, leaf_name, resolved = None, [], [[] for _ in range(n)], None, None, False
    if grid and vlines:
        got, leaf_flags, tree, leafnodes = grid_read(cols, bands, vspan, H, V, has_cond, lo, hi, res["NAME"][0])
        for kind in ("SYMBOL", "OTHER", "COND"):
            if kind in got:
                res[kind] = ("", got[kind], [])
        if "NAME" in got:
            leaf_name = got["NAME"]
            res["NAME"] = ("", [""] * n, [])
        units_g = got.get("UNIT")
        resolved = "COND" in got
    elif n > 1 and not has_cond and col_of("NAME") is not None and vlines:
        got = indent_read(line_groups(cols.get(col_of("NAME"), []), tol), vspan)
        if got:
            res["NAME"] = (got[0], got[1], [])
            tree, leafnodes = got[2], got[3]
            resolved = True
    allbetween = [t for k in res for t in res[k][2]]
    if allbetween:
        flags.append("[AMBIGUOUS: text line(s) between value lines: " + "; ".join(f"'{t}'" for t in allbetween)
                     + "; verify in image]")
    if nested and not resolved:
        flags.append("[AMBIGUOUS: nested condition columns in this row; verify on crop]")
    # name / condition
    name_blk, name_per, _ = res["NAME"]
    cond_blk_parts = []
    if not has_cond and leaf_name is None:
        nm, c0 = split_name_cond(name_blk) if labelled_name else (name_blk, "")
        name_blk = nm
        if c0:
            cond_blk_parts.append(c0)
    if res["COND"][0]:
        cond_blk_parts.append(res["COND"][0])
    # units
    if units_g is not None:
        units = units_g
    elif len(ulines) == n:
        units = [join_words(u) for u in ulines]
    elif len(ulines) == 1:
        units = [join_words(ulines[0])] * n
    elif n == 1:
        units = [join_words(uwords)]
    else:
        units = [""] * n
        flags.append(f"[AMBIGUOUS: {len(ulines)} unit lines for {n} value lines; verify in image]")
    vkey = {}
    for i in vidx:
        kind = bands[i][0]
        vkey[i] = (colkeys or {}).get(i) or (
            kind if kind != "VALUE" or sum(1 for j in vidx if bands[j][0] == kind) == 1 else f"{kind}:{bands[i][1]}")
    rows = []
    for k in range(n):
        ln = vlines[k] if vlines else []
        vals = {}
        rflags = list(flags) + leaf_flags[k] + list(hflags)
        for i in vidx:
            kind = bands[i][0]
            ws_ = [w for w in ln if bands[i][2] <= (w[0] + w[2]) / 2 < bands[i][3]]
            txt = " ".join(w[4] for w in ws_)
            if not ws_ or all(is_dash(w[4]) for w in ws_):
                vals[vkey[i]] = ""
            else:
                vals[vkey[i]] = txt
                if len(ws_) > 1 and kind in ("MIN", "TYP", "MAX") and not is_expression(ws_):
                    rflags.append(f"[AMBIGUOUS: '{txt}' is {len(ws_)} values in one {kind} cell of one printed line; "
                                  "verify in image]")
        cname, ccond = name_blk, ""
        if leaf_name is not None:
            cname, ccond = split_name_cond(leaf_name[k]) if labelled_name else (leaf_name[k], "")
        cond = "; ".join(p for p in cond_blk_parts + [ccond, res["COND"][1][k], name_per[k]] if p)
        sym = res["SYMBOL"][1][k] or res["SYMBOL"][0]
        sym, cond = ("" if is_dash(sym) else sym), ("" if is_dash(cond) else cond)
        row = {"name": cname, "symbol": sym, "cond": cond, "vals": vals, "unit": units[k], "section": section}
        if k:
            rflags.append(CONT_FLAG.strip())
        if units[k] and unit_shift(["UNIT"], [units[k]]):
            rflags.append(UNIT_SHIFT_FLAG.strip())
        for field in ("name", "symbol", "cond"):
            for m in NOTE_RE.finditer(row[field]):
                f = f"[FOOTNOTE: {m.group(1)}]"
                if f not in rflags:
                    rflags.append(f)
        for field in ("name", "symbol", "cond", "unit"):
            for m in BAD_RE.finditer(row[field]):
                rflags.append(f"[BAD GLYPH: control code 0x{m.group(1)} has no Unicode mapping in its font; verify on crop]")
            row[field] = BAD_RE.sub("?", row[field])
        for kd in list(vals):
            for m in BAD_RE.finditer(vals[kd]):
                rflags.append(f"[BAD GLYPH: control code 0x{m.group(1)} in {kd}; verify on crop]")
            vals[kd] = BAD_RE.sub("?", vals[kd])
        row["flags"] = rflags
        rows.append(row)
        dbg.append(f"row y {min([w[1] for w in bw]):.1f}-{max([w[3] for w in bw]):.1f} line {k + 1}/{n}: "
                   f"name={row['name']!r} sym={sym!r} cond={cond!r} vals={vals} unit={row['unit']!r}")
        if k < len(leafnodes):
            leafnodes[k].text = (f"sym={sym!r} " if sym else "") + " ".join(f"{kd}={v}" for kd, v in vals.items() if v) \
                + (f" unit={row['unit']}" if row["unit"] else "") + (" " + " ".join(rflags) if rflags else "")
    if tree is not None:
        dbg.append("tree:")
        dbg += ["    " + t for t in tree_lines(tree)]
    return rows


def row_line(row, tab):
    """Plain `LABEL=value; ...` line of one row (unprinted cells skipped)."""
    lab = {b[0]: b[1] for b in tab["bands"]}
    names = {k: n for k, n, g in tab["valcols"]} if tab["grouped"] else {}
    parts = []
    for f, kind in (("name", "NAME"), ("symbol", "SYMBOL"), ("cond", "COND")):
        if row[f]:
            parts.append(f"{lab.get(kind) or {'name': 'PARAMETER', 'symbol': 'SYMBOL', 'cond': 'CONDITIONS'}[f]}={row[f]}")
    for kind, v in row["vals"].items():
        if v:
            parts.append(f"{names.get(kind) or kind}={v}")
    if row["unit"]:
        parts.append(f"UNIT={row['unit']}")
    line = "; ".join(parts) + ("  " + "  ".join(row["flags"]) if row["flags"] else "")
    return (f"[{row['section']}] " if row["section"] else "") + line


MD_HEAD_VALUE = ["Parametre", "Symbol", "Condition", "VALUE", "UNIT", "{doc} p.", "Crop", "Note"]


def value_cell(vals):
    """VALUE cell of a flat VALUE table (one VALUE column). Several VALUE columns are a grouped header: one md column
    each (row_md), never joined into one cell."""
    return vals.get("VALUE", "")


def md_head(tab):
    """md header of a table: fixed columns, flat MIN/TYP/MAX or VALUE, or one column per leaf of a grouped header."""
    if tab["grouped"]:
        return MD_HEAD[:3] + [n for _, n, _ in tab["valcols"]] + MD_HEAD[6:]
    return MD_HEAD if tab["has_mtm"] else MD_HEAD_VALUE


def row_md(row, tab, doc_id, page, topic):
    crop = f"{doc_id}_p{page}_{topic}.png" if topic else "-"
    cells = [md_cell(row["name"]), md_cell(row["symbol"]), md_cell(row["cond"])]
    if tab["grouped"]:
        cells += [md_cell(row["vals"].get(k, "")) for k, _, _ in tab["valcols"]]
    elif tab["has_mtm"]:
        cells += [md_cell(row["vals"].get(k, "")) for k in ("MIN", "TYP", "MAX")]
    else:
        cells += [md_cell(value_cell(row["vals"]))]
    cells += [md_cell(row["unit"]), f"PDF p.{page}", crop, "  ".join(row["flags"]).replace("|", "\\|")]
    return cells


def write_debug(tables, path):
    lines = []
    for i, t in enumerate(tables):
        lines.append(f"table {i}: labels={[(l['kind'], l['text'], round(l['x0'], 1), round(l['x1'], 1)) for l in t['labels']]}")
        lines.append(f"  bands={[(b[0], round(max(b[2], -999), 1), round(min(b[3], 999), 1)) for b in t['bands']]}")
        lines.append(f"  colrules={t['colrules']} row-rules={[round(y, 1) for y in t['chain']]} bbox={[round(v, 1) for v in t['bbox']]}")
        lines += ["  " + d for d in t["debug"]]
    pathlib.Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")

# ---------------------------------------------------------------------------------------------------------------------
# Device scope (T-027): one PDF can cover several devices (ST LM217/LM317; MCU family). With --part the reader keeps only
# what is provably the chosen device's or is flagged; the family comes from the registry entry (`parts`).
# ---------------------------------------------------------------------------------------------------------------------
UNKNOWN_FLAG = "[DEVICE SCOPE UNKNOWN: table names no device in a multi-device document; verify]"
CAPTION_RE = re.compile(r"^(Table|Tab\.?|Tabelle)\s*\d+", re.I)


def caption_above(pg, bb, floor=0):
    """Caption of the table at bbox bb: the nearest block starting `Table N` within 90 pt above it (and below `floor`, the
    bottom of the previous table), else the text in the 45 pt above."""
    cand = sorted((b[3], clean(b[4])) for b in pg.get_text("blocks")
                  if clean(b[4]) and b[3] <= bb[1] + 1 and b[1] >= max(bb[1] - 90, floor - 1))
    caps = [t for _, t in cand if CAPTION_RE.match(t)]
    return caps[-1] if caps else " ".join(t for y1, t in cand if y1 >= bb[1] - 45)


def table_scope(scope, pg, bb, floor=0):
    """-> (state, caption, other devices named): 'use' (caption names the device), 'skip' (names only others), 'unknown'."""
    cap = caption_above(pg, bb, floor)
    named = scope.named(cap)
    if not named:
        return "unknown", cap, []
    if scope.part in named:
        return "use", cap, [d for d in named if d != scope.part]
    return "skip", cap, named


def caption_label(cap):
    m = CAPTION_RE.match(cap)
    return m.group(0) if m else cap[:40]


def row_scope(scope, text):
    """'skip' (names only other devices), 'own' (names the chosen device) or 'none' for a row's name/symbol/condition text."""
    named = scope.named(text)
    return "none" if not named else "own" if scope.part in named else "skip"


def scope_columns(scope, tab):
    """Header tree whose group labels are device names (`LM217` / `LM317` side by side): keep only the chosen device's value
    columns, drop the others from the table and from every row. -> sorted dropped devices."""
    keep, dropped = [], set()
    for col in tab["valcols"]:
        named = scope.named(col[2])
        if named and scope.part not in named:
            dropped.update(named)
        else:
            keep.append(col)
    if dropped:
        keys = {k for k, _, _ in keep}
        tab["valcols"] = keep
        for row in tab["rows"]:
            row["vals"] = {k: v for k, v in row["vals"].items() if k in keys}
    return sorted(dropped)


def scope_info(scope, skipped_tables, skipped_rows, dropped_cols):
    """The `Cihaz kapsamı: ...` line (None when nothing was left out)."""
    bits = [f"{', '.join(o)} tablosu atlandı: {lab}" for o, lab in skipped_tables]
    if dropped_cols:
        bits.append(f"{', '.join(dropped_cols)} sütunları atlandı")
    bits += [f"{', '.join(o)} satırı atlandı: {name[:60]}" for o, name in skipped_rows]
    return f"Cihaz kapsamı: {scope.part} ({'; '.join(bits)})" if bits else None


LEGACY_FLAG = "[LEGACY TABLE PATH: no header found]"


def run_coordinate_path(a, doc, tables):
    """Primary path of main(): rows from parse_page(). -> prints output."""
    pg = doc[a.page - 1]
    out = [f"=== {page_tag(doc, a.page)}: {len(tables)} table(s) found ==="]
    if a.debug_grid:
        path = a.debug_out or str(pathlib.Path(tempfile.gettempdir()) / "pdf_tables_debug.txt")
        write_debug(tables, path)
        out.append(f"debug grid written to {path}")
    if a.table is None and len(tables) == 1:
        a.table = 0
    used = 0
    scope = getattr(a, "scope", None)
    states = []
    if scope:
        for t in tables:
            floor = max([u["bbox"][3] for u in tables if u is not t and u["bbox"][3] <= t["bbox"][1] + 1] or [0])
            states.append(table_scope(scope, pg, t["bbox"], floor))
    if a.table is None:
        for i, t in enumerate(tables):
            tag = ""
            if scope:
                st, cap, oth = states[i]
                tag = (f"; kapsam: atlanır ({', '.join(oth)}: {caption_label(cap)})" if st == "skip" else
                       f"; kapsam: {scope.part} ({caption_label(cap)})" if st == "use" else "; kapsam: cihaz adı yok")
            out.append(f"table {i}: {len(t['rows'])} rows; header: {[l['text'] for l in t['labels']]}{tag}")
        out.append("choose one with --table K")
    else:
        if not 0 <= a.table < len(tables):
            sys.exit(f"--table out of range 0..{len(tables) - 1}")
        tab = tables[a.table]
        if not a.md:
            out.append(f"table {a.table} headers: {[l['text'] for l in tab['labels']]}")
        if tab["dimension"]:
            out.append(DIM_FLAG)
        m = re.match(r"(D\d+)_", pathlib.Path(a.pdf).name)
        doc_id = m.group(1) if m else "D<nn>"
        md_rows = []
        skipped_tables, skipped_rows, dropped_cols, rows = [], [], [], tab["rows"]
        if scope:
            state, cap, others = states[a.table]
            if state == "skip":
                skipped_tables, rows = [(others, caption_label(cap))], []
            else:
                if state == "unknown" and any(scope.named(c[2]) for c in tab["valcols"]):
                    state = "use"                      # the column groups name the devices: the table is device-scoped
                dropped_cols = scope_columns(scope, tab)
        for row in rows:
            if scope:
                rtext = " ".join((row["name"], row["symbol"], row["cond"]))
                rs = row_scope(scope, rtext)
                if rs == "skip":
                    skipped_rows.append((scope.named(rtext), row["name"] or row["cond"]))
                    continue
                if state == "unknown" and rs != "own":
                    row = dict(row, flags=list(row["flags"]) + [UNKNOWN_FLAG])
            line = row_line(row, tab)
            if a.grep and a.grep.lower() not in line.lower():
                continue
            if a.md:
                if not tab["dimension"]:
                    md_rows.append(row_md(row, tab, doc_id, a.page, a.topic))
            else:
                out.append(line)
        used = 0 if skipped_tables else 1
        if scope:
            info = scope_info(scope, skipped_tables, skipped_rows, dropped_cols)
            out[1:1] = ([info] if info else []) + ([] if a.md else [scope.header()])
        ctx = around(pg, tab["bbox"])
        if a.md:
            if md_rows:
                out += ([scope.header()] if scope else []) + md_context(ctx)
                head = md_head(tab)
                out.append("| " + " | ".join(h.format(doc=doc_id) for h in head) + " |")
                out.append("|" + "---|" * len(head))
                out += ["| " + " | ".join(r) + " |" for r in md_rows]
                notes = [c for c in ctx if c.startswith("footnote")]
                if notes:
                    out += [""] + notes
        elif not skipped_tables:
            out += ctx
    if len(out) > MAX_LINES:
        extra = len(out) - MAX_LINES
        out = out[:MAX_LINES] + [f"... {extra} more rows cut; use --grep"]
    print("\n".join(out))
    report(lines=len(out) - 1, tables=used, images=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("page", type=int)
    ap.add_argument("--table", type=int)
    ap.add_argument("--grep")
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--topic")
    ap.add_argument("--debug-grid", action="store_true")
    ap.add_argument("--debug-out")
    ap.add_argument("--part", help="device of a multi-device document (required when the registry entry has several parts)")
    a = ap.parse_args()
    doc = pymupdf.open(a.pdf)
    a.scope = make_scope(gate(a.pdf, doc, a.part, True), a.part)
    if not 1 <= a.page <= len(doc):
        sys.exit(f"page out of range 1..{len(doc)}")
    tables = parse_page(doc[a.page - 1])
    if tables:
        return run_coordinate_path(a, doc, tables)
    tabs = doc[a.page - 1].find_tables().tables
    out = [f"=== {page_tag(doc, a.page)}: {len(tabs)} table(s) found ==="]
    out.append(LEGACY_FLAG)
    scope = a.scope
    lstate = ("use", "", [])
    skipped_tables, skipped_rows = [], []
    real = [i for i, t in enumerate(tabs) if t.row_count >= 3 and t.col_count >= 3]
    if a.table is None and len(real) == 1:
        a.table = real[0]
    if a.table is None:
        for i, t in enumerate(tabs):
            rows = t.extract()
            out.append(f"table {i}: {t.row_count} rows x {t.col_count} cols; "
                       f"first row: {[clean(c) for c in rows[0]] if rows else []}")
        out.append("choose one with --table K")
        used = 0
    else:
        if not 0 <= a.table < len(tabs):
            sys.exit(f"--table out of range 0..{len(tabs) - 1}")
        rows = tabs[a.table].extract()
        head = [clean(c) for c in rows[0]]
        if not a.md:
            out.append(f"table {a.table} headers: {head}")
        m = re.match(r"(D\d+)_", pathlib.Path(a.pdf).name)
        doc_id = m.group(1) if m else "D<nn>"
        md_rows = []
        section = ""
        tab = tabs[a.table]
        pg = doc[a.page - 1]
        if scope:
            lstate = table_scope(scope, pg, tab.bbox)
            if lstate[0] == "skip":
                skipped_tables = [(lstate[2], caption_label(lstate[1]))]
        spans = value_spans(head, tab)
        done = set()

        def expand(i):
            """[(cells, extra flag)] for row i: one entry per printed line when its merged value cell can be placed
            by x position (consuming the continuation rows below it), else the row itself."""
            cells = [clean(c) for c in rows[i]]
            lines = geometry_lines(pg, tab, i, head, cells, spans) if spans else None
            cont = continuation_rows(tab, rows, i, len(lines) - 1) if lines else None
            if not lines or cont is None:
                return [(cells, None)]
            done.update(cont)
            cols = {k: next(j for j, h in enumerate(head) if h.upper().startswith(k)) for k in spans}
            res = []
            for n, ln in enumerate(lines):
                c = list(cells) if n == 0 else [""] * len(cells)
                if n:
                    cc = [clean(x) for x in rows[cont[n - 1]]]
                    c = [cc[j] if j < len(cc) else "" for j in range(len(cells))]
                    c[0] = cells[0]                                   # name inherited from the previous row
                    c[len(c) - 1] = cells[-1]                         # UNIT cell spans the block
                for k, j in cols.items():
                    c[j] = ln.get(k, "")
                res.append((c, SPLIT_FLAG + (CONT_FLAG if n else "")))
            return res

        for i in range(1, len(rows)):
            if i in done or skipped_tables:
                continue
            for cells, extra in expand(i):
                filled = [c for c in cells if c]
                if len(filled) == 1:                    # a section row such as "Transmit"
                    section = filled[0]
                    continue
                if not filled:
                    continue
                flag = ""
                if extra is None:
                    cells, flag = split_merged(head, cells)
                else:
                    flag = extra
                if scope:
                    rtext = " ".join(cells[:3])
                    rs = row_scope(scope, rtext)
                    if rs == "skip":
                        skipped_rows.append((scope.named(rtext), cells[0]))
                        continue
                    if lstate[0] == "unknown" and rs != "own":
                        flag += "  " + UNKNOWN_FLAG
                line = "; ".join(f"{h or f'col{j}'}={c}" for j, (h, c) in enumerate(zip(head, cells)) if c)
                flag += unit_shift(head, cells) + "  " + LEGACY_FLAG
                line += flag
                if section:
                    line = f"[{section}] " + line
                if a.grep and a.grep.lower() not in line.lower():
                    continue
                if a.md:
                    md_rows.append(md_row(head, cells, flag, doc_id, a.page, a.topic))
                else:
                    out.append(line)
        used = 0 if skipped_tables else 1
        if scope:
            info = scope_info(scope, skipped_tables, skipped_rows, [])
            out[2:2] = ([info] if info else []) + ([] if a.md else [scope.header()])
        ctx = around(doc[a.page - 1], tabs[a.table].bbox)
        if a.md:
            if md_rows:
                out += ([scope.header()] if scope else []) + md_context(ctx)
                out.append("| " + " | ".join(h.format(doc=doc_id) for h in MD_HEAD) + " |")
                out.append("|" + "---|" * len(MD_HEAD))
                out += ["| " + " | ".join(r) + " |" for r in md_rows]
                notes = [c for c in ctx if c.startswith("footnote")]
                if notes:
                    out += [""] + notes
        elif not skipped_tables:
            out += ctx
    if len(out) > MAX_LINES:
        extra = len(out) - MAX_LINES
        out = out[:MAX_LINES] + [f"... {extra} more rows cut; use --grep"]
    print("\n".join(out))
    report(lines=len(out) - 1, tables=used, images=0)


if __name__ == "__main__":
    main()

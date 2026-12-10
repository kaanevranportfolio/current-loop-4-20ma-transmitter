"""Classic schematic symbols and the placement-by-coordinate API for docs\\sim\\circuits.py (00_coordination/T028).

Ported from the legacy LOAD drawer (generic parts only): the agent writes a per-testbench layout script next to the
testbench (``layout(sh, nl)``) that places symbols at absolute coordinates and wires their terminals; finish() is the
safety net (every element drawn once with all terminals, nothing extra, every net connected, every .save signal has a red
probe label). Nothing here knows a part: pin names come from the DS/SP/TB panel data (``sh.ds``) or from the roles.

Terminals are (element name, terminal index) tuples, index = position in the netlist line (SPICE node order).
Two-terminal symbols take rot: 0 = horizontal, pin 0 left; 180 = horizontal, pin 0 right; 90 = vertical, pin 0 top;
270 = vertical, pin 0 bottom (mirrors the pin order). ``vertical`` / ``flip`` are the legacy spelling of the same thing.
"""

SKILL_VERSION = "3.0.0"
import math
import pathlib
import re
import sys

import pin_map
from circuits import BLUE, GREY, INK, RED, Sheet, esc, key, signal_info

ORANGE = "#c2410c"
ROLE_TEXT = {"INP": "IN+", "INN": "IN-", "VCC": "V+", "VEE": "V-", "OUT": "OUT"}
OPAMP_ROLES = ("INP", "INN", "VCC", "VEE", "OUT")


def spice_float(v):
    """Number of a plain SPICE value (suffixes Meg k m u n as in describe_source), or None when it is not a plain number."""
    try:
        return float(v.strip().replace("Meg", "e6").replace("k", "e3").replace("m", "e-3").replace("u", "e-6").replace("n", "e-9"))
    except ValueError:
        return None


def describe_source(kind, value):
    """Text under a source symbol: plain numbers get DC and the unit, anything else is shown as written."""
    v = value.strip()
    if spice_float(v) is not None:
        return f"DC {v} {'V' if kind == 'V' else 'A'}"
    return v


WAVEFORM_WORDS = ("PWL", "SIN", "PULSE", "EXP", "SFFM", "AC", "WAVEFILE")


def source_polarity(value):
    """T-065: (negative_dc, warning). negative_dc is True only for a plain DC number below zero (an optional leading `DC` keyword is
    read). A waveform or AC value (PWL, SIN, PULSE, AC ...) is not a DC value: (False, None). Anything else that is not a number
    (parameter, {expression}) gives (False, warning text): the marks stay as drawn and the generator prints the warning."""
    v = value.strip()
    body = v[2:].strip() if v.upper().startswith("DC") and v[2:3] in ("", " ", "\t") else v
    x = spice_float(body)
    if x is not None:
        return x < 0, None
    words = v.replace("(", " ").replace("=", " ").split()
    if any(w.upper() in WAVEFORM_WORDS for w in words) or any(w.upper().startswith(("PWL(", "SIN(", "PULSE(")) for w in words):
        return False, None
    return False, f"value '{v}' is not a plain DC number: polarity marks left as drawn"


def rot_of(vertical=False, flip=False, rot=None):
    if rot is not None:
        if rot not in (0, 90, 180, 270):
            raise ValueError(f"rot must be 0, 90, 180 or 270, got {rot}")
        return rot
    return (270 if flip else 90) if vertical else (180 if flip else 0)


# ---------------------------------------------------------------- symbol library (T048)
# One table defines every library symbol: pin names in netlist-terminal order with the pin offset (px, py) from the symbol
# origin at R0, the side a wire leaves the pin (exit L/R/U/D), the allowed rotations and the body outline (convex polygons,
# local coordinates, leads excluded; used by the body check and the text check). Glyph strokes (the only place for diagonals)
# stay in the drawing methods below; tests/test_symbols.py checks that every glyph lead ends exactly on its table pin.
# Absolute pin = origin + rotate(offset); GRID = 1 unit (all fixed pin offsets are whole units; only the subckt box has fractional
# y offsets, kept as drawn today; a layout puts origins on multiples of 10).
# Mirrors do not exist (flip on a source = R180).
GRID = 1
EXITS = {"L": (-1, 0), "R": (1, 0), "U": (0, -1), "D": (0, 1)}


def rotate(p, rot):
    """R0 (px, py), R90 (-py, px), R180 (-px, -py), R270 (py, -px) (KH-047; SVG y points down)."""
    px, py = p
    if rot not in (0, 90, 180, 270):
        raise ValueError(f"rot must be 0, 90, 180 or 270, got {rot}")
    return {0: (px, py), 90: (-py, px), 180: (-px, -py), 270: (py, -px)}[rot]


class Sym:
    def __init__(self, name, pins, rots, outline, special="", dynamic=""):
        self.name, self.pins, self.rots, self.outline, self.special, self.dynamic = name, pins, tuple(rots), outline, special, dynamic

    def pin(self, pin):
        """(offset, exit) of a pin given by name or index."""
        for k, (pn, off, ex) in enumerate(self.pins):
            if pin == pn or pin == k:
                return off, ex
        raise ValueError(f"symbol {self.name} has no pin {pin!r} (pins: {[p[0] for p in self.pins]})")


def _box(hu, hv):
    return [[(-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv)]]


_TWO = lambda a, b: [(a, (-40, 0), "L"), (b, (40, 0), "R")]         # noqa: E731
_SRC = [("+", (0, -40), "U"), ("-", (0, 40), "D")]
SYMBOLS = {
    "resistor": Sym("resistor", _TWO("1", "2"), (0, 90, 180, 270), _box(22, 8)),
    "capacitor": Sym("capacitor", _TWO("1", "2"), (0, 90, 180, 270), _box(5, 14)),
    "inductor": Sym("inductor", _TWO("1", "2"), (0, 90, 180, 270), _box(24, 8)),
    "diode": Sym("diode", _TWO("A", "K"), (0, 90, 180, 270), _box(8, 10), "anode = terminal 0, cathode = terminal 1"),
    "vsource": Sym("vsource", _SRC, (0, 180), _box(17, 17), "flip = R180"),
    "isource": Sym("isource", _SRC, (0, 180), _box(17, 17), "flip = R180; current flows from terminal 0 to terminal 1"),
    "opamp": Sym("opamp", [("INP", (-25, -28), "L"), ("INN", (-25, 28), "L"), ("VCC", (45, -70), "U"), ("VEE", (45, 70), "D"),
                           ("OUT", (135, 0), "R")], (0,), [[(0, -55), (0, 55), (110, 0)]],
                 "terminal k <-> role by the roles= argument (node order of the model)"),
    "bjt": Sym("bjt", [("C", (30, -50), "U"), ("B", (-40, 0), "L"), ("E", (30, 50), "D"), ("S", (56, 0), "R")], (0,),
               [[(-3, -30), (30, -30), (30, 30), (-3, 30)]], "S (substrate) only when the netlist has 4 nodes"),
    "mosfet": Sym("mosfet", [("D", (36, -60), "U"), ("G", (-50, 0), "L"), ("S", (36, 60), "D"), ("B", (60, 0), "R")], (0,),
                  [[(-14, -24), (36, -24), (36, 24), (-14, 24)]],
                  "body = source in the netlist: body joined to the source inside the glyph, terminal B sits on pin S; "
                  "body on its own net: pin B, not joined"),
    "subckt": Sym("subckt", [], (0,), [], "box w x h, n pins in netlist order: first (n+1)//2 on the left edge (offset -24, exit L), "
                  "the rest on the right edge (offset w+24, exit R), y = h*(row+1)/(cnt+1) (fractional, as drawn today; a layout puts the origin where the pins land on whole units)",
                  "n pins: left (-24, y) L, right (w+24, y) R"),
    "icblock": Sym("icblock", [], (0,), [], "generic N-pin IC box generated from PINMAP rows (sh.icblock): pin k = .SUBCKT node position k+1; side from the "
                   "row (column `side` or `side=<s>` in Note), else by pin name; lead 20 on the grid; exit normal to the edge; three names per pin "
                   "(net at the pin, DS pin no + name inside, SP node inside)",
                   "n pins: left (-20, y) L, right (W+20, y) R, top (x, -20) U, bottom (x, H+20) D; pitch 30 (left/right), 70 (top/bottom)"),
}
GLYPH = {"ground": "ground symbol on a pin that exits down: lead 10 down + three bars (R0 only)"}


def subckt_pins(n, w, h=None):
    """Pin table of a generic subcircuit box: -> (h, [(name, (px, py), exit)]) relative to the box origin (top left)."""
    nl_, nr = (n + 1) // 2, n // 2
    h = h or max(70, 28 * max(nl_, nr) + 30)
    out = []
    for k in range(n):
        left = k < nl_
        row, cnt = (k, nl_) if left else (k - nl_, nr)
        out.append((str(k + 1), (-24 if left else w + 24, h * (row + 1) / (cnt + 1)), "L" if left else "R"))
    return h, out


# ---------------------------------------------------------------- generic IC block from PINMAP rows (T049)
IC_LEAD, IC_PITCH_LR, IC_PITCH_TB = 20, 30, 70       # lead stub (>= circuits.STUB_MIN), pin pitch on a left/right edge, on a top/bottom edge
IC_SIDES = ("left", "right", "top", "bottom")
IC_EXIT = {"left": "L", "right": "R", "top": "U", "bottom": "D"}
_IC_GROUND = re.compile(r"^(GND|AGND|DGND|PGND|SGND|VSS|VEE|VNEG|V-)$")
_IC_SUPPLY = re.compile(r"^(V\+|VCC|VDD|VIN|VS|VPOS|VP|IN)$")
_IC_OUTPUT = re.compile(r"^(V?OUT\w*|OUTPUT|VREF|REF)$")


def _ic_norm(name):
    return re.sub(r"\s+", "", (name or "").replace("\u2013", "-").replace("\u2212", "-").replace("*", "")).upper()


def ic_default_side(*names):
    """Deterministic side of a pin from its names (datasheet pin name first, then the SPICE node name): ground / negative supply
    bottom (GND AGND DGND VSS VEE V-), supply top (V+ VCC VDD VIN VS, and a plain IN = supply input of a reference), outputs
    right (OUT*, VOUT, VREF, REF), everything else - inputs +IN -IN IN+ IN-, EN, FILTER, NC, unknown - on the left."""
    for nm in names:
        n = _ic_norm(nm)
        if not n or n == "?":
            continue
        if _IC_GROUND.match(n):
            return "bottom"
        if _IC_SUPPLY.match(n):
            return "top"
        if _IC_OUTPUT.match(n):
            return "right"
        return "left"
    return "left"


def ic_side(row):
    """Side of a PINMAP row: an explicit `side` column or `side=<s>` token in Note wins (an unknown word is an error), else ic_default_side."""
    exp = (row or {}).get("side", "").strip().lower() if row else ""
    if not exp and row:
        m = re.search(r"\bside=(\w+)", row.get("Note", ""))
        exp = m.group(1).lower() if m else ""
    if exp and exp not in ("-", "auto"):
        if exp not in IC_SIDES:
            raise ValueError(f"PINMAP side {exp!r} must be one of {IC_SIDES}: {row}")
        return exp
    return ic_default_side(row["Datasheet pin name"], row["SPICE node name"]) if row else "left"


def ic_layout(n, rows_by_pos, title, subtitle="", skip=()):
    """Layout of an N-pin IC block: -> dict(W, H, pins=[dict(k, side, off, exit, l1, l2)], title, subtitle). Pin k (0-based) is
    .SUBCKT node position k+1. Pins of a side keep node order (left/right top to bottom, top/bottom left to right); a pin without
    a PINMAP row goes left with "?" names. Offsets are from the box origin (top left) and on a 10-unit grid."""
    pins = []
    for k in range(n):
        if k in skip:                                   # T-044: omitted by the check-spice report
            continue
        row = rows_by_pos.get(k + 1)
        side = ic_side(row) if row else "left"
        no, nm = (row["Pkg pin no"], row["Datasheet pin name"]) if row else ("?", "?")
        sp = row["SPICE node name"] if row else "?"
        pins.append(dict(k=k, side=side, l1=f"{no} {nm}", l2=f"SP {k + 1} {sp}"))
    by = {sd: [q for q in pins if q["side"] == sd] for sd in IC_SIDES}
    cl, cr, ct, cb = (len(by[sd]) for sd in IC_SIDES)
    rt, rb = (40 if ct else 0), (40 if cb else 0)
    m = max(cl, cr, 1)
    core = 30 * m + 30
    h = rt + rb + core
    lw = max([len(q["l1"]) for q in by["left"]] + [len(q["l2"]) for q in by["left"]] + [0]) * 6.2
    rw = max([len(q["l1"]) for q in by["right"]] + [len(q["l2"]) for q in by["right"]] + [0]) * 6.2
    w = max(lw + rw + 6.2 * max(len(title), len(subtitle)) + 30, IC_PITCH_TB * max(ct, cb) + 20, 120)   # title between the left and right pin names
    w = int(-(-w // 10) * 10)
    g = lambda v: int(round(v / 10.0) * 10)                                  # noqa: E731
    for sd in ("left", "right"):
        c = len(by[sd])
        for i, q in enumerate(by[sd]):
            y = g(rt + (core - 30 * (c - 1)) / 2 + 30 * i)
            q["off"] = (-IC_LEAD if sd == "left" else w + IC_LEAD, y)
    for sd in ("top", "bottom"):
        c = len(by[sd])
        for i, q in enumerate(by[sd]):
            x = g(w / 2 + (i - (c - 1) / 2) * IC_PITCH_TB)
            q["off"] = (x, -IC_LEAD if sd == "top" else h + IC_LEAD)
    for q in pins:
        q["exit"] = IC_EXIT[q["side"]]
    return dict(W=w, H=h, pins=pins, title=title, subtitle=subtitle)


# symbol -> test that places it at every allowed rotation, wires every pin orthogonally and passes the checker (+ negatives);
# a symbol that is not listed here is NOT TESTED and refused by the Sheet. SYMBOLS_INDEX.md is generated from this table.
TESTED = {k: f"tests/test_symbols.py::test_{k}" for k in SYMBOLS}


def index_markdown():
    """docs\\sim\\SYMBOLS_INDEX.md text (generated; `python docs\\sim\\symbols.py --index`)."""
    rows = ["# SYMBOLS_INDEX - library symbols of docs\\sim\\symbols.py (generated, do not edit by hand)", "",
            "Pin offset = (px, py) from the symbol origin at R0 (SVG, y down); absolute pin = origin + rotate(offset); GRID = 1 unit;",
            "rotate: R90 (-py, px), R180 (-px, -py), R270 (py, -px). Exit = side a wire leaves the pin (the pin sits at the end of the lead).",
            "No mirrors. A symbol whose status is not OK is refused by the Sheet.", "",
            "| Symbol | Pins (name offset exit) | Rotations | Special connections | Test | Status |", "|---|---|---|---|---|---|"]
    for k, sym in SYMBOLS.items():
        pins = "; ".join(f"{n} ({o[0]},{o[1]}) {e}" for n, o, e in sym.pins) if sym.pins else sym.dynamic
        t = TESTED.get(k)
        rows.append(f"| {k} | {pins} | {', '.join('R%d' % r for r in sym.rots)} | {sym.special or '-'} | "
                    f"{t or '-'} | {'OK' if t else 'NOT TESTED'} |")
    rows.append(f"| ground (glyph) | T (0,0) D | R0 | {GLYPH['ground']} | tests/test_symbols.py::test_ground | OK |")
    return "\n".join(rows) + "\n"


class Schematic(Sheet):
    def __init__(self, nl, title, w, h):
        super().__init__(nl)
        self.title, self.w, self.h = title, w, h
        self.ds = {}            # (element, terminal index) -> datasheet pin text, e.g. "IN+ (pin 3)" (from the pin map)
        self.centers, self.roles = {}, {}
        self._dots = False
        self.sym_warnings = []  # T-065: facts the symbol code notes while drawing (circuits.py prints them as WARNING lines)

    # ---------------------------------------------------------------- basics
    def pin(self, name, idx, x, y, dx=0, dy=-6, anchor="middle", show=True):
        super().pin(name, idx, x, y)
        if show:
            self.text(x + dx, y + dy, self.nl.nets[self.net_of((name, idx))], 10, GREY, anchor)
            self.pin_label[(name, idx)] = self.nl.nets[self.net_of((name, idx))]

    def outline(self, name, pts):
        """Register the convex outline of a symbol body (leads excluded): no wire may run through it (circuits.py geometry check c)."""
        self.bodies.setdefault(name, []).append([tuple(p) for p in pts])

    def _use(self, kind):
        if kind not in SYMBOLS or kind not in TESTED:
            raise ValueError(f"symbol {kind} is NOT TESTED (docs\\sim\\SYMBOLS_INDEX.md): a library symbol needs an entry and a passing test")

    def _anchor(self, kind, pin, x, y, rot=0):
        """Absolute pin position and exit vector of a library symbol pin: the only source of pin coordinates."""
        sym = SYMBOLS[kind]
        if rot not in sym.rots:
            raise ValueError(f"symbol {kind}: rotation R{rot} is not allowed (allowed: {', '.join('R%d' % r for r in sym.rots)})")
        off, ex = sym.pin(pin)
        rx, ry = rotate(off, rot)
        return (x + rx, y + ry), rotate(EXITS[ex], rot)

    def _place_pin(self, name, idx, kind, pin, x, y, rot=0, dx=0, dy=-6, anchor="middle", show=True):
        (ax, ay), ex = self._anchor(kind, pin, x, y, rot)
        self.pin(name, idx, ax, ay, dx, dy, anchor, show)
        self.pin_exit[(name, idx)] = ex
        return ax, ay

    def _body(self, name, kind, x, y, rot=0):
        for poly in SYMBOLS[kind].outline:
            self.outline(name, [(x + rotate(q, rot)[0], y + rotate(q, rot)[1]) for q in poly])

    def T(self, name, role):
        """Terminal of a drawn op-amp by role (a swapped node order cannot be wired by mistake)."""
        return (name, self.roles[name].index(role))

    def dot(self, x, y):
        self.add(f'<circle cx="{x:g}" cy="{y:g}" r="3.6" fill="{INK}"/>')

    def block(self, x, y, w, h, lines):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f8fafc" stroke="none"/>' +
                 pin_map.dashes_svg(pin_map.round_rect_points(x, y, w, h, 6), 6, 4, GREY, 1.0))
        for k, s in enumerate(lines):
            self.text(x + 10, y + 20 + 15 * k, s, 11, INK, "start", 700 if k == 0 else 400)

    def notes(self, lines, size=11):
        """Free text lines at the bottom left of the sheet (analysis notes)."""
        for k, t in enumerate(lines):
            self.text(20, self.h - 16 * (len(lines) - k) - 6, t, size)

    def ds_label(self, name, idx, x, y, anchor, default=""):
        t = self.ds.get((name, idx), default)
        if t:
            self.text(x, y, t, 10.5, BLUE, anchor, 700)

    # ---------------------------------------------------------------- wires
    def wire(self, a, b, via=()):
        if self.net_of(a) != self.net_of(b):
            raise ValueError(f"wire joins different nets: {a} ({self.net_of(a)}) and {b} ({self.net_of(b)})")
        pts = [self.pin_xy[a], *via, self.pin_xy[b]]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.line(x1, y1, x2, y2)
        self.segments.append((self.net_of(a), pts))
        self.parent[self.find(a)] = self.find(b)

    def route(self, a, b, mode="hv", at=None):
        """Manhattan wire. hv: horizontal first, then vertical; vh: the reverse; zx/zy: via the vertical line x=at / horizontal line y=at."""
        (ax, ay), (bx, by) = self.pin_xy[a], self.pin_xy[b]
        via = {"hv": [(bx, ay)], "vh": [(ax, by)], "zx": [(at, ay), (at, by)], "zy": [(ax, at), (bx, at)]}[mode]
        self.wire(a, b, via=[p for p in via if p not in ((ax, ay), (bx, by))])

    def ground(self, a):
        if a in self.no_ground:         # T-066: the netlist says this pin is not on 0; a symbol here would claim the opposite
            self.violations.append(f"{a[0]} terminal {a[1]}: ground symbol on a ground-group pin whose netlist net is not 0")
        super().ground(a)

    def ground_group(self, name):
        """T-052 K3: ONE ground symbol for every pin of `name` whose PINMAP group is gnd or gnd-r (GND, GND_1, AGND, DGND ...): the
        pins are joined by a bus 10 below the pin line (the exit stub) and the symbol hangs on the leftmost one. The convention resistors of
        `gnd-r` pins are not drawn (circuits.fold_ground_resistors) and nothing is written about them. The pins must sit on one
        edge that exits down. T-066: the netlist decides. A pin whose net is not 0 (sh.no_ground, set by circuits.build_svg together
        with a WARNING) gets no symbol and no bus: it is shown by its net name (byname), the layout wires the rest of that net."""
        pins = sorted((self.pin_xy[a], a) for a in self.pin_xy if a[0] == name and self.groups.get(a) in ("gnd", "gnd-r"))
        if not pins:
            raise ValueError(f"{name}: no pin with a gnd or gnd-r group mark is drawn (PINMAP Note grp=gnd / grp=gnd-r)")
        for (x, y), a in pins:
            if self.pin_exit.get(a) != (0, 1) or y != pins[0][0][1]:
                raise ValueError(f"{name} ground group: {a} must exit down and share one pin line with the others")
        for _, a in pins:
            if a in self.no_ground:
                self.byname(a, 0, 34)
        pins = [p for p in pins if p[1] not in self.no_ground]
        if not pins:
            return
        (x0, y0), first = pins[0]
        for (x, y), a in pins[1:]:
            self.wire(a, first, via=[(x, y0 + 10), (x0, y0 + 10)])
        self.ground(first)

    def byname(self, a, dx=None, dy=None):
        """Long connection shown by net name: dashed stub and a bold tag; the same net name means connected.
        Without dx, dy the stub leaves the element away from its centre."""
        x, y = self.pin_xy[a]
        if dx is None:
            cx, cy = self.centers.get(a[0], (x, y + 1))
            vx, vy = x - cx, y - cy
            dx, dy = (34 if vx >= 0 else -34, 0) if abs(vx) > abs(vy) else (0, 34 if vy >= 0 else -34)
        net = self.nl.nets[self.net_of(a)]
        self.line(x, y, x + dx, y + dy, GREY, 1.4, "4 3")
        self.text(x + dx + (4 if dx >= 0 else -4), y + dy + 4, f"to net {net}", 10.5, BLUE, "start" if dx >= 0 else "end", 700)
        self.named.add(a)

    # ---------------------------------------------------------------- probes (red boxes, same names as the result traces)
    def _probe(self, sig, x, y, targets):
        w = len(sig) * 6.6 + 10
        for tx, ty in targets:          # horizontal / vertical leaders only (T047): straight, or an L from the box edge
            if x <= tx <= x + w:
                self.line(tx, y + 4 if ty > y else y - 11, tx, ty, RED, 1)
            elif y - 11 <= ty <= y + 4:
                self.line(x + w if tx > x + w else x, ty, tx, ty, RED, 1)
            else:
                ex = x + w if tx > x + w else x
                self.line(ex, y - 4, tx, y - 4, RED, 1)
                self.line(tx, y - 4, tx, ty, RED, 1)
        self.tag(x, y, sig)
        self.probes.add(sig.lower())

    def probe_node(self, sig, a, dx=14, dy=-22):
        info = signal_info(self.nl, sig)
        if info.get("error") or info["kind"] != "V" or len(info["nets"]) != 1 or info["nets"][0] != self.net_of(a):
            raise ValueError(f"probe {sig} does not measure net {self.net_of(a)} (terminal {a})")
        x, y = self.pin_xy[a]
        self._probe(sig, x + dx, y + dy, [(x, y)])
        self.probed_nets.add(self.net_of(a))

    def probe_diff(self, sig, a, b, dx=14, dy=-22):
        """V(a,b): one red box with a leader to each of the two nodes."""
        info = signal_info(self.nl, sig)
        if info.get("error") or info["kind"] != "V" or info["nets"] != [self.net_of(a), self.net_of(b)]:
            raise ValueError(f"probe {sig} does not measure nets {self.net_of(a)},{self.net_of(b)}")
        (x, y), (x2, y2) = self.pin_xy[a], self.pin_xy[b]
        self._probe(sig, x + dx, y + dy, [(x, y), (x2, y2)])
        self.probed_nets.update(info["nets"])

    def probe_current(self, sig, name, x, y):
        info = signal_info(self.nl, sig)
        if info.get("error") or info["kind"] != "I" or info["pin"] is not None or info["elem"] != name:
            raise ValueError(f"probe {sig} is not the current of element {name}")
        cx, cy = self.centers.get(name, (x, y))
        self._probe(sig, x, y, [(cx, cy)])

    def probe_pin(self, sig, a, dx=14, dy=-22):
        """I(X1:pin): red box with a leader to that terminal."""
        info = signal_info(self.nl, sig)
        if info.get("error") or info["kind"] != "I" or info["elem"] != a[0] or info["pin"] != a[1]:
            raise ValueError(f"probe {sig} is not the current into terminal {a}")
        x, y = self.pin_xy[a]
        self._probe(sig, x + dx, y + dy, [(x, y)])

    # ---------------------------------------------------------------- junction dots
    def junction_dots(self):
        """A dot where the wires of one net meet in a T or cross-junction (>= 3 wire ends, or an end on the inside of a wire)."""
        if self._dots:
            return
        self._dots = True

        def on(p, a, b, tol=0.01):
            (x, y), (x1, y1), (x2, y2) = p, a, b
            if min(x1, x2) - tol > x or x > max(x1, x2) + tol or min(y1, y2) - tol > y or y > max(y1, y2) + tol:
                return False
            return abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) <= tol * max(1.0, math.hypot(x2 - x1, y2 - y1))
        by_net = {}
        for net, pts in self.segments:
            by_net.setdefault(net, []).extend(zip(pts, pts[1:]))
        seen = set()
        for net, segs in by_net.items():
            for p in sorted({e for s in segs for e in s}):
                ends = sum(1 for s in segs if p in s)
                inner = sum(1 for s in segs if p not in s and on(p, *s))
                if (ends + inner >= 3 or (inner and ends)) and (net, p) not in seen:
                    seen.add((net, p))
                    self.dot(*p)

    def finish(self):
        self.junction_dots()
        return super().finish()

    # ---------------------------------------------------------------- two-terminal symbols
    def _two(self, name, x, y, rot, body, label, note, kind, note_col=ORANGE):
        """Common frame: leads to the table pins (+-40 along the symbol axis), body drawn in local (u, v) coordinates."""
        self._use(kind)
        if rot not in SYMBOLS[kind].rots:
            raise ValueError(f"symbol {kind}: rotation R{rot} is not allowed")
        self.comp(name)
        f = lambda u, v: (x + rotate((u, v), rot)[0], y + rotate((u, v), rot)[1])   # noqa: E731
        self.centers[name] = (x, y)
        body(f)
        self._body(name, kind, x, y, rot)
        lab = (0, -6, "middle") if rot in (0, 180) else (10, 4, "start")
        self._place_pin(name, 0, kind, 0, x, y, rot, *lab)
        self._place_pin(name, 1, kind, 1, x, y, rot, *lab)
        if rot in (0, 180):
            self.text(x, y + 28, label, 11, INK, "middle", 700)
            if note:
                self.text(x, y + 41, note, 10, note_col, "middle")
        else:
            self.text(x + 16, y - 2, label, 11, INK, "start", 700)
            if note:
                self.text(x + 16, y + 12, note, 10, note_col)

    def _seg(self, f, u1, v1, u2, v2, w=1.8):
        (x1, y1), (x2, y2) = f(u1, v1), f(u2, v2)
        self.line(x1, y1, x2, y2, INK, w)

    def resistor(self, name, x, y, vertical=False, flip=False, note="", unit="ohm", rot=None):
        c = self.nl.comps[name]

        def body(f):
            pts = " ".join("%g,%g" % f(u, v) for u, v in ((-22, -8), (22, -8), (22, 8), (-22, 8)))
            self.add(f'<polygon points="{pts}" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
            self._seg(f, -40, 0, -22, 0)
            self._seg(f, 22, 0, 40, 0)
        self._two(name, x, y, rot_of(vertical, flip, rot), body, f"{name} {c['value']} {unit}".strip(), note, "resistor")

    def capacitor(self, name, x, y, vertical=False, flip=False, note="", rot=None):
        c = self.nl.comps[name]

        def body(f):
            self._seg(f, -40, 0, -5, 0)
            self._seg(f, 5, 0, 40, 0)
            self._seg(f, -5, -14, -5, 14, 2.4)
            self._seg(f, 5, -14, 5, 14, 2.4)
        self._two(name, x, y, rot_of(vertical, flip, rot), body, f"{name} {c['value']} F", note, "capacitor")

    def inductor(self, name, x, y, vertical=False, flip=False, note="", rot=None):
        c = self.nl.comps[name]

        def body(f):
            self._seg(f, -40, 0, -24, 0)
            self._seg(f, 24, 0, 40, 0)
            pts = []
            for k in range(3):
                for t in range(0, 13):
                    a = math.pi - math.pi * t / 12
                    pts.append(f(-16 + 16 * k + 8 * math.cos(a), -8 * math.sin(a)))
            d = "M " + " L ".join("%.1f %.1f" % p for p in pts)
            self.add(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="1.8"/>')
        self._two(name, x, y, rot_of(vertical, flip, rot), body, f"{name} {c['value']} H", note, "inductor")

    def diode(self, name, x, y, vertical=False, flip=False, note="", rot=None):
        """Anode = terminal 0, cathode = terminal 1."""
        c = self.nl.comps[name]

        def body(f):
            pts = " ".join("%g,%g" % f(u, v) for u, v in ((-8, -10), (-8, 10), (8, 0)))
            self.add(f'<polygon points="{pts}" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
            self._seg(f, 8, -10, 8, 10, 2.4)
            self._seg(f, -40, 0, -8, 0)
            self._seg(f, 8, 0, 40, 0)
        self._two(name, x, y, rot_of(vertical, flip, rot), body, f"{name} {c['value']}", note, "diode")

    # ---------------------------------------------------------------- sources (vertical)
    def vsource(self, name, x, y, desc=None, note="", side="right", flip=False, swap_marks=None):
        """Polarity marks (T-063, T-065). swap_marks: None (default) = rule: a plain negative DC value (V(n+) - V(n-) < 0) prints `+` at
        the n- terminal side and `-` at the n+ side, anything else is drawn as before (a value that is neither a number nor a waveform
        gives one sym_warnings entry); True = always swapped; False = never. Only the two characters change place: positions,
        pins and symbol direction stay. The label keeps the netlist value with its sign."""
        self._use("vsource")
        c = self.comp(name)
        self.centers[name] = (x, y)
        s = -1 if flip else 1
        if swap_marks is None:
            swap_marks, warn = source_polarity(c["value"])
            if warn:
                self.sym_warnings.append(f"{name}: {warn}")
        up, down = ("-", "+") if swap_marks else ("+", "-")
        rot = 180 if flip else 0
        self.add(f'<circle cx="{x}" cy="{y}" r="17" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
        self._body(name, "vsource", x, y, rot)
        self.text(x, y - 3 * s, up, 12, INK, "middle", 700)
        self.text(x, y + 13 * s, down, 12, INK, "middle", 700)
        self.line(x, y - 40, x, y - 17)
        self.line(x, y + 17, x, y + 40)
        self._place_pin(name, 0, "vsource", 0, x, y, rot, 8, 4, "start")
        self._place_pin(name, 1, "vsource", 1, x, y, rot, 8, 4, "start")
        self._src_text(name, x, y, side, desc or describe_source("V", c["value"]), note)

    def isource(self, name, x, y, desc=None, note="", side="right", flip=False):
        """Current flows through the source from terminal 0 to terminal 1 (arrow)."""
        self._use("isource")
        c = self.comp(name)
        self.centers[name] = (x, y)
        s = -1 if flip else 1
        rot = 180 if flip else 0
        self.add(f'<circle cx="{x}" cy="{y}" r="17" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
        self._body(name, "isource", x, y, rot)
        self.line(x, y - 9 * s, x, y + 6 * s)
        self.add(f'<polygon points="{x - 5},{y + 4 * s} {x + 5},{y + 4 * s} {x},{y + 12 * s}" fill="{INK}"/>')
        self.line(x, y - 40, x, y - 17)
        self.line(x, y + 17, x, y + 40)
        self._place_pin(name, 0, "isource", 0, x, y, rot, 8, 4, "start")
        self._place_pin(name, 1, "isource", 1, x, y, rot, 8, 4, "start")
        self._src_text(name, x, y, side, desc or describe_source("I", c["value"]), note)

    def _src_text(self, name, x, y, side, desc, note):
        tx, an = (x + 26, "start") if side == "right" else (x - 26, "end")
        self.text(tx, y - 8, name, 11, INK, an, 700)
        self.text(tx, y + 5, desc, 10.5, INK, an)
        if note:
            self.text(tx, y + 18, note, 10, ORANGE, an)

    # ---------------------------------------------------------------- op-amp triangle
    def opamp(self, name, x, y, note="", roles=OPAMP_ROLES):
        """roles = role of each netlist node index, e.g. TI order INP INN VCC VEE OUT; ST order INN INP OUT VCC VEE.
        Printed pin names (blue) come from the pin map (sh.ds) or default to IN+ IN- V+ V- OUT."""
        self._use("opamp")
        c = self.comp(name)
        if sorted(roles) != sorted(OPAMP_ROLES) or len(c["nodes"]) != 5:
            raise ValueError(f"{name}: an op-amp symbol needs 5 terminals with the roles {OPAMP_ROLES}")
        self.roles[name] = list(roles)
        self.centers[name] = (x + 55, y)
        self.add(f'<polygon points="{x},{y - 55} {x},{y + 55} {x + 110},{y}" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        self._body(name, "opamp", x, y)
        lead = {"INP": (x, y - 28), "INN": (x, y + 28), "VCC": (x + 45, y - 27), "VEE": (x + 45, y + 27), "OUT": (x + 110, y)}
        lab = {"INP": (-4, 3, "end"), "INN": (-4, 3, "end"), "VCC": (6, -8, "start"), "VEE": (6, 16, "start"), "OUT": (0, -7, "middle")}
        for k, role in enumerate(roles):
            (px, py), _ = self._anchor("opamp", role, x, y)
            self.line(px, py, *lead[role])
            self._place_pin(name, k, "opamp", role, x, y, 0, *lab[role])
        self.text(x + 8, y - 24, "+", 12, INK, "start", 700)
        self.text(x + 8, y + 36, "-", 14, INK, "start", 700)
        self.text(x + 34, y + 4, name, 12, INK, "start", 700)
        self.text(x + 34, y + 17, f"model {c['value']}", 9.5, GREY)
        tags = {"INP": (x - 29, y - 36, "end"), "INN": (x - 29, y + 44, "end"), "VCC": (x + 53, y - 96, "start"),
                "VEE": (x + 53, y + 108, "start"), "OUT": (x + 138, y + 16, "start")}
        for k, role in enumerate(roles):
            tx, ty, an = tags[role]
            self.ds_label(name, k, tx, ty, an, ROLE_TEXT[role])
        order = " ".join({"INP": "IN+", "INN": "IN-", "VCC": "VCC/V+", "VEE": "VEE/V-", "OUT": "OUT"}[r] for r in roles)
        self.text(x, y + 126, f"model node order (1..5): {order}", 9.5, GREY)
        if note:
            self.text(x, y + 142, note, 10, ORANGE)

    # ---------------------------------------------------------------- transistors
    def bjt(self, name, x, y, note=""):
        """C (top), B (left), E (bottom); a fourth node (substrate) gets a pin on the right. PNP when .model says PNP."""
        self._use("bjt")
        c = self.comp(name)
        self.centers[name] = (x + 15, y)
        pnp = self.nl.model_types.get(c["value"].upper()) == "PNP"
        self._body(name, "bjt", x, y)
        self.line(x, y - 20, x, y + 20, w=2.8)
        self.line(x - 40, y, x, y)
        self.line(x, y - 9, x + 30, y - 30)
        self.line(x + 30, y - 30, x + 30, y - 50)
        self.line(x, y + 9, x + 30, y + 30)
        self.line(x + 30, y + 30, x + 30, y + 50)
        if pnp:
            self.add(f'<polygon points="{x + 7},{y + 11} {x + 17},{y + 13} {x + 11},{y + 21}" fill="{INK}"/>')
        else:
            self.add(f'<polygon points="{x + 30},{y + 30} {x + 20},{y + 28} {x + 25},{y + 20}" fill="{INK}"/>')
        self._place_pin(name, 0, "bjt", "C", x, y, 0, 8, 4, "start")
        self._place_pin(name, 1, "bjt", "B", x, y, 0, 0, -6)
        self._place_pin(name, 2, "bjt", "E", x, y, 0, 8, 4, "start")
        if len(c["nodes"]) == 4:
            self.line(x + 14, y, x + 56, y)
            self._place_pin(name, 3, "bjt", "S", x, y, 0, 0, -6)
        for k, (tx, ty, an) in enumerate(((x + 38, y - 52, "start"), (x - 44, y - 12, "end"), (x + 38, y + 62, "start"))):
            self.ds_label(name, k, tx, ty, an)
        self.text(x + 40, y + 2, f"{name} {c['value']}" + (" (PNP)" if pnp else " (NPN)"), 11, INK, "start", 700)
        if note:
            self.text(x + 40, y + 16, note, 10, ORANGE)

    def mosfet(self, name, x, y, note=""):
        """D (top), G (left), S (bottom). The body (bulk) is joined to the source INSIDE the symbol when the netlist ties
        body = source: no body pin to route, terminal 3 sits on the source pin. A body on its own net gets a pin on the right
        (not joined to the source) that is wired like any other terminal. PMOS when .model says PMOS."""
        self._use("mosfet")
        c = self.comp(name)
        self.centers[name] = (x + 18, y)
        pmos = self.nl.model_types.get(c["value"].upper()) == "PMOS"
        nodes = c["nodes"]
        tied = len(nodes) == 4 and key(nodes[3]) == key(nodes[2])
        self._body(name, "mosfet", x, y)
        self.line(x, y - 30, x, y + 30, w=2.6)
        self.line(x - 14, y - 24, x - 14, y + 24, w=2.6)
        self.line(x - 14, y, x - 50, y)
        for yy in (-24, 24):
            self.line(x, y + yy, x + 36, y + yy)
        self.line(x + 36, y - 24, x + 36, y - 60)
        self.line(x + 36, y + 24, x + 36, y + 60)
        if len(nodes) == 4 and not tied:
            self.line(x, y, x + 60, y)                    # body on its own net: not joined to the source
        else:
            self.line(x, y, x + 36, y)                    # body joined to the source inside the symbol
            self.line(x + 36, y, x + 36, y + 24)
        tip = (x + 8, x + 22) if not pmos else (x + 22, x + 8)
        self.add(f'<polygon points="{tip[1]},{y - 4} {tip[0]},{y} {tip[1]},{y + 4}" fill="{INK}"/>')
        self._place_pin(name, 0, "mosfet", "D", x, y, 0, show=False)
        self._place_pin(name, 1, "mosfet", "G", x, y, 0, show=False)
        self._place_pin(name, 2, "mosfet", "S", x, y, 0, show=False)
        if len(nodes) == 4:
            if tied:
                self._place_pin(name, 3, "mosfet", "S", x, y, 0, show=False)      # same point as the source pin
                self.parent[self.find((name, 3))] = self.find((name, 2))
            else:
                self._place_pin(name, 3, "mosfet", "B", x, y, 0, 6, -6, "start")
        D, G, S = nodes[:3]
        self.text(x + 44, y - 66, f"D  (net {D})", 10.5, GREY)
        self.ds_label(name, 0, x + 44, y - 53, "start", "D")
        self.text(x - 56, y - 22, f"G  (net {G})", 10.5, GREY, "end")
        self.ds_label(name, 1, x - 56, y - 9, "end", "G")
        self.text(x + 44, y + 74, f"S  (net {S})" + ("  = body" if tied else ""), 10.5, GREY)
        self.ds_label(name, 2, x + 44, y + 87, "start", "S")
        self.pin_label.update({(name, 0): D, (name, 1): G, (name, 2): S})
        self.text(x - 6, y + 122, f"{name} = {'subckt' if c['kind'] == 'X' else 'model'} {c['value']}", 11, INK, "middle", 700)
        if note:
            self.text(x - 6, y + 136, note, 10, GREY, "middle")

    # ---------------------------------------------------------------- generic subcircuit box
    def subckt(self, name, x, y, w=150, note=""):
        """Box with the terminals split over the left and right edge in netlist order (top to bottom)."""
        self._use("subckt")
        c = self.comp(name)
        n = len(c["nodes"])
        h, pins = subckt_pins(n, w)
        nl_ = (n + 1) // 2
        self.centers[name] = (x + w / 2, y + h / 2)
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        self.outline(name, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        for k, (pn, (ox, oy), ex) in enumerate(pins):
            left = k < nl_
            px, py = x + ox, y + oy
            self.line(px, py, x if left else x + w, py)
            self.pin(name, k, px, py, 0, -6)
            self.pin_exit[(name, k)] = EXITS[ex]
            self.text(x + 6 if left else x + w - 6, py + 4, str(k + 1), 9, GREY, "start" if left else "end")
            self.ds_label(name, k, px + (-4 if left else 4), py + 14, "end" if left else "start")
        self.text(x + w / 2, y + 18, name, 12, INK, "middle", 700)
        self.text(x + w / 2, y + 32, f"subckt {c['value']}", 10, GREY, "middle", italic=True)
        if note:
            self.text(x + w / 2, y + h + 16, note, 10, ORANGE, "middle")

    # ---------------------------------------------------------------- generic IC block from PINMAP rows (T049)
    def icblock(self, name, x, y, part=None, note=""):
        """N-pin IC box from the PINMAP rows of --pin-map (sh.pin_rows): no code per part, a new part is a new PINMAP row. Pin k of
        the netlist element is .SUBCKT node position k+1. Inside the box: the part name with its document page and per pin the
        datasheet pin number + name (blue) and the SPICE node (orange); outside at the pin: the testbench net."""
        self._use("icblock")
        c = self.comp(name)
        part = part or self.parts.get(name, c["value"])
        rows = {int(r[".SUBCKT node position"]): r for r in self.pin_rows if r["Part"] == part and r[".SUBCKT node position"].isdigit()}
        doc = next((f"{r['Doc (D<nn>)']} p.{r['Page']}" for r in rows.values() if "?" not in (r["Doc (D<nn>)"], r["Page"])), "")
        skip = {k for n_, k in self.omitted if n_ == name}
        lay = ic_layout(len(c["nodes"]), rows, f"{name} = {part}", f"DS {doc}" if doc else "DS ? (document not read yet)", skip)
        w, h = lay["W"], lay["H"]
        self.centers[name] = (x + w / 2, y + h / 2)
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#fff" stroke="{INK}" stroke-width="2"/>')
        self.outline(name, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        self.text(x + w / 2, y + h / 2 - 2, lay["title"], 12, INK, "middle", 700)
        self.text(x + w / 2, y + h / 2 + 12, lay["subtitle"], 10, GREY, "middle")
        if note:
            self.text(x + w / 2, y + h + 16 + (IC_LEAD if any(q["side"] == "bottom" for q in lay["pins"]) else 0), note, 10, ORANGE, "middle")
        for q in lay["pins"]:
            px, py = x + q["off"][0], y + q["off"][1]
            sd = q["side"]
            ex, ey = x if sd == "left" else x + w if sd == "right" else px, y if sd == "top" else y + h if sd == "bottom" else py
            self.line(px, py, ex, ey)
            lab = {"left": (-4, -6, "end"), "right": (4, -6, "start"), "top": (6, -4, "start"), "bottom": (6, 12, "start")}[sd]
            self.pin(name, q["k"], px, py, *lab)
            self.pin_exit[(name, q["k"])] = EXITS[q["exit"]]
            if sd in ("left", "right"):
                tx, an = (x + 6, "start") if sd == "left" else (x + w - 6, "end")
                self.text(tx, py - 1, q["l1"], 10.5, BLUE, an, 700)
                self.text(tx, py + 11, q["l2"], 9, ORANGE, an)
            else:
                ty = y + 14 if sd == "top" else y + h - 24
                self.text(px, ty, q["l1"], 10.5, BLUE, "middle", 700)
                self.text(px, ty + 12, q["l2"], 9, ORANGE, "middle")


if __name__ == "__main__":
    if sys.argv[1:] == ["--index"]:
        pathlib.Path(__file__).with_name("SYMBOLS_INDEX.md").write_text(index_markdown(), encoding="utf-8")
        print("wrote SYMBOLS_INDEX.md")
    else:
        print("usage: python docs\\sim\\symbols.py --index")

"""Draw the circuit schematic of a QSPICE testbench from its .cir netlist (CLAUDE.md Figures rule 1; T027, T028).

  python docs\sim\circuits.py <tb>.cir --out <dir> --layout <tb dir>\circuit_layout.py [--pin-map <module>\FACTS.md]
                               [--part XU1=MPN ...] [--date YYYY-MM-DD]
  python docs\sim\circuits.py <tb>.cir --draft <layout.py>          first-draft layout script, then edit it by hand
  python docs\sim\circuits.py <tb>.cir --layout <layout.py> --check-only     run every check, write nothing (no --out)

Writes <dir>\circuit.svg (source) and <dir>\circuit.png (view, PyMuPDF). Exit 0 = drawn and verified, 1 = verification
failed (every violation is printed, nothing is written), 2 = the netlist, a layout script or an option cannot be used, or a
geometry check of a hand layout failed (T047; every error is printed, nothing is written).

* The netlist is PARSED (R C L V I D Q M X; .subckt bodies skipped; .param/.include noted or ignored; .model types, .save,
  .meas, .tran, .step noted). An element letter that is not supported raises an error: it is never skipped.
* FINAL FIGURE = hand layout: a layout script written by the module agent (docs\sim\<tb>\circuit_layout.py), a file that
  defines layout(sh, nl) and calls the classic symbols of docs\sim\symbols.py at absolute coordinates (resistor, capacitor,
  inductor, diode, vsource, isource, opamp, bjt, mosfet, subckt; rot 0/90/180/270), wires with Manhattan helpers (wire, route),
  ground, net-name flags (byname) and red probe boxes (probe_node, probe_diff, probe_current, probe_pin); junction dots are
  automatic. Optional TITLE, WIDTH, HEIGHT. --draft writes a starting script (every element placed, net-name flags instead of
  wires, probes) to edit.
* Without --layout (or with a grid-hints .json) the old automatic layout runs: a first DRAFT only, marked "automatic DRAFT,
  not a final figure" in the footer. Hints {"R_SENSE": {"row": 0, "col": 2, "rot": 180}} move elements on its grid.
* finish() verifies: every netlist element is drawn exactly once with all its terminals; nothing is drawn that is not in the
  netlist; every net has >= 2 terminals (or is a probe or ground); all terminals of a net are connected by a wire, a ground
  symbol or the same net name; every .save signal has a probe label.
* Geometry checks of a hand layout (Sheet.geometry(), run after finish(), T047): (a) every wire, probe leader and label line is
  horizontal or vertical (tolerance 0.01; only symbol glyphs may have diagonal strokes); (b) every pin: the net label printed at
  the pin, the net of every wire touching the pin point and the netlist net agree; a wire end must sit on a pin of its net; wires
  of different nets neither overlap nor touch; (c) no wire runs through the body of any element (convex outline, 1 unit
  inside the edge) and no wire passes through a pin of another net; (d) overlapping text boxes (width = 0.55 x size x characters)
  give a WARNING only. The last line of the run counts the checks.
* Terminal names: with --pin-map every subcircuit instance gets DS / SP / TB boxes (docs\\sim\\pin_map.py; the Part key is the
  .subckt name unless --part XU1=MPN); without it TB boxes only and the footer says "pin map: none".
* Check-spice report (T-044, with --pin-map): the ports of every X instance come from the machine-readable JSON of
  <model>.check.md (CHECK_SPICE_JSON_BEGIN/END), next to the model file that defines the .subckt. Report missing, JSON unreadable or
  model SHA-256 different from the report -> error, no figure (exit 2). Drawn: ports of class BAĞLI and YALNIZ-OKUNUR, and a
  KULLANILMIYOR port whose testbench net carries another element (drawn with its real netlist connection, legend note).
  A KULLANILMIYOR port with nothing else on its net is not drawn and is listed under the legend. A PINMAP row whose Note holds
  `draw=no` (engineer decision) (or `grp=dummy`) is never drawn and gets no legend line (T-054). Nothing is shorted or merged.
  The title starts with "Simülasyon şeması"; the footer names model file, report path and short SHA-256. --no-check-report
  (legacy fixtures only) skips the report: WARNING, footer "check-spice report: NOT USED", title unchanged.
* Footer: testbench file, SHA-256 of the .cir and of every referenced model file, date (--date, default today), pin map, label.
  No repository state is read. Same input and options -> same bytes.
"""

SKILL_VERSION = "3.0.0"
import argparse
import datetime
import hashlib
import importlib.util
import json
import math
import pathlib
import re
import sys

import pymupdf

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pin_map  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ALLOWED = "RCLVIDQMX"
GROUND = "0"
INK, GREY, BLUE, RED = "#0f172a", "#64748b", "#0369a1", "#b91c1c"
FONT = "Segoe UI, Arial, sans-serif"
MARGIN, PITCH, ROW_MAX = 30, 26, 5
DIRS = {(-1, 0): "left", (1, 0): "right", (0, -1): "up", (0, 1): "down"}
STUB_MIN = 10.0                       # T049: minimum straight run of a wire from a pin (one grid step of the layouts; clear of the 2.6 pin dot and the 3.6 junction dot)
AXIS_TOL, BODY_MARGIN = 0.01, 1.0     # T047: diagonal tolerance; a wire may graze the edge of a body, not enter it
ROLES = {"V": ["+", "-"], "I": ["+", "-"], "D": ["A", "K"], "Q": ["C", "B", "E", "S"], "M": ["D", "G", "S", "B"],
         "R": ["1", "2"], "C": ["1", "2"], "L": ["1", "2"]}


class NetlistError(ValueError):
    pass


class GeometryError(ValueError):
    """Geometry check errors of a hand layout (T047): .errors = messages, .warnings = text-overlap warnings."""

    def __init__(self, errors, warnings=()):
        super().__init__("; ".join(errors))
        self.errors, self.warnings = list(errors), list(warnings)


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def key(net):
    """QSPICE net names are case-insensitive."""
    return net.upper()


def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- check-spice report (T-044)
REPORT_BEGIN, REPORT_END = "<!-- CHECK_SPICE_JSON_BEGIN -->", "<!-- CHECK_SPICE_JSON_END -->"
DRAWN_CLASSES = ("BAĞLI", "YALNIZ-OKUNUR")
UNUSED_CLASS = "KULLANILMIYOR"
TITLE_PREFIX = "Simülasyon şeması: "
NOT_PHYSICAL = "Bu şema fiziksel devre ya da KiCad şeması değildir: simülasyonda kullanılan modele ve testbench'e göre çizilmiştir."


class ReportError(NetlistError):
    """check-spice report missing, unreadable, or not matching the model (T-044 K4): no figure is drawn."""


def model_paths(nl):
    """[(as written in .include, resolved Path)] of the referenced model files."""
    out = []
    for m in nl.models:
        p = pathlib.Path(m.replace("\\", "/"))
        out.append((m, p if p.is_absolute() else nl.path.parent / p))
    return out


def load_report(nl, name, comp):
    """Check-spice report of the model that defines the .subckt of instance `name`.
    -> dict(path, model, sha, ports=[{name, position, cls}]); ReportError when it cannot be trusted (no guessing)."""
    sub = comp["value"]
    pat = re.compile(r"^\s*\.subckt\s+" + re.escape(sub) + r"(\s|$)", re.I | re.M)
    model = next((p for _, p in model_paths(nl) if p.is_file() and pat.search(p.read_text(encoding="utf-8", errors="replace"))), None)
    if model is None:
        raise ReportError(f"{name}: no included model file defines .subckt {sub}; no check-spice report can be matched")
    rpath = model.with_name(model.stem + ".check.md")
    if not rpath.is_file():
        raise ReportError(f"{name}: check-spice report {rpath} is missing (run toolbox\\check-spice\\check_spice.py on {model.name}); no figure is drawn")
    text = rpath.read_text(encoding="utf-8")
    if REPORT_BEGIN not in text or REPORT_END not in text:
        raise ReportError(f"{rpath}: no {REPORT_BEGIN} ... {REPORT_END} block")
    block = text.split(REPORT_BEGIN, 1)[1].split(REPORT_END, 1)[0]
    block = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", block.strip())
    try:
        data = json.loads(block)
        ports = [dict(name=q["name"], position=int(q["position"]), cls=q["cls"]) for q in data["ports"]]
        rsha, rsub = data["model_sha256"], data["subckt"]
    except (ValueError, KeyError, TypeError) as e:
        raise ReportError(f"{rpath}: JSON block unreadable ({type(e).__name__}: {e})")
    if sha256(model) != rsha:
        raise ReportError(f"{rpath}: model SHA-256 differs (report {rsha[:12]}, file {sha256(model)[:12]}); run check_spice.py again")
    if rsub.upper() != sub.upper():
        raise ReportError(f"{rpath}: report is for .subckt {rsub}, the instance {name} uses {sub}")
    if [q["position"] for q in ports] != list(range(1, len(comp["nodes"]) + 1)):
        raise ReportError(f"{rpath}: {len(ports)} ports, instance {name} has {len(comp['nodes'])} nodes")
    return dict(path=rpath, model=model, sha=rsha, ports=ports)


def port_plan(nl, name, comp, rep, rows=()):
    """Per terminal index: dict(port, pos, cls, connected, draw, unused, reason, group). reason "pinmap": the engineer's decision
    `draw=no` in the Note cell of the port's PINMAP row (T-044 follow-up, 2026-10-30): never drawn, whatever the model does with
    it. reason "dummy": `grp=dummy` (T-052 K1d) without `draw=no`: never drawn, no legend line. Otherwise a KULLANILMIYOR port is
    drawn when its testbench net carries a terminal of another element (or is ground), with that real connection; if not it is
    omitted (reason "unused"). group = pin_map.group_of(Note) ("" = normal pin); the plan only carries it, the layout draws the
    ground group with Schematic.ground_group (T-052 K3)."""
    terms, plan = nl.terminals(), {}
    notes = {int(r[".SUBCKT node position"]): r.get("Note", "") for r in rows if r[".SUBCKT node position"].isdigit()}
    for i, q in enumerate(rep["ports"]):
        net = key(comp["nodes"][i])
        connected = net == GROUND or any(t[0] != name for t in terms.get(net, []))
        unused = q["cls"] == UNUSED_CLASS
        note = notes.get(q["position"], "")
        group = pin_map.group_of(note)
        decided = bool(re.search(r"\bdraw=no\b", note))
        dummy = group == "dummy"
        plan[i] = dict(port=q["name"], pos=q["position"], cls=q["cls"], connected=connected, unused=unused, group=group,
                       draw=not decided and not dummy and (not unused or connected),
                       reason="pinmap" if decided else "dummy" if dummy else "unused")
    return plan


def fold_ground_resistors(nl, name, plan):
    """T-052 K3: the convention resistor of a `grp=gnd-r` port (testbench net -> R -> ground) is not drawn; the port goes to the
    ground symbol. -> (R element names left out of the drawing, nets that count as ground). Only an R whose other end is ground
    and a net that carries nothing but gnd/gnd-r pins of `name` and such resistors is folded; anything else stays drawn."""
    terms, comps = nl.terminals(), nl.comps
    group_of_pin = {(name, i): pl["group"] for i, pl in plan.items()}
    folded, nets = set(), set()
    for i, pl in plan.items():
        if pl["group"] != "gnd-r":
            continue
        net = key(comps[name]["nodes"][i])
        if net == GROUND:
            continue
        rs = [t[0] for t in terms.get(net, []) if t[0] != name and comps[t[0]]["kind"] == "R"
              and [key(n) for n in comps[t[0]]["nodes"]].count(GROUND) == 1]
        rest = [t for t in terms.get(net, []) if t[0] not in rs and group_of_pin.get(t) not in ("gnd", "gnd-r")]
        if rs and not rest:
            folded.update(rs)
            nets.add(net)
    return folded, nets


def ground_pin_status(nl, name, plan, folded_nets):
    """T-066: the netlist decides whether a gnd / gnd-r pin gets the ground symbol. -> {terminal index: "ok" | "net" | "floating"}.
    ok = the pin's net is 0, or (gnd-r) a net folded into ground by fold_ground_resistors; floating = no other element on the net;
    net = any other net. The `grp=` mark only says which pins belong to the ground group, it claims no connection."""
    terms, comps, out = nl.terminals(), nl.comps, {}
    for i, pl in plan.items():
        if pl["group"] not in ("gnd", "gnd-r"):
            continue
        k = key(comps[name]["nodes"][i])
        if k == GROUND or (pl["group"] == "gnd-r" and k in folded_nets):
            out[i] = "ok"
        elif all(t == (name, i) for t in terms.get(k, [])):
            out[i] = "floating"
        else:
            out[i] = "net"
    return out


def shown_path(p):
    try:
        return str(pathlib.Path(p).resolve().relative_to(pathlib.Path.cwd().resolve()))
    except ValueError:
        return str(p)


# ---------------------------------------------------------------- geometry helpers (T047)
def on_segment(p, a, b, tol=AXIS_TOL):
    """True when point p lies on the segment a-b (ends included)."""
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if min(x1, x2) - tol > x or x > max(x1, x2) + tol or min(y1, y2) - tol > y or y > max(y1, y2) + tol:
        return False
    return abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) <= tol * max(1.0, math.hypot(x2 - x1, y2 - y1))


def collinear_overlap(a, b, c, d, tol=AXIS_TOL):
    """Axis-aligned segments a-b and c-d on one line with an overlap longer than 1 unit."""
    if abs(a[0] - b[0]) <= tol and abs(c[0] - d[0]) <= tol and abs(a[0] - c[0]) <= tol:
        return min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1])) > 1
    if abs(a[1] - b[1]) <= tol and abs(c[1] - d[1]) <= tol and abs(a[1] - c[1]) <= tol:
        return min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0])) > 1
    return False


def clip_inside(a, b, poly, margin):
    """Part of segment a-b that lies inside the convex polygon shrunk by `margin` (Liang-Barsky); None when shorter than 0.5."""
    cx, cy = sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    t0, t1 = 0.0, 1.0
    for v1, v2 in zip(poly, poly[1:] + poly[:1]):
        ex, ey = v2[0] - v1[0], v2[1] - v1[1]
        ln = math.hypot(ex, ey)
        nx, ny = -ey / ln, ex / ln
        if nx * (cx - v1[0]) + ny * (cy - v1[1]) < 0:
            nx, ny = -nx, -ny
        d0 = nx * (a[0] - v1[0]) + ny * (a[1] - v1[1]) - margin
        d1 = nx * (b[0] - v1[0]) + ny * (b[1] - v1[1]) - margin
        if d0 <= 0 and d1 <= 0:
            return None
        if d0 < 0:
            t0 = max(t0, d0 / (d0 - d1))
        elif d1 < 0:
            t1 = min(t1, d0 / (d0 - d1))
    if t0 >= t1 or (t1 - t0) * math.hypot(b[0] - a[0], b[1] - a[1]) < 0.5:
        return None
    return ((a[0] + t0 * (b[0] - a[0]), a[1] + t0 * (b[1] - a[1])), (a[0] + t1 * (b[0] - a[0]), a[1] + t1 * (b[1] - a[1])))


# ---------------------------------------------------------------- netlist
class Netlist:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.comps = {}                       # name -> dict(kind, nodes, value), netlist order
        self.saves, self.steps, self.meas, self.tran, self.models = [], [], [], None, []
        self.nets = {}                        # net key -> display name (first spelling)
        self.subckts, self.model_types = {}, {}   # SUBCKT NAME -> [node names]; MODEL NAME -> TYPE (NPN, PMOS ...)
        lines = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            ln = raw.split(";")[0].strip()
            if not ln or ln.startswith("*"):
                continue
            if ln.startswith("+") and lines:
                lines[-1] += " " + ln[1:].strip()
            else:
                lines.append(ln)
        depth = 0
        for ln in lines:
            tok = ln.split()
            head = tok[0]
            if head.startswith("."):
                d = head.lower()
                if d == ".subckt":
                    if depth == 0 and len(tok) > 1:
                        self.subckts[tok[1].upper()] = [t for t in tok[2:] if "=" not in t and t.lower() != "params:"]
                    depth += 1
                elif d == ".ends":
                    depth = max(0, depth - 1)
                elif depth:
                    continue
                elif d == ".model" and len(tok) > 2:
                    self.model_types[tok[1].upper()] = re.split(r"[(\s]", tok[2])[0].upper()
                elif d == ".save":
                    self.saves += tok[1:]
                elif d == ".step":
                    self.steps.append(ln)
                elif d == ".meas":
                    self.meas.append(ln)
                elif d == ".tran":
                    self.tran = ln
                elif d in (".include", ".inc", ".lib") and len(tok) > 1:
                    self.models.append(tok[1].strip('"'))
                continue
            if depth:
                continue
            name, comp = self.element(tok, ln)
            if any(name.upper() == n.upper() for n in self.comps):
                raise NetlistError(f"duplicate element name {name}")
            self.comps[name] = comp
            for n in comp["nodes"]:
                self.nets.setdefault(key(n), n)
        for m in self.models:                  # subcircuit pin names of the referenced model files (for I(X1:pin))
            mp = pathlib.Path(m)
            mp = mp if mp.is_absolute() else self.path.parent / mp
            if not mp.is_file():
                continue
            joined = []
            for raw in mp.read_text(encoding="utf-8", errors="replace").splitlines():
                t = raw.split(";")[0].strip()
                if t.startswith("+") and joined:
                    joined[-1] += " " + t[1:].strip()
                elif t:
                    joined.append(t)
            for t in joined:
                w = t.split()
                if w[0].lower() == ".subckt" and len(w) > 1:
                    self.subckts.setdefault(w[1].upper(), [x for x in w[2:] if "=" not in x and x.lower() != "params:"])

    @staticmethod
    def element(tok, ln):
        head = tok[0]
        kind = head[0].upper()
        if kind not in ALLOWED:
            raise NetlistError(f"unsupported element '{head}' (letter {kind}; supported: {' '.join(ALLOWED)}) in line: {ln}")
        # 00_coordination/T002: on an X line `PARAMS:` (any case) and everything after it is the parameter list, not a node
        cut = next((i for i, t in enumerate(tok) if kind == "X" and t.lower() == "params:"), len(tok))
        if cut == 1:
            raise NetlistError(f"element {head}: 'PARAMS:' but no nodes or subcircuit name before it in line: {ln}")
        args = [t for t in tok[1:cut] if "=" not in t]

        def need(n):
            if len(args) < n:
                raise NetlistError(f"element {head}: expected at least {n} fields in line: {ln}")
        if kind in "RCL":
            need(3)
            return head, dict(kind=kind, nodes=args[0:2], value=args[2])
        if kind in "VI":
            if len(tok) < 4:
                raise NetlistError(f"element {head}: expected nodes and a value in line: {ln}")
            return head, dict(kind=kind, nodes=tok[1:3], value=" ".join(tok[3:]))
        if kind == "D":
            need(3)
            return head, dict(kind="D", nodes=args[0:2], value=args[2])
        if kind == "Q":
            need(4)
            n = 4 if len(args) >= 5 else 3
            return head, dict(kind="Q", nodes=args[0:n], value=args[n])
        if kind == "M":
            need(5)
            return head, dict(kind="M", nodes=args[0:4], value=args[4])
        need(2)
        return head, dict(kind="X", nodes=args[:-1], value=args[-1])

    def pin_index(self, elem, pin):
        """Terminal index of subcircuit pin `pin` (a .subckt node name or a 1-based number) of element `elem`, or None."""
        c = self.comps[elem]
        if pin.isdigit():
            return int(pin) - 1 if 1 <= int(pin) <= len(c["nodes"]) else None
        names = [n.lower() for n in self.subckts.get(c["value"].upper(), [])]
        return names.index(pin.lower()) if pin.lower() in names and len(names) == len(c["nodes"]) else None

    def terminals(self):
        """net key -> [(element, terminal index)] in netlist order."""
        out = {}
        for name, c in self.comps.items():
            for i, n in enumerate(c["nodes"]):
                out.setdefault(key(n), []).append((name, i))
        return out


SIG_V = re.compile(r"V\(([^,():]+)(?:,([^,():]+))?\)", re.I)
SIG_I = re.compile(r"I\(([^,():]+)(?::([^,():]+))?\)", re.I)
SIG_H = re.compile(r"V\(([^,():]+(?::[^,():]+)+)\)", re.I)       # V(xu1:vclp): internal node of a subcircuit instance (T052)


def signal_info(nl, sig):
    """Decode a .save signal: V(net), V(a,b), I(element), I(X1:pin), V(inst:node).
    -> dict(kind, nets (keys), elem, pin (terminal index or None)) or dict(error=message).
    kind "H" = hierarchical internal node `<instance>:<node>` (case-insensitive): never drawn (no probe box, no wire check),
    it only passes through as a result-plot label; the instance must exist as an X element of the netlist."""
    m = SIG_H.fullmatch(sig)
    if m:
        inst = m.group(1).split(":")[0]
        if not any(n.lower() == inst.lower() and c["kind"] == "X" for n, c in nl.comps.items()):
            return dict(error=f"subcircuit instance {inst} is not in the netlist")
        return dict(kind="H", nets=[], elem=None, pin=None)
    m = SIG_V.fullmatch(sig)
    if m:
        nets = [n for n in m.groups() if n]
        for n in nets:
            if key(n) not in nl.nets:
                return dict(error=f"net {n} is not in the netlist")
        return dict(kind="V", nets=[key(n) for n in nets], elem=None, pin=None)
    m = SIG_I.fullmatch(sig)
    if m:
        elem = next((n for n in nl.comps if n.lower() == m.group(1).lower()), None)
        if elem is None:
            return dict(error=f"element {m.group(1)} is not in the netlist")
        pin = None
        if m.group(2):
            if nl.comps[elem]["kind"] != "X":
                return dict(error=f"{elem} is not a subcircuit instance; I({elem}:pin) needs an X element")
            pin = nl.pin_index(elem, m.group(2))
            if pin is None:
                return dict(error=f"pin {m.group(2)} not found in .subckt {nl.comps[elem]['value']} (not in the netlist or the model files)")
        return dict(kind="I", nets=[], elem=elem, pin=pin)
    return dict(error="only V(net), V(a,b), I(element) and I(X1:pin) are supported")


def validate_saves(nl):
    """{signal: message} for every .save signal that cannot be drawn."""
    out = {}
    for s in nl.saves:
        info = signal_info(nl, s)
        if "error" in info:
            out[s] = info["error"]
    return out


# ---------------------------------------------------------------- layout
def bfs_order(nl):
    names = list(nl.comps)
    by_net = nl.terminals()
    seen, order = set(), []
    starts = [n for n in names if nl.comps[n]["kind"] in "VI"] + names
    for s in starts:
        if s in seen:
            continue
        seen.add(s)
        queue = [s]
        while queue:
            cur = queue.pop(0)
            order.append(cur)
            for node in nl.comps[cur]["nodes"]:
                if key(node) == GROUND:
                    continue
                for other, _ in by_net[key(node)]:
                    if other not in seen:
                        seen.add(other)
                        queue.append(other)
    return order


def load_hints(path, nl):
    if not path:
        return {}
    hints = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    for name, h in hints.items():
        if name not in nl.comps:
            raise NetlistError(f"layout hint for '{name}': not an element of the netlist")
        bad = set(h) - {"row", "col", "rot"}
        if bad or h.get("rot", 0) not in (0, 180):
            raise NetlistError(f"layout hint for '{name}': allowed keys row, col, rot (0 or 180); got {h}")
    return hints


def place(nl, hints, skip=()):
    """-> list of rows; each row a list of dicts(name, rot). Hinted cells first, the rest filled row-major, five per row."""
    order = [n for n in bfs_order(nl) if n not in skip]
    cells = {}
    for n in order:
        h = hints.get(n, {})
        if "row" in h or "col" in h:
            cell = (h.get("row", 0), h.get("col", 0))
            if cell in cells:
                raise NetlistError(f"layout hints: cell {cell} used by {cells[cell]} and {n}")
            cells[cell] = n
    r = c = 0
    for n in order:
        if n in hints and ("row" in hints[n] or "col" in hints[n]):
            continue
        while (r, c) in cells:
            c += 1
            if c >= ROW_MAX:
                r, c = r + 1, 0
        cells[(r, c)] = n
        c += 1
        if c >= ROW_MAX:
            r, c = r + 1, 0
    rows = {}
    for (r, c), n in sorted(cells.items()):
        rows.setdefault(r, []).append(dict(name=n, rot=hints.get(n, {}).get("rot", 0)))
    return [rows[r] for r in sorted(rows)]


# ---------------------------------------------------------------- sheet
class Sheet:
    """Collects what is drawn so finish() can check it against the netlist."""

    def __init__(self, nl):
        self.nl = nl
        self.out, self.drawn, self.pin_xy = [], {}, {}
        self.parent, self.named, self.probes, self.probed_nets = {}, set(), set(), set()
        self.violations = []
        self.segments = []     # wires: (net key, [points]) - the only drawn lines that connect pins
        self.lines = []        # every line(): (x1, y1, x2, y2, colour, dashed)
        self.texts = []        # every text(): (x, y, string, size, anchor)
        self.bodies = {}       # element name -> convex outlines [[(x, y), ...]] of the symbol body (leads excluded)
        self.pin_label = {}    # (element, terminal index) -> net name printed at that pin
        self.pin_rows = []     # PINMAP rows of --pin-map (dicts, optional key "side"): the IC block is generated from them (T049)
        self.parts = {}        # element -> part name given with --part
        self.pin_exit = {}     # (element, terminal index) -> unit vector (dx, dy) of the side a wire leaves the pin (symbol table, T048)
        self.ground_at = []    # terminals that carry a ground symbol
        self.omitted = set()   # (element, terminal index) not drawn: check-spice class KULLANILMIYOR with nothing else on its net (T-044)
        self.groups = {}       # (element, terminal index) -> PINMAP group mark (T-052), only for marked pins
        self.folded = set()    # resistor names not drawn: convention resistor of a `grp=gnd-r` pin to ground (T-052 K3)
        self.alias = set()     # net keys that count as ground because their only other element is such a folded resistor
        self.unused = set()    # (element, terminal index) drawn although the model does not use it (T-044)
        self.no_ground = set() # (element, terminal index) of a gnd / gnd-r pin whose netlist net is not 0: no ground symbol (T-066)
        self.floating = set()  # subset of no_ground: the pin is connected to no other element at all (T-066)

    def add(self, s):
        self.out.append(s)

    def text(self, x, y, s, size=11, col=INK, anchor="start", weight=400, italic=False):
        st = ' font-style="italic"' if italic else ""
        self.texts.append((x, y, str(s), size, anchor))
        self.add(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{col}" text-anchor="{anchor}" font-weight="{weight}"{st}>{esc(s)}</text>')

    def line(self, x1, y1, x2, y2, col=INK, w=1.8, dash=None):
        """dash = "on off" (e.g. "4 3"): drawn as separate short segments, not with stroke-dasharray (the PNG renderer ignores it)."""
        self.lines.append((x1, y1, x2, y2, col, bool(dash)))
        if dash:
            on, off = (float(v) for v in dash.split())
            self.add(pin_map.dashes_svg([(x1, y1), (x2, y2)], on, off, col, w, closed=False))
            return
        self.add(f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{col}" stroke-width="{w}"/>')

    def comp(self, name):
        c = self.nl.comps[name]  # KeyError: not in the netlist
        if name in self.drawn:
            raise ValueError(f"{name} drawn twice")
        self.drawn[name] = set()
        return c

    def net_of(self, a):
        k = key(self.nl.comps[a[0]]["nodes"][a[1]])
        return GROUND if k in self.alias else k

    def pin(self, name, idx, x, y):
        self.drawn[name].add(idx)
        self.pin_xy[(name, idx)] = (x, y)
        self.parent[(name, idx)] = (name, idx)
        self.add(f'<circle cx="{x:g}" cy="{y:g}" r="2.6" fill="{INK}"/>')

    def find(self, a):
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def ground(self, a):
        self.ground_at.append(a)
        x, y = self.pin_xy[a]
        self.line(x, y, x, y + 10)
        for k, wd in enumerate((14, 9, 4)):
            self.line(x - wd, y + 10 + 4 * k, x + wd, y + 10 + 4 * k)
        self.named.add(a)

    def tag(self, x, y, label):
        w = len(label) * 6.6 + 10
        self.add(f'<rect x="{x - 3:g}" y="{y - 11:g}" width="{w:.0f}" height="15" rx="3" fill="#fee2e2" stroke="{RED}"/>')
        self.text(x + 1, y, label, 10.5, RED, "start", 700)

    def finish(self):
        """-> list of violations (empty = verified)."""
        v = list(self.violations)
        for name, c in self.nl.comps.items():
            if name not in self.drawn:
                if name not in self.folded:
                    v.append(f"netlist element {name} not drawn")
            elif self.drawn[name] != set(range(len(c["nodes"]))) - {i for n, i in self.omitted if n == name}:
                v.append(f"{name}: terminals drawn {sorted(self.drawn[name])}, netlist has {len(c['nodes'])}"
                         + (f", omitted {sorted(i for n, i in self.omitted if n == name)}" if any(n == name for n, _ in self.omitted) else ""))
        for name in self.drawn:
            if name not in self.nl.comps:
                v.append(f"{name} drawn but not in the netlist")
        for net, terms in self.nl.terminals().items():
            shown = self.nl.nets[net]
            if (len(terms) < 2 and net != GROUND and net not in self.probed_nets and not all(t in self.omitted for t in terms)
                    and not all(t in self.floating for t in terms)):
                v.append(f"net {shown}: only {len(terms)} terminal (not a probe, not ground)")
            drawn = [t for t in terms if t in self.pin_xy]
            unnamed = [t for t in drawn if t not in self.named]
            if len({self.find(t) for t in unnamed}) > 1:
                v.append(f"net {shown}: terminals not connected by wire, ground or name: {sorted(unnamed)}")
        bad = validate_saves(self.nl)
        v += [f".save signal {s}: {msg}" for s, msg in bad.items()]
        for s in self.nl.saves:
            if s not in bad and s.lower() not in self.probes and signal_info(self.nl, s)["kind"] != "H":
                v.append(f".save signal {s} has no probe label")
        return v

    # ---------------------------------------------------------------- geometry checks (T047)
    def _wire_segments(self):
        """[(net key, (x1, y1), (x2, y2))] of every drawn wire, zero-length pieces left out."""
        out = []
        for net, pts in self.segments:
            for a, b in zip(pts, pts[1:]):
                if math.hypot(b[0] - a[0], b[1] - a[1]) > AXIS_TOL:
                    out.append((net, a, b))
        return out

    def _pin_name(self, a):
        name, idx = a
        kind = self.nl.comps[name]["kind"]
        role = ROLES[kind][idx] if kind in ROLES and idx < len(ROLES[kind]) else str(idx + 1)
        return f"{name} pin {idx} ({role}, net {self.nl.nets[self.net_of(a)]})"

    def geometry(self):
        """Geometry checks of a hand layout. -> (errors, warnings, counts); counts = dict(axis, conn, body, text) of checks made."""
        err, warn = [], []
        n = dict(axis=0, conn=0, body=0, text=0, exits=0, tlines=0, title=0)
        fmt = lambda p: f"({p[0]:g},{p[1]:g})"                       # noqa: E731
        netname = lambda k: self.nl.nets.get(k, k)                    # noqa: E731
        wires = self._wire_segments()
        # (a) horizontal / vertical only: wires and every annotation line (probe leaders, label stubs); INK lines of the symbols are glyphs
        for net, a, b in wires:
            n["axis"] += 1
            if min(abs(a[0] - b[0]), abs(a[1] - b[1])) > AXIS_TOL:
                err.append(f"diagonal wire of net {netname(net)}: {fmt(a)} -> {fmt(b)} (dx {b[0] - a[0]:g}, dy {b[1] - a[1]:g}); only horizontal or vertical wires are allowed")
        for x1, y1, x2, y2, col, dashed in self.lines:
            if col == INK and not dashed:
                continue
            n["axis"] += 1
            if min(abs(x1 - x2), abs(y1 - y2)) > AXIS_TOL:
                err.append(f"diagonal {'label stub' if dashed else 'leader'} (colour {col}): ({x1:g},{y1:g}) -> ({x2:g},{y2:g}); only horizontal or vertical lines are allowed")
        # (b) pins: printed label = wire net = netlist net; a wire end sits on a pin of its net
        pins = sorted(self.pin_xy.items())
        for a, p in pins:
            nl_net = self.net_of(a)
            n["conn"] += 1
            lab = self.pin_label.get(a)
            if lab is not None and key(lab) != nl_net:
                err.append(f"{self._pin_name(a)} at {fmt(p)}: the label printed at the pin is {lab}, the netlist net is {netname(nl_net)}")
            for net, s1, s2 in wires:
                if net != nl_net and on_segment(p, s1, s2):
                    err.append(f"{self._pin_name(a)} at {fmt(p)}: touched by a wire of net {netname(net)} {fmt(s1)} -> {fmt(s2)} (the wire does not belong to this pin)")
        for net, pts in self.segments:
            for end in (pts[0], pts[-1]):
                n["conn"] += 1
                here = [a for a, p in pins if math.hypot(p[0] - end[0], p[1] - end[1]) <= AXIS_TOL]
                if not here:
                    err.append(f"wire of net {netname(net)} ends on no pin at {fmt(end)}")
                elif not any(self.net_of(a) == net for a in here):
                    err.append(f"wire of net {netname(net)} ends at {fmt(end)} on {self._pin_name(here[0])}, a pin of another net")
        pin_pts = [p for _, p in pins]
        for i, (n1, a1, b1) in enumerate(wires):
            for n2, a2, b2 in wires[i + 1:]:
                if n1 == n2:
                    continue
                n["conn"] += 1
                if collinear_overlap(a1, b1, a2, b2):
                    err.append(f"wires of nets {netname(n1)} and {netname(n2)} overlap: {fmt(a1)} -> {fmt(b1)} and {fmt(a2)} -> {fmt(b2)}")
                    continue
                for pt, o1, o2 in ((a1, a2, b2), (b1, a2, b2), (a2, a1, b1), (b2, a1, b1)):
                    if on_segment(pt, o1, o2) and not any(math.hypot(pt[0] - q[0], pt[1] - q[1]) <= AXIS_TOL for q in pin_pts):
                        err.append(f"wires of nets {netname(n1)} and {netname(n2)} touch at {fmt(pt)} (a wire end or corner lies on a wire of another net)")
                        break
        # (c) no wire through a symbol body
        for name, polys in self.bodies.items():
            for poly in polys:
                for net, a, b in wires:
                    n["body"] += 1
                    hit = clip_inside(a, b, poly, BODY_MARGIN)
                    if hit:
                        err.append(f"wire of net {netname(net)} {fmt(a)} -> {fmt(b)} passes through the body of {name} (outline {fmt(min(poly))} .. {fmt(max(poly))}), from {fmt(hit[0])} to {fmt(hit[1])}")
        # (e) exit rule (T049): every wire touching a pin STARTS at the pin, leaves it OUTWARD along the pin's exit direction
        #     (normal to the symbol edge: horizontal on a left/right edge, vertical on a top/bottom edge) and runs at least
        #     STUB_MIN straight, without turn or junction, before it may turn. A start along the edge runs over the symbol
        #     outline, a start inward crosses the symbol.
        sgn = lambda v: 0 if abs(v) <= AXIS_TOL else (1 if v > 0 else -1)   # noqa: E731
        by_net = {}
        for net, pts in self.segments:
            by_net.setdefault(net, []).append(pts)
        for net, pts0 in self.segments:
            for rev in (False, True):
                path = pts0[::-1] if rev else pts0
                q = [pt for k, pt in enumerate(path) if k == 0 or math.hypot(pt[0] - path[k - 1][0], pt[1] - path[k - 1][1]) > AXIS_TOL]
                if len(q) < 2:
                    continue
                start = q[0]
                here = [a for a, p in pins if a in self.pin_exit and math.hypot(p[0] - start[0], p[1] - start[1]) <= AXIS_TOL]
                if not here:
                    continue
                a = here[0]
                n["exits"] += 1
                ex, ey = self.pin_exit[a]
                dx, dy = q[1][0] - start[0], q[1][1] - start[1]
                where = f"{self._pin_name(a)} (exit {DIRS.get((ex, ey), (ex, ey))}) at {fmt(start)}"
                seg = f"first segment {fmt(start)} -> {fmt(q[1])}"
                if sgn(dx) and sgn(dy):
                    continue                                               # diagonal: error (a)
                u = (sgn(dx), sgn(dy))
                if u == (-ex, -ey):
                    err.append(f"wire of net {netname(net)} leaves {where} INWARD, {seg}: it runs back over the element's own lead / into the symbol")
                    continue
                if u != (ex, ey):
                    err.append(f"wire of net {netname(net)} leaves {where} ALONG the symbol edge, {seg}: the first segment must be normal to the edge (outward)")
                    continue
                run, end, k = 0.0, start, 1
                while k < len(q) and (sgn(q[k][0] - end[0]), sgn(q[k][1] - end[1])) == u:     # straight run: same direction
                    run += math.hypot(q[k][0] - end[0], q[k][1] - end[1])
                    end, k = q[k], k + 1
                if k < len(q) and run < STUB_MIN - AXIS_TOL:
                    err.append(f"wire of net {netname(net)} leaves {where} and turns after {run:g} units at {fmt(end)}: the exit stub must be at least {STUB_MIN:g} units before any turn")
                    continue
                for other in by_net[net]:                                  # no junction inside the stub: a wire end or corner of the same net on it
                    for pt in other:
                        d = math.hypot(pt[0] - start[0], pt[1] - start[1])
                        if AXIS_TOL < d < STUB_MIN - AXIS_TOL and on_segment(pt, start, end):
                            err.append(f"wire of net {netname(net)} leaves {where}: a junction / corner at {fmt(pt)} lies inside the {STUB_MIN:g}-unit exit stub")
        for net, pts in self.segments:                                     # a wire passing THROUGH a pin instead of starting at it
            for a, p in pins:
                if a not in self.pin_exit or self.net_of(a) != net:
                    continue
                inner = any(math.hypot(pt[0] - p[0], pt[1] - p[1]) <= AXIS_TOL for pt in pts[1:-1])
                across = any(on_segment(p, s1, s2) and math.hypot(p[0] - s1[0], p[1] - s1[1]) > AXIS_TOL
                             and math.hypot(p[0] - s2[0], p[1] - s2[1]) > AXIS_TOL for s1, s2 in zip(pts, pts[1:]))
                if inner or across:
                    n["exits"] += 1
                    err.append(f"wire of net {netname(net)} passes through {self._pin_name(a)} at {fmt(p)} instead of starting there: every wire of a pin starts at the pin")
        for a in self.ground_at:
            n["exits"] += 1
            if self.pin_exit.get(a) == (0, -1):
                err.append(f"ground symbol on {self._pin_name(a)} at {fmt(self.pin_xy[a])}: the glyph points down but the pin exits up, it would be drawn back over the element's own lead")
        # (f) the title must fit the sheet (estimate 0.52 x 19 x characters)
        title, width = getattr(self, "title", None), getattr(self, "w", None)
        if title and width:
            n["title"] += 1
            if len(title) * 19 * 0.52 > width - 40:
                err.append(f"title is estimated {len(title) * 19 * 0.52:.0f} wide, the sheet is {width} (minus margins 40): the title is cut off")
        # (d) overlapping text boxes: WARNING only
        boxes = []
        for x, y, t, size, anchor in self.texts:
            w = 0.55 * size * len(t)
            x0 = x if anchor == "start" else x - w if anchor == "end" else x - w / 2
            boxes.append((x0, y - size, x0 + w, y + 0.25 * size, t, (x, y)))
        for i, b1 in enumerate(boxes):
            for b2 in boxes[i + 1:]:
                n["text"] += 1
                if b1[0] + 0.5 < b2[2] and b2[0] + 0.5 < b1[2] and b1[1] + 0.5 < b2[3] and b2[1] + 0.5 < b1[3]:
                    warn.append(f"text overlap: '{b1[4][:40]}' at {fmt(b1[5])} and '{b2[4][:40]}' at {fmt(b2[5])}")
        # (g) a wire or probe leader crossing a text box: WARNING only (one per text)
        lines = [(a, b, f"wire of net {netname(net)}") for net, a, b in wires]
        lines += [((x1, y1), (x2, y2), "probe leader") for x1, y1, x2, y2, col, dashed in self.lines if col == RED and not dashed]
        for b1 in boxes:
            for a, b, what in lines:
                n["tlines"] += 1
                sx0, sx1 = sorted((a[0], b[0]))
                sy0, sy1 = sorted((a[1], b[1]))
                if sx1 > b1[0] and sx0 < b1[2] and sy1 > b1[1] and sy0 < b1[3] and (sx1 - sx0) + (sy1 - sy0) > AXIS_TOL:
                    warn.append(f"text '{b1[4][:40]}' at {fmt(b1[5])} is crossed by a {what} {fmt(a)} -> {fmt(b)}")
                    break
        return err, warn, n


class AutoSheet(Sheet):
    '''Sheet used by the automatic DRAFT layout: lane wires and stacked net-name tags.'''

    def wire_net(self, terms, lane_y):
        """Lane wire for the terminals of one net: vertical stubs from the pin to the lane and one trunk."""
        xs = []
        for a in terms:
            x, y = self.pin_xy[a]
            self.line(x, y, x, lane_y)
            self.add(f'<circle cx="{x:g}" cy="{lane_y:g}" r="3.2" fill="{INK}"/>')
            xs.append(x)
            self.parent[self.find(a)] = self.find(terms[0])
        self.line(min(xs), lane_y, max(xs), lane_y)
        return min(xs), max(xs)

    def byname(self, a, level=0):
        """Dashed stub and "net X" tag; level 0..2 staggers the tag height so neighbouring tags do not overlap."""
        x, y = self.pin_xy[a]
        net = self.nl.nets[self.net_of(a)]
        ty = y - 24 - 14 * level
        self.line(x, y, x, ty + 6, GREY, 1.4, "4 3")
        self.text(x, ty, f"net {net}", 10.5, BLUE, "middle", 700)
        self.named.add(a)
        return x + len(net) * 3.4 + 24, ty


def glyph(sh, kind, cx, cy):
    """Small symbol inside a two-terminal box."""
    if kind == "R":
        sh.add(f'<rect x="{cx - 22:g}" y="{cy - 7:g}" width="44" height="14" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
    elif kind == "C":
        sh.line(cx - 4, cy - 12, cx - 4, cy + 12, w=2.4)
        sh.line(cx + 4, cy - 12, cx + 4, cy + 12, w=2.4)
        sh.line(cx - 20, cy, cx - 4, cy)
        sh.line(cx + 4, cy, cx + 20, cy)
    elif kind == "L":
        d = f"M {cx - 24:g} {cy:g} " + " ".join(f"a 8 8 0 0 1 16 0" for _ in range(3))
        sh.add(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="1.8"/>')
    elif kind in "VI":
        sh.add(f'<circle cx="{cx:g}" cy="{cy:g}" r="14" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
        if kind == "V":
            sh.text(cx, cy - 2, "+", 11, INK, "middle", 700)
            sh.text(cx, cy + 10, "-", 12, INK, "middle", 700)
        else:
            sh.line(cx, cy + 8, cx, cy - 8)
            sh.add(f'<polygon points="{cx - 4:g},{cy - 3:g} {cx + 4:g},{cy - 3:g} {cx:g},{cy - 10:g}" fill="{INK}"/>')
    elif kind == "D":
        sh.add(f'<polygon points="{cx - 8:g},{cy - 10:g} {cx - 8:g},{cy + 10:g} {cx + 8:g},{cy:g}" fill="#fff" stroke="{INK}" stroke-width="1.8"/>')
        sh.line(cx + 8, cy - 10, cx + 8, cy + 10, w=2.4)


def draw(nl, hints=None, skip=()):
    """Build the sheet. -> (Sheet, geometry dict). skip = element names left out (test hook for finish())."""
    hints = hints or {}
    sh = AutoSheet(nl)
    rows = place(nl, hints, skip)
    by_net = nl.terminals()
    # geometry: widths, pin x, rows
    geo, y = [], 56
    max_w = 0
    net_pos, cur_pos = {}, {}   # where a probe tag of a net / element current goes
    row_info = []
    for row in rows:
        x, items = MARGIN, []
        for e in row:
            c = nl.comps[e["name"]]
            idxs = list(range(len(c["nodes"])))
            bottom = [i for i in idxs if key(c["nodes"][i]) == GROUND]
            top = [i for i in idxs if i not in bottom]
            if e["rot"] == 180:
                top, bottom = top[::-1], bottom[::-1]
            w = max(120, 34 * max(len(top), len(bottom), 1) + 60, int(len(e["name"]) * 8 + 40))
            h = 96 if c["kind"] in "RCLVID" else 104
            items.append(dict(name=e["name"], x=x, w=w, h=h, top=top, bottom=bottom))
            x += w + 60
        max_w = max(max_w, x - 60 + MARGIN)
        row_info.append(items)
    # lanes
    for items in row_info:
        pos = {}
        for it in items:
            for k, i in enumerate(it["top"]):
                pos[(it["name"], i)] = it["x"] + it["w"] * (k + 1) / (len(it["top"]) + 1)
        in_row = {n for n in (it["name"] for it in items)}
        lanes = []
        for net, terms in by_net.items():
            if net == GROUND:
                continue
            drawn = [t for t in terms if t[0] in in_row]
            if len(terms) >= 2 and len(drawn) == len(terms):
                lanes.append((min(pos[t] for t in terms), nl.nets[net], net, terms))
        lanes.sort(key=lambda t: (t[0], t[1]))
        nlanes = len(lanes)
        ytop = y + 22 + PITCH * nlanes + 70
        hmax = max(it["h"] for it in items)
        geo.append(dict(items=items, pos=pos, lanes=lanes, y=y, ytop=ytop, hmax=hmax))
        y = ytop + hmax + 64 + 16
    # draw
    for g in geo:
        ytop = g["ytop"]
        for it in g["items"]:
            name, x, w, h = it["name"], it["x"], it["w"], it["h"]
            c = sh.comp(name)
            kind = c["kind"]
            sh.add(f'<rect x="{x:g}" y="{ytop:g}" width="{w}" height="{h}" rx="4" fill="#f8fafc" stroke="{GREY}" stroke-width="1.2"/>')
            roles = ROLES.get(kind) or [str(i + 1) for i in range(len(c["nodes"]))]
            for k, i in enumerate(it["top"]):
                px = g["pos"][(name, i)]
                sh.pin(name, i, px, ytop)
                sh.text(px, ytop + 13, roles[i], 9, GREY, "middle")
            for k, i in enumerate(it["bottom"]):
                px = x + w * (k + 1) / (len(it["bottom"]) + 1)
                sh.pin(name, i, px, ytop + h)
                sh.text(px, ytop + h - 5, roles[i], 9, GREY, "middle")
                sh.ground((name, i))
                net_pos.setdefault(GROUND, (px + 20, ytop + h + 24))
            cur_pos[name] = (x + 6, ytop + h + 50)
            cx = x + w / 2
            sh.text(cx, ytop + 32, name, 12, INK, "middle", 700)
            val = c["value"]
            maxc = max(8, int(w / 6.2))
            shown = val if len(val) <= maxc else val[:maxc - 1] + "~"
            if kind in "RCLVID":
                glyph(sh, kind, cx, ytop + 52)
                sh.text(cx, ytop + 76, shown, 10.5, INK, "middle")
            else:
                sh.text(cx, ytop + 52, ("subckt " if kind == "X" else "model ") + shown, 10.5, INK, "middle", italic=True)
                sh.text(cx, ytop + 68, f"{len(c['nodes'])} terminals, node order = netlist order", 9, GREY, "middle")
        for xmin, shown, net, terms in g["lanes"]:
            lane_y = g["y"] + 22 + PITCH * g["lanes"].index((xmin, shown, net, terms))
            xlo, xhi = sh.wire_net(terms, lane_y)
            sh.text(xlo + 4, lane_y - 4, shown, 10.5, BLUE, "start", 700)
            net_pos[net] = (xlo + 10 + len(shown) * 6.6, lane_y - 4)
        laned = {t for *_, terms in g["lanes"] for t in terms}
        nbn = 0
        for it in g["items"]:
            for i in it["top"]:
                a = (it["name"], i)
                if a not in laned:
                    net_pos.setdefault(sh.net_of(a), sh.byname(a, nbn % 3))
                    nbn += 1
    used = {}
    for sig in nl.saves:                    # red probe boxes: V(a[,b]) at the first net, I(...) under the element
        info = signal_info(nl, sig)
        if "error" in info:
            continue                        # finish() reports it
        if info["kind"] == "H":
            continue                        # internal node: not drawn (build_svg prints the WARNING)
        if info["kind"] == "V":
            pos = net_pos.get(info["nets"][0])
            step = (len(sig) * 6.6 + 14, 0)
            probed = info["nets"]
        else:
            pos = cur_pos.get(info["elem"])
            step = (0, 18)
            probed = []
        if pos is None:
            continue
        n = used.get(pos, 0)
        used[pos] = n + 1
        sh.tag(pos[0] + n * step[0], pos[1] + n * step[1], sig)
        sh.probes.add(sig.lower())
        sh.probed_nets.update(probed)
    return sh, dict(rows=geo, bottom=y, width=max_w)


# ---------------------------------------------------------------- output
def parse_pin_rows(text):
    """PINMAP rows of a FACTS.md "Pin eşleme" table (docs\\INTERFACES.md section 10). The header may carry one optional extra last
    column `side` (left | right | top | bottom | empty = automatic); rows then get a "side" key. Everything else is
    pin_map.parse_pin_map()."""
    lines, sides, in_sec, extra = text.splitlines(), [], False, False
    out = []
    for ln in lines:
        m = re.match(r"^(#+)\s*(.*)$", ln)
        if m:
            in_sec = "pin eşleme" in m.group(2).lower()
        if in_sec and ln.strip().startswith("|"):
            cells = pin_map._cells(ln)
            if cells == pin_map.COLS + ["side"]:
                extra = True
            if extra:
                if cells and set("".join(cells)) <= set("-: "):
                    out.append(ln)
                    continue
                if len(cells) == len(pin_map.COLS) + 1:
                    sides.append(cells[-1])
                    ln = "| " + " | ".join(cells[:-1]) + " |"
        out.append(ln)
    rows = pin_map.parse_pin_map("\n".join(out))
    if extra:
        data = [r for r in rows]
        if len(data) != len(sides) - (1 if sides and sides[0] == "side" else 0):
            raise ValueError("Pin eşleme side column: row count mismatch")
        sides = sides[1:] if sides and sides[0] == "side" else sides
        for r, sd in zip(data, sides):
            r["side"] = sd
    return rows


def model_hashes(nl):
    return [(m, sha256(p) if p.exists() else None) for m, p in model_paths(nl)]


def load_layout(path):
    """Hand layout script: defines layout(sh, nl); optional TITLE, WIDTH, HEIGHT. -> dict(fn, title, width, height)."""
    spec = importlib.util.spec_from_file_location("circuit_layout_" + pathlib.Path(path).stem, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "layout", None)):
        raise NetlistError(f"layout script {path} must define layout(sh, nl)")
    return dict(fn=mod.layout, title=getattr(mod, "TITLE", None), width=getattr(mod, "WIDTH", 1300),
                height=getattr(mod, "HEIGHT", 800))


def build_svg(nl, hints, pin_map_path, rows, parts, date, layout_name, skip=(), layout=None, report=None, check_report=True):
    """-> (svg text or None, violations, warnings, unmapped). layout = load_layout() dict: hand layout (the final figure);
    without it the automatic DRAFT layout is drawn. A hand layout also gets the geometry checks (GeometryError when one fails);
    report (dict) receives their counts. With a pin map every X instance needs its check-spice report (T-044; check_report=False
    is the legacy fixture mode): ReportError when it is missing or does not match the model."""
    warns = []
    blocks, ds = [], {}
    mapped = pin_map_path is not None
    use_report = mapped and check_report
    plans, reports = {}, {}
    if use_report:
        for name, c in nl.comps.items():
            if c["kind"] == "X" and name not in skip:
                reports[name] = load_report(nl, name, c)
                part_rows = [r for r in rows if r["Part"] == parts.get(name, c["value"])]
                plans[name] = port_plan(nl, name, c, reports[name], part_rows)
    elif mapped:
        warns.append("check-spice report NOT USED (--no-check-report): unused ports are not filtered, the title is not a Simülasyon şeması title")
    hand = layout is not None
    for name, c in nl.comps.items():
        if c["kind"] != "X" or name in skip:
            continue
        part = parts.get(name, c["value"])
        if mapped:
            terms, w = pin_map.terminals(c["nodes"], part, rows)
            warns += [f"{name}: {x[len('WARNING: '):]}" for x in w]
            for i, t in enumerate(terms):
                pl = plans.get(name, {}).get(i)
                if pl:
                    t["unused"], t["omit"] = pl["unused"], hand and not pl["draw"]
            for r in rows:
                if r["Part"] == part and r[".SUBCKT node position"].isdigit() and pin_map.UNKNOWN not in (r["Pkg pin no"], r["Datasheet pin name"]):
                    ds[(name, int(r[".SUBCKT node position"]) - 1)] = f"{r['Datasheet pin name']} (pin {r['Pkg pin no']})"
        else:
            terms = [dict(pos=i, net=n, ds=None, sp=None) for i, n in enumerate(c["nodes"], 1)]
        blocks.append((f"{name} = {part}", terms))
    if layout:
        import symbols
        title = layout["title"] or f"Circuit: {nl.path.name}"
        if plans and not title.startswith(TITLE_PREFIX):
            title = TITLE_PREFIX + title
        sh = symbols.Schematic(nl, title, layout["width"], layout["height"])
        sh.ds = ds
        sh.pin_rows, sh.parts = rows, parts
        for name, plan in plans.items():
            for i, pl in plan.items():
                if pl["unused"] and pl["draw"]:
                    sh.unused.add((name, i))
                elif not pl["draw"]:
                    sh.omitted.add((name, i))
                if pl["group"]:
                    sh.groups[(name, i)] = pl["group"]
            folded, nets = fold_ground_resistors(nl, name, plan)
            sh.folded |= folded
            sh.alias |= nets
            for i, st in ground_pin_status(nl, name, plan, nets).items():
                if st == "ok":
                    continue
                sh.no_ground.add((name, i))
                where = ("netlist'te hiçbir elemana bağlı değil (boşta), net " if st == "floating" else "netlist'te net ")
                gw = f"{name} pin {plan[i]['port']} (grp={plan[i]['group']}): {where}{nl.nets[key(nl.comps[name]['nodes'][i])]}"
                warns.append(gw + (", 0 değil; toprak sembolü çizilmedi" if st == "net" else "; toprak sembolü çizilmedi"))
                if st == "floating":
                    sh.floating.add((name, i))
        layout["fn"](sh, nl)
        g = dict(bottom=sh.h, width=sh.w)
    else:
        sh, g = draw(nl, hints, skip)
    violations = sh.finish()
    warns += list(getattr(sh, "sym_warnings", []))  # T-065: symbol notes (e.g. a source value that is not a plain number)
    for (name, i) in sorted(sh.omitted):
        if (name, i) in sh.pin_xy:
            violations.append(f"{name} terminal {i}: omitted by the check-spice report but drawn by the layout")
    for sig in nl.saves:                    # T052: hierarchical internal nodes are not drawn, one WARNING per name
        if signal_info(nl, sig).get("kind") == "H":
            warns.append(f".save {sig}: internal node, not drawn (no probe box; it only passes through as a result-plot label)")
    if layout and not violations:
        errs, gwarn, counts = sh.geometry()
        if report is not None:
            report.update(counts=counts, warnings=len(gwarn))
        if errs:
            raise GeometryError(errs, warns + gwarn)
        warns += gwarn
    y = g["bottom"]
    left = MARGIN
    body, unmapped = [], 0
    pw = (3 if mapped else 1) * (pin_map.BW + 12)
    if blocks:
        body, y, unmapped = pin_map.panel(blocks, mapped, left, y)
        if mapped:
            lg, ly = pin_map.legend(left + pw + 30, g["bottom"])
            body += lg
            y = max(y, ly)
        right = left + pw + (30 + 400 if mapped else 0)
    else:
        right = 0
    legend_notes = []
    for name, plan in plans.items():
        c = nl.comps[name]
        ds_pin = {int(r[".SUBCKT node position"]): f"{r['Pkg pin no']} {r['Datasheet pin name']}" for r in rows
                  if r["Part"] == parts.get(name, c["value"]) and r[".SUBCKT node position"].isdigit()}
        shown = lambda pl: f"{pl['port']} (datasheet pin {ds_pin.get(pl['pos'], '?')})"          # noqa: E731
        used = [pl for i, pl in plan.items() if (name, i) in sh.unused]
        gone = [pl for i, pl in plan.items() if (name, i) in sh.omitted and pl["reason"] == "unused"]
        if used:
            legend_notes.append("Modelde kullanılmıyor, çizildi: " + ", ".join(shown(pl) for pl in used) +
                                "; testbench'teki bağlantısıyla gösterilir.")
        if gone:
            legend_notes.append("Modelde kullanılmıyor, çizilmedi: " + ", ".join(shown(pl) for pl in gone) +
                                "; simülasyona katkısı yok. Gerçek devre için gereklilik değerlendirilmedi.")
    for k, t in enumerate(legend_notes):                     # one line each, below the panel and the legend
        body.append(f'<text x="{left}" y="{y + 6 + 15 * k:g}" font-size="11" font-family="{pin_map.FONT}" fill="#333">{esc(t)}</text>')
    if legend_notes:
        y += 6 + 15 * len(legend_notes)
    width = int(max([g["width"], right + MARGIN, 640] + [left + 6.4 * len(t) + MARGIN for t in legend_notes]))
    notes = []
    if nl.tran:
        notes.append(nl.tran)
    notes += nl.steps
    notes += nl.meas[:6] + ([f"... {len(nl.meas) - 6} more .meas lines"] if len(nl.meas) > 6 else [])
    if nl.saves:
        notes.append(".save " + " ".join(nl.saves))
    if plans:
        notes.append(NOT_PHYSICAL)
    foot = [f"Testbench: {nl.path.name}  SHA256 {sha256(nl.path)}"]
    for m, h in model_hashes(nl):
        foot.append(f"Model: {m}  SHA256 {h or 'NOT FOUND'}")
        if h is None:
            warns.append(f"model file {m} not found; footer shows NOT FOUND")
    for name, r in reports.items():
        foot.append(f"Simülasyon şeması - {name}: model {r['model'].name}  |  kontrol raporu {shown_path(r['path'])}  |  model SHA-256 {r['sha'][:12]}")
    foot.append("check-spice report: " + ("used" if use_report else "NOT USED (--no-check-report)" if mapped else "none (no --pin-map)"))
    foot.append(f"pin map: {pin_map_path or 'none'}" + (f"  |  UNMAPPED TERMINALS: {unmapped}" if mapped else ""))
    foot.append(f"layout: {layout_name}  |  {date}  |  label [C]  |  generated by docs\\sim\\circuits.py from the netlist")
    y += 14
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{{H}}" viewBox="0 0 {width} {{H}}" font-family="{FONT}">',
           f'<rect width="{width}" height="{{H}}" fill="#fff"/>',
           f'<text x="{MARGIN}" y="32" font-size="19" font-weight="700" fill="{INK}">{esc(sh.title) if layout else "Circuit: " + esc(nl.path.name)}</text>']
    out += sh.out + body
    for k, t in enumerate(notes):
        out.append(f'<text x="{MARGIN}" y="{y + 14 * k:g}" font-size="10.5" fill="{GREY}">{esc(t[:170])}</text>')
    y += 14 * len(notes) + 10
    out.append(f'<line x1="{MARGIN}" y1="{y - 8:g}" x2="{width - MARGIN}" y2="{y - 8:g}" stroke="#cbd5e1"/>')
    for k, t in enumerate(foot):
        out.append(f'<text x="{MARGIN}" y="{y + 8 + 14 * k:g}" font-size="10" fill="{GREY}">{esc(t)}</text>')
    height = int(y + 8 + 14 * len(foot) + 10)
    out.append("</svg>")
    svg = "\n".join(out).replace("{H}", str(height))
    return svg, violations, warns, unmapped


def write_draft(nl, hints, path):
    """First-draft hand layout script from the automatic grid: every element placed with its symbol, ground symbols and
    net-name flags instead of wires, red probe boxes. The module agent edits coordinates and replaces flags by wires."""
    rows = place(nl, hints)
    lines = [f"# DRAFT layout for {nl.path.name}, generated by circuits.py --draft. Edit the coordinates, replace the net-name",
             "# flags (sh.byname) by wires (sh.wire / sh.route), swap sh.subckt for sh.opamp(...) where it is an op-amp, then run:",
             f"#   python docs\\sim\\circuits.py {nl.path.name} --layout <this file> --out <dir>",
             f"TITLE = {('Circuit: ' + nl.path.name)!r}",
             f"WIDTH = {200 + max(len(r) for r in rows) * 300 + 300}",
             f"HEIGHT = {240 + len(rows) * 330 + 100}",
             "", "", "def layout(sh, nl):"]
    pos = {}
    calls = {"R": "resistor", "C": "capacitor", "L": "inductor", "D": "diode", "V": "vsource", "I": "isource",
             "Q": "bjt", "M": "mosfet", "X": "subckt"}
    for r, row in enumerate(rows):
        for c, e in enumerate(row):
            x, y = 200 + c * 300, 200 + r * 330
            pos[e["name"]] = (x, y)
            lines.append(f"    sh.{calls[nl.comps[e['name']]['kind']]}({e['name']!r}, {x}, {y})")
    lines.append("    # connections: net-name flags and ground symbols (replace by wires)")
    for name, c in nl.comps.items():
        for i, n in enumerate(c["nodes"]):
            lines.append(f"    sh.ground(({name!r}, {i}))" if key(n) == GROUND else f"    sh.byname(({name!r}, {i}))")
    lines.append("    # probes: the .save signals, red boxes")
    seen = {}
    for sig in nl.saves:
        info = signal_info(nl, sig)
        if "error" in info:
            lines.append(f"    # {sig}: {info['error']}")
        elif info["kind"] == "H":
            lines.append(f"    # {sig}: internal node, not drawn")
        elif info["kind"] == "V":
            ts = [nl.terminals()[k][0] for k in info["nets"]]
            k = seen.get(ts[0], 0)
            seen[ts[0]] = k + 1
            if len(ts) == 1:
                lines.append(f"    sh.probe_node({sig!r}, {ts[0]!r}, 14, {-22 - 18 * k})")
            else:
                lines.append(f"    sh.probe_diff({sig!r}, {ts[0]!r}, {ts[1]!r}, 14, {-22 - 18 * k})")
        elif info["pin"] is not None:
            t = (info["elem"], info["pin"])
            k = seen.get(t, 0)
            seen[t] = k + 1
            lines.append(f"    sh.probe_pin({sig!r}, {t!r}, 14, {-22 - 18 * k})")
        else:
            x, y = pos[info["elem"]]
            k = seen.get(info["elem"], 0)
            seen[info["elem"]] = k + 1
            lines.append(f"    sh.probe_current({sig!r}, {info['elem']!r}, {x + 30}, {y - 60 - 18 * k})")
    if nl.tran:
        lines.append(f"    sh.notes([{('Analysis: ' + nl.tran)!r}])")
    pathlib.Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cir")
    ap.add_argument("--out")
    ap.add_argument("--pin-map")
    ap.add_argument("--layout", help="hand layout script (.py, the final figure) or grid hints (.json, automatic DRAFT)")
    ap.add_argument("--draft", metavar="LAYOUT.py", help="write a first-draft layout script and exit")
    ap.add_argument("--check-only", action="store_true", help="run every check of the layout, write nothing (no --out needed)")
    ap.add_argument("--part", nargs="*", default=[], help="XU1=MPN (default: the .subckt name)")
    ap.add_argument("--no-check-report", action="store_true",
                    help="legacy fixtures only: do not read <model>.check.md (WARNING; footer says NOT USED); by default --pin-map needs the report")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    a = ap.parse_args(argv)
    if not a.out and not a.draft and not a.check_only:
        ap.error("--out is required (or --draft or --check-only)")
    hand = bool(a.layout) and a.layout.lower().endswith(".py")
    try:
        nl = Netlist(a.cir)
        hints = load_hints(a.layout, nl) if a.layout and not hand else {}
        if a.draft:
            write_draft(nl, hints, a.draft)
            print(f"OK {a.draft}: draft layout for {len(nl.comps)} elements (edit it, then run with --layout)")
            return 0
        layout = load_layout(a.layout) if hand else None
        parts = dict(p.split("=", 1) for p in a.part)
        rows = parse_pin_rows(pathlib.Path(a.pin_map).read_text(encoding="utf-8")) if a.pin_map else []
        name = pathlib.Path(a.layout).name if a.layout else ""
        draft = hand and pathlib.Path(a.layout).read_text(encoding="utf-8", errors="replace").startswith("# DRAFT layout for")
        if draft:                                  # 00_coordination/T002: an unedited --draft file is not a final figure
            print(f"WARNING: {name} is an unedited DRAFT layout (first line '# DRAFT layout for'); the figure is not final", file=sys.stderr)
        label = ("DRAFT layout, not a final figure" if draft else f"{name} (hand layout)" if hand else f"{name} (grid hints, automatic DRAFT, not a final figure)" if a.layout
                 else "automatic DRAFT, not a final figure")
        report = {}
        svg, violations, warns, unmapped = build_svg(nl, hints, a.pin_map, rows, parts, a.date, label, layout=layout, report=report,
                                                       check_report=not a.no_check_report)
    except GeometryError as e:
        for w in e.warnings:
            print("WARNING:", w)
        for m in e.errors:
            print("ERROR: GEOMETRY:", m)
        print(f"FAILED: {len(e.errors)} geometry error(s); nothing written")
        return 2
    except (NetlistError, ValueError, OSError, KeyError, AttributeError, TypeError, AssertionError) as e:
        print(f"ERROR: {type(e).__name__}: {e}")
        return 2
    for w in warns:
        print("WARNING:", w)
    if violations:
        for v in violations:
            print("VIOLATION:", v)
        print(f"FAILED: {len(violations)} violation(s); nothing written")
        return 1
    c = report.get("counts")
    checks = (f"geometry checks: {sum(c.values())} (axis {c['axis']}, connectivity {c['conn']}, bodies {c['body']}, texts {c['text']}, pin axes {c['exits']}, text-lines {c['tlines']}, title {c['title']}), "
              f"{report['warnings']} warning(s)") if c else "geometry checks: n/a (no hand layout)"
    if a.check_only:
        print(f"OK {a.layout or a.cir} (check-only, nothing written): {len(nl.comps)} elements drawn once, {len(nl.nets)} nets, {checks}")
        return 0
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    svg_path = out / "circuit.svg"
    svg_path.write_text(svg, encoding="utf-8")
    pymupdf.open(str(svg_path))[0].get_pixmap(dpi=150).save(str(svg_path.with_suffix(".png")))
    print(f"OK {svg_path}: {len(nl.comps)} elements drawn once, {len(nl.nets)} nets, UNMAPPED TERMINALS: "
          f"{unmapped if a.pin_map else 'n/a (pin map: none)'}, {checks}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

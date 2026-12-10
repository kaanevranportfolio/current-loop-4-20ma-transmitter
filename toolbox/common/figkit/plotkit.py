"""Result plots for QSPICE testbenches (CLAUDE.md Figures; 00_coordination/T029). Generic part of the per-testbench result.py.

Input is the small CSV written by tools\\qraw_export.py (line 1 "# testbench=...", line 2 "step,<abscissa>,<signals>", complex
data as <signal>_re/<signal>_im); no .qraw is read. Trace names are the .save names of the testbench (case does not matter for
the lookup, the label shows the .save spelling).

Legacy look: every plotted trace is named in a LEGEND with exactly its .save name (no extra words) - the same spelling as the
red boxed probe label in circuit.png, so circuit and result are matched by name; there are no red boxes in a result plot. Traces
get an ordered palette (blue, red, amber, green, purple, black; contrast >= 3:1 on white) and alternate solid / dashed line
styles (the dashed one drawn on top, so coincident traces both stay visible). Notes box, legend and [M] labels are placed on free
spots automatically (no overlap with each other or with a trace). Measurements are printed as "[M] <label>: <value> (<formula or
window>)" (measured from the CSV); spec limits are dashed lines tagged with their SPEC number ("K03 max 8.2 V") or "[A]" and are
judged PASS/FAIL from the data. A limit without a K<nn> or [A] tag is refused. The footer carries the SHA-256 of the testbench
and of every model file, the .tran/.ac/.step lines and the run date (an argument, no clock, no repository state).
Same inputs -> same bytes (SVG and PNG).

.step runs (T034, T035): `steps=[1, 2]` draws several runs. Every run is named in the legend "<signal>  <param>=<value>" (SI
formatted, e.g. "V(OUT)  SGN=-1"). The value comes from the CSV header (step_values, written by qraw_export from the engine log:
QSPICE runs `.step list` values in ASCENDING order, not as written); without it the .step line of the testbench is used with that
ascending rule, the label gets " [A]" and a WARNING; unreadable or nested .step lines fall back to "run n" with a WARNING. One
line per run "run n = SGN=-1 (source: log|cir-ascending|none)" is printed. Colour is per signal (palette order), line style per run (run 1 solid, run 2 dashed, run 3
solid ...; dashed on top); a panel with ONE signal and several runs takes the colour per run instead. No alpha / lightness trick.
Derived traces: a trace entry dict(expr='V(a)-V(b)', label='V(a)-V(b)', scale=1e3, unit='mV') plots a sum / difference of two CSV
columns (no eval, any other expression is an error); the label must show the expression, unit and scale go on the axis label. A
derived trace is not a .save name (the .save self-check applies to the real .save names only).

Declarative use (docs\\sim\\result_template.py): run(CONFIG, argv) reads --cir --csv --out --date, plots, prints PASS/FAIL per limit and
returns 1 on FAIL or on a failed self-check (every .save name is plotted or listed in not_plotted with a reason).
"""

SKILL_VERSION = "3.0.0"
import argparse
import datetime
import hashlib
import pathlib
import re
import sys
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

matplotlib.rcParams["svg.fonttype"] = "none"      # text stays text: names are greppable in the SVG
matplotlib.rcParams["svg.hashsalt"] = "plotkit"   # deterministic ids
matplotlib.rcParams["font.sans-serif"] = ["Arial", "DejaVu Sans"]   # a sans face the PNG renderer knows (as the legacy plots)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

INK, GREY, RED = "#0f172a", "#64748b", "#b91c1c"   # RED only colours a FAILED limit; signal names are in the legend, not in red boxes
SPEC_RE = re.compile(r"K\d{2}|\[A\]")
SI = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")]


class PlotkitError(ValueError):
    pass


def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def si(value, unit=""):
    """12.5e-9, 's' -> '12.5 ns'."""
    if value == 0 or not np.isfinite(value):
        return f"{value:g} {unit}".strip()
    for scale, pre in SI:
        if abs(value) >= scale:
            return f"{value / scale:.4g} {pre}{unit}".strip()
    return f"{value:.4g} {unit}".strip()


# ---------------------------------------------------------------- data
class Data:
    """CSV of tools\\qraw_export.py: meta, abscissa name, per step a dict of signal arrays (complex signals combined)."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        self.meta = dict(kv.split("=", 1) for kv in lines[0].lstrip("# ").split("; ") if "=" in kv)
        head = lines[1].split(",")
        self.xname, cols = head[1], head[2:]
        rows = {}
        for ln in lines[2:]:
            a = ln.split(",")
            rows.setdefault(int(a[0]), []).append([float(v) for v in a[1:]])
        self.steps = {}
        for k, r in rows.items():
            arr = np.array(r)
            d = {self.xname: arr[:, 0]}
            for j, c in enumerate(cols, 1):
                if c.endswith("_im"):
                    continue
                if c.endswith("_re"):
                    base = c[:-3]
                    d[base] = arr[:, j] + 1j * arr[:, cols.index(base + "_im") + 1]
                else:
                    d[c] = arr[:, j]
            self.steps[k] = d
        self.names = [c for c in dict.fromkeys(re.sub(r"_(re|im)$", "", c) for c in cols)]

    def series(self, name, step=1):
        """(x, y) of signal `name` (case-insensitive) in `step`."""
        d = self.steps[step]
        for n in d:
            if n.lower() == name.lower() and n != self.xname:
                return d[self.xname], d[n]
        raise PlotkitError(f"signal {name} not in {self.path.name} (columns: {', '.join(self.names)})")


def cross(x, y, level, rising=True, start=0.0):
    """First interpolated x at or after `start` where y crosses level (rising or falling), or None."""
    for i in range(1, len(x)):
        if x[i] < start:
            continue
        a, b = y[i - 1] - level, y[i] - level
        if (rising and a < 0 <= b) or (not rising and a > 0 >= b):
            return x[i - 1] + (x[i] - x[i - 1]) * (-a) / (b - a) if b != a else x[i]
    return None


def window(x, y, w):
    if w is None:
        return x, y
    m = (x >= w[0]) & (x <= w[1])
    if not m.any():
        raise PlotkitError(f"window {w} contains no samples")
    return x[m], y[m]


# ---------------------------------------------------------------- measurements and limits
def measure(data, spec, step, xunit):  # xunit = base unit of the abscissa ("s", "Hz" or "")
    """One declarative measurement -> dict(label, text, value, point). Every value is read from the CSV [M]."""
    kind, sig = spec["kind"], spec["signal"]
    x, y = data.series(sig, step)
    y = np.real(y)
    label = spec["label"]
    xu = xunit
    pt = None
    if kind == "crossing":
        lvl, rising = spec["level"], spec.get("rising", True)
        after = spec.get("after", 0.0)
        v = cross(x, y, lvl, rising, after)
        if v is None:
            raise PlotkitError(f"measurement {label}: {sig} never crosses {lvl:g} ({'rising' if rising else 'falling'}) after {after:g}")
        text = f"{si(v, xu)}  (first {'rising' if rising else 'falling'} crossing of {lvl:g}, linear interpolation, after {si(after, xu)})"
        pt = (v, lvl)
        val = v
    elif kind == "steady":
        xs, ys = window(x, y, spec["window"])
        val = float(np.mean(ys))
        w = spec["window"]
        text = f"{si(val, spec.get('unit', 'V'))}  (mean of {sig} over {si(w[0], xu)} .. {si(w[1], xu)})"
        pt = (float(np.mean(xs)), val)
    elif kind == "overshoot":
        xs, ys = window(x, y, spec["window"])
        _, yr = window(x, y, spec["ref_window"])
        ref = float(np.mean(yr))
        i = int(np.argmax(ys)) if spec.get("direction", "up") == "up" else int(np.argmin(ys))
        val = float(ys[i] - ref)
        text = (f"{si(val, spec.get('unit', 'V'))}  (peak of {sig} in {si(spec['window'][0], xu)} .. {si(spec['window'][1], xu)} "
                f"minus mean over {si(spec['ref_window'][0], xu)} .. {si(spec['ref_window'][1], xu)})")
        pt = (float(xs[i]), float(ys[i]))
    elif kind == "minmax":
        xs, ys = window(x, y, spec.get("window"))
        which = spec["which"]
        i = int(np.argmax(ys)) if which == "max" else int(np.argmin(ys))
        val = float(ys[i])
        w = spec.get("window")
        text = f"{si(val, spec.get('unit', 'V'))}  ({which} of {sig}" + (f" over {si(w[0], xu)} .. {si(w[1], xu)})" if w else " over the whole run)")
        pt = (float(xs[i]), val)
    else:
        raise PlotkitError(f"unknown measurement kind '{kind}'")
    return dict(label=label, text=text, value=val, point=pt, signal=sig, line=f"[M] {label}: {text}")


def judge(data, spec, steps):
    """Spec limit -> dict(spec, kind, value, unit, observed, ok, line). The tag must be K<nn> or [A]."""
    tag = spec.get("spec", "")
    if not SPEC_RE.fullmatch(tag):
        raise PlotkitError(f"limit on {spec.get('signal')} has no SPEC tag: spec must be 'K<nn>' or '[A]' (got {tag!r}); a limit is never invented")
    vals = []
    for s in steps:
        x, y = data.series(spec["signal"], s)
        _, yy = window(x, np.real(y), spec.get("window"))
        vals.append(yy)
    allv = np.concatenate(vals)
    obs = float(allv.max() if spec["kind"] == "max" else allv.min())
    ok = obs <= spec["value"] if spec["kind"] == "max" else obs >= spec["value"]
    unit = spec.get("unit", "V")
    word = "PASS" if ok else "FAIL"
    return dict(spec=tag, kind=spec["kind"], value=spec["value"], unit=unit, signal=spec["signal"], observed=obs, ok=ok,
                line=f"{word} {tag} {spec['signal']} {spec['kind']} {spec['value']:g} {unit}: observed {spec['kind']} {obs:.6g} {unit} [M]")


def unplotted(saves, panels, not_plotted):
    """.save names that are neither plotted nor listed (with a reason) in not_plotted. Derived traces (expr=) are no .save names."""
    shown = {t["name"].lower() for p in panels for t in p["traces"] if "expr" not in t} | {k.lower() for k in not_plotted}
    return [s for s in saves if s.lower() not in shown]


# ---------------------------------------------------------------- derived traces (T034)
OPERAND_RE = re.compile(r"[A-Za-z_]\w*(\([\w:.,]*\))?")


def parse_expr(expr):
    """'A - B' / 'A + B' -> (a, op, b). Exactly two column names and one + or -; anything else is an error (no eval)."""
    depth, ops = 0, []
    for i, ch in enumerate(expr):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch in "+-" and depth == 0 and expr[:i].strip():
            ops.append(i)
    if depth != 0 or len(ops) != 1:
        raise PlotkitError(f"unsupported expression {expr!r}: only '<column> + <column>' or '<column> - <column>' is allowed")
    a, b = expr[:ops[0]].strip(), expr[ops[0] + 1:].strip()
    if not (OPERAND_RE.fullmatch(a) and OPERAND_RE.fullmatch(b)):
        raise PlotkitError(f"unsupported expression {expr!r}: operands must be plain column names (no numbers, signs, functions or operators)")
    return a, expr[ops[0]], b


def derived_series(data, t, step):
    """(x, y) of a derived trace entry dict(expr=, label=, scale=, unit=) in `step`; y = (a op b) * scale."""
    a, op, b = parse_expr(t["expr"])
    x, ya = data.series(a, step)
    _, yb = data.series(b, step)
    if np.iscomplexobj(ya) or np.iscomplexobj(yb):
        raise PlotkitError(f"derived trace {t['expr']}: complex columns are not supported")
    return x, (ya + yb if op == "+" else ya - yb) * t.get("scale", 1.0)


def check_derived(t):
    """Validates a derived entry; the label must show the real expression (whitespace ignored)."""
    parse_expr(t["expr"])
    squash = lambda s: re.sub(r"\s+", "", s)
    if "label" in t and squash(t["label"]) != squash(t["expr"]):
        raise PlotkitError(f"derived trace label {t['label']!r} does not show its expression {t['expr']!r}")
    if not t.get("unit"):
        raise PlotkitError(f"derived trace {t['expr']}: unit is required (it is printed on the axis label)")


def trace_name(t):
    return t["expr"].strip() if "expr" in t else t["name"]


# ---------------------------------------------------------------- .step labels (T034)
SPICE_SCALE = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "mil": 25.4e-6, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
NUM_RE = re.compile(r"([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)([a-z]*)", re.I)


def spice_number(tok):
    """SPICE number with scale suffix (1k, 4.7meg, 100n, 2mil); letters after the scale are units and ignored."""
    m = NUM_RE.fullmatch(tok)
    if not m:
        raise ValueError(tok)
    suf, num = m.group(2).lower(), float(m.group(1))
    for key in ("meg", "mil"):
        if suf.startswith(key):
            return num * SPICE_SCALE[key]
    return num * SPICE_SCALE[suf[0]] if suf and suf[0] in "tgkmunpf" else num


def step_values(cir_text):
    """(name, [values]) of the single .step line of the testbench, or (None, reason). Handles list / lin / dec / oct."""
    lines = [ln.split(";")[0].split() for ln in cir_text.splitlines() if re.match(r"\s*\.step\b", ln, re.I)]
    if not lines:
        return None, "no .step line in the testbench"
    if len(lines) > 1:
        return None, "more than one .step line (nested steps)"
    toks = [t for t in lines[0][1:] if t.lower() != "param"]
    modes = [t.lower() for t in toks if t.lower() in ("list", "lin", "dec", "oct")]
    mode = modes[0] if modes else "lin"
    rest = [t for t in toks if t.lower() not in ("list", "lin", "dec", "oct")]
    if len(rest) < 2:
        return None, f"cannot read .step line {' '.join(lines[0])!r}"
    name, nums = rest[0], rest[1:]
    try:
        v = [spice_number(t) for t in nums]
        if mode == "list":
            vals = v
        elif mode == "lin" and len(v) == 3 and v[2] != 0:
            vals, k = [], 0
            while len(vals) < 10000 and (v[0] + k * v[2] <= v[1] + 1e-9 * abs(v[2]) if v[2] > 0 else v[0] + k * v[2] >= v[1] - 1e-9 * abs(v[2])):
                vals.append(v[0] + k * v[2])
                k += 1
        elif mode in ("dec", "oct") and len(v) == 3 and v[0] > 0 and v[2] > 0:
            base, vals, k = (10.0 if mode == "dec" else 2.0), [], 0
            while len(vals) < 10000 and v[0] * base ** (k / v[2]) <= v[1] * (1 + 1e-9):
                vals.append(v[0] * base ** (k / v[2]))
                k += 1
        else:
            return None, f"cannot read .step line {' '.join(lines[0])!r}"
    except ValueError:
        return None, f"cannot read .step line {' '.join(lines[0])!r}"
    return name, vals


def step_labels(cir_text, data, steps):
    """-> (labels {step: text} or {}, warnings, report lines). Label 'param=value' (SI). Order of truth (T035): (a) the real values
    in the CSV header (step_values, from the engine log: source log); (b) the .step line of the .cir with QSPICE's rule, `list`
    values ascending, lin/dec/oct as generated, label marked [A] + WARNING; (c) 'run n' + WARNING."""
    has_step_line = bool(re.search(r"^\s*\.step\b", cir_text, re.I | re.M))
    meta = getattr(data, "meta", {})
    if len(steps) < 2 and not has_step_line and "step_values" not in meta:
        return {}, [], []
    order = sorted(data.steps)
    name, vals = step_values(cir_text)
    cir_name = name if name is not None else None
    hdr = None
    if "step_values" in meta and "step_param" in meta:
        try:
            hv = [spice_number(t) for t in meta["step_values"].split(",")]
        except ValueError:
            hv = []
        if len(hv) == len(order):
            hdr = (cir_name if cir_name and cir_name.lower() == meta["step_param"].lower() else meta["step_param"], hv,
                   meta.get("step_source", "log"))
    if hdr:
        n, hv, src = hdr
        labels = {s: f"{n}={si(hv[order.index(s)]).replace(' ', '')}" for s in steps}
        return labels, [], [f"run {s} = {labels[s]} (source: {src})" for s in steps]
    warns = []
    if "step_values" in meta:
        warns.append("WARNING: CSV step_values do not match the number of runs; ignored")
    if name is not None and len(vals) != len(order):
        name, vals = None, f".step gives {len(vals)} value(s), the CSV has {len(order)} run(s)"
    if name is None:
        warns.append(f"WARNING: .step values not readable ({vals}); runs are labelled 'run n'")
        labels = {s: f"run {s}" for s in steps}
        return labels, warns, [f"run {s} = {labels[s]} (source: none)" for s in steps]
    line = [ln.split(";")[0].split() for ln in cir_text.splitlines() if re.match(r"\s*\.step\b", ln, re.I)][0]
    if any(t.lower() == "list" for t in line):
        vals = sorted(vals)
    if vals != sorted(vals):
        warns.append("WARNING: .step runs from a larger to a smaller value; the engine's run order is unknown, written order assumed")
    else:
        warns.append("WARNING: step order assumed ascending (not read from the raw/log)")
    labels = {s: f"{name}={si(vals[order.index(s)]).replace(' ', '')} [A]" for s in steps}
    return labels, warns, [f"run {s} = {labels[s][:-4]} (source: cir-ascending)" for s in steps]


# ---------------------------------------------------------------- footer
def analysis_lines(cir_text):
    out = []
    for ln in cir_text.splitlines():
        t = ln.split(";")[0].strip()
        if re.match(r"\.(tran|ac|dc|op|noise|step)\b", t, re.I):
            out.append(t)
    return out


def model_files(cir_path, cir_text):
    out = []
    for ln in cir_text.splitlines():
        m = re.match(r"\s*\.(?:include|inc|lib)\s+\"?([^\"\s]+)\"?", ln, re.I)
        if m:
            p = pathlib.Path(m.group(1))
            out.append((m.group(1), p if p.is_absolute() else pathlib.Path(cir_path).parent / p))
    return out


def footer(cir_path, csv_path, source, date, cir_text=None, simulator=""):
    """Footer lines. `simulator` (CONFIG key, T044) is printed next to the testbench SHA-256; empty = 'not stated' (not an error)."""
    cir_path = pathlib.Path(cir_path)
    text = cir_text if cir_text is not None else cir_path.read_text(encoding="utf-8", errors="replace")
    lines = [f"Testbench: {cir_path.name}  SHA256 {sha256(cir_path)}  |  simulator: {simulator or 'not stated'}  |  data: {pathlib.Path(csv_path).name}"]
    for name, p in model_files(cir_path, text):
        lines.append(f"Model: {name}  SHA256 {sha256(p) if p.is_file() else 'NOT FOUND'}")
    lines.append("Analysis: " + "  |  ".join(analysis_lines(text)))
    lines.append(f"{source}  |  run date {date}  |  label [C]; [M] = measured from the CSV")
    return lines


# ---------------------------------------------------------------- palette
# One ordered palette, assigned in trace order per panel (Okabe-Ito based; amber, red and purple are darkened to read on white:
# contrast against white >= 3:1, see contrast()). Line style alternates solid, dashed, solid, dashed ...: the dashed trace is
# drawn on top of the solid one, so two coincident traces (input = output) both stay visible; same width, no other styles, no
# default markers. Override per trace with color / ls / marker in CONFIG.
PALETTE = [("blue", "#0072B2"), ("red", "#C62828"), ("amber", "#A66F00"), ("green", "#009E73"), ("purple", "#6A3D9A"), ("black", "#000000")]
STYLES = ["-", "--"]          # "--" at lw 1.8 is a 6.7 pt dash and a 2.9 pt gap (14 px / 6 px in the 150 dpi PNG)


def luminance(hexcolor):
    r, g, b = (int(hexcolor.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(hexcolor, background="#ffffff"):
    """WCAG contrast ratio of a colour against the background."""
    a, b = sorted((luminance(hexcolor), luminance(background)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def trace_style(i, spec=None):
    """Colour, line style and marker of trace number i (0-based) of a panel; spec keys color / ls / marker override."""
    spec = spec or {}
    color = PALETTE[i % len(PALETTE)][1]
    return dict(color=spec.get("color", color), ls=spec.get("ls", STYLES[i % len(STYLES)]), marker=spec.get("marker"))


# ---------------------------------------------------------------- placement (free spots, no overlap)
def dense(points, step=0.01):
    """Points along the polyline (axes fractions), at most `step` apart, so a steep edge counts as covered."""
    out = [points[:1]]
    for a, b in zip(points[:-1], points[1:]):
        n = min(60, 1 + int(np.hypot(*(b - a)) / step))
        out.append(np.linspace(a, b, n + 1)[1:])
    return np.vstack(out)


def hits(pts, rect):
    x0, y0, x1, y1 = rect
    return int(((pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)).sum())


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def corner_spots(w, h, m=0.012):
    """Candidate rectangles with their text anchor (x, y, ha, va), legacy spot first (right middle)."""
    return [((1 - m - w, 0.5 - h / 2, 1 - m, 0.5 + h / 2), (1 - m, 0.5, "right", "center")),
            ((1 - m - w, 1 - m - h, 1 - m, 1 - m), (1 - m, 1 - m, "right", "top")),
            ((1 - m - w, m, 1 - m, m + h), (1 - m, m, "right", "bottom")),
            ((m, 1 - m - h, m + w, 1 - m), (m, 1 - m, "left", "top")),
            ((m, m, m + w, m + h), (m, m, "left", "bottom")),
            ((m, 0.5 - h / 2, m + w, 0.5 + h / 2), (m, 0.5, "left", "center")),
            ((0.5 - w / 2, 1 - m - h, 0.5 + w / 2, 1 - m), (0.5, 1 - m, "center", "top")),
            ((0.5 - w / 2, m, 0.5 + w / 2, m + h), (0.5, m, "center", "bottom"))]


def pick_spot(w, h, pts, taken):
    """Spot with the fewest trace samples under it and no overlap with `taken` rectangles. -> (cost, rect, anchor)."""
    best = None
    for rect, anchor in corner_spots(w, h):
        cost = hits(pts, rect) + 1000 * sum(overlap(rect, t) for t in taken)
        if best is None or cost < best[0]:
            best = (cost, rect, anchor)
    return best


def label_spot(px, py, w, h, pts, taken):
    """[M] label rectangle next to a point: the first offset with no overlap and no trace under it, else the cheapest."""
    d = 0.006
    offsets = [(d, -h - d), (d, d), (d, -2 * h - 2 * d), (d, h + 2 * d), (-w - d, -h - d), (-w - d, d),
               (d, -3 * h - 3 * d), (d, 2 * h + 3 * d), (-w - d, -2 * h - 2 * d), (-w - d, h + 2 * d)]
    best = None
    for dx, dy in offsets:
        rect = (px + dx, py + dy, px + dx + w, py + dy + h)
        out = (rect[0] < 0 or rect[1] < 0 or rect[2] > 1 or rect[3] > 1)
        cost = hits(pts, rect) + 1000 * sum(overlap(rect, t) for t in taken) + 5000 * out
        if best is None or cost < best[0]:
            best = (cost, rect)
        if cost == 0:
            break
    return best[1]


def loc_word(ha, va):
    v = {"top": "upper", "bottom": "lower", "center": "center"}[va]
    return "center" if (v, ha) == ("center", "center") else f"{v} {ha}"


# ---------------------------------------------------------------- plot
def view_y(y, view, name):
    if view == "mag_db":
        return 20 * np.log10(np.abs(y))
    if view == "phase_deg":
        return np.degrees(np.unwrap(np.angle(y)))
    if np.iscomplexobj(y):
        raise PlotkitError(f"{name} is complex: give view='mag_db' or 'phase_deg'")
    return y


def plot_result(data, panels, saves, cir, csv, out_dir, date, title="", source="", not_plotted=None, steps=(1,), xkind="time", simulator=""):
    """Draw result.svg + result.png into out_dir. -> dict(measures, limits, ok, svg, png, styles, legend, label_boxes).
    Legacy look: legend with the .save names (the same spelling as the red probe boxes of circuit.png), notes box, black
    measurement dots. Raises PlotkitError for a failed self-check, an unknown signal or a limit without a SPEC tag."""
    not_plotted = not_plotted or {}
    missing = unplotted(saves, panels, not_plotted)
    if missing:
        raise PlotkitError("self-check: .save signal(s) neither plotted nor listed in not_plotted: " + ", ".join(missing))
    canon = {s.lower(): s for s in saves}
    for p in panels:
        for t in p["traces"]:
            if "expr" in t:
                check_derived(t)
            elif t["name"].lower() not in canon:
                raise PlotkitError(f"plotted signal {t['name']} is not a .save name of the testbench")
    for k, reason in not_plotted.items():
        if not reason.strip():
            raise PlotkitError(f"not_plotted {k}: a reason is required")
    xs_all = np.concatenate([data.steps[s][data.xname] for s in steps])
    if xkind == "time":
        span = float(xs_all.max() - xs_all.min()) or 1.0
        scale, shown_unit = next(((sc, u) for sc, u in ((1, "s"), (1e-3, "ms"), (1e-6, "us"), (1e-9, "ns")) if span / sc >= 1), (1e-9, "ns"))
        xlabel, xunit = f"time ({shown_unit})", "s"
    elif xkind == "freq":
        scale, xunit, xlabel = 1.0, "Hz", "frequency (Hz)"
    else:
        scale, xunit, xlabel = 1.0, "", data.xname
    figw, figh = 11.0, 3.7 * len(panels) + 1.9
    fig, axes = plt.subplots(len(panels), 1, figsize=(figw, figh), sharex=True, squeeze=False)
    axes = axes[:, 0]
    fig.subplots_adjust(bottom=0.2 if len(panels) == 1 else 0.14, top=0.9, hspace=0.14)
    measures, limits, styles, legend, label_boxes = [], [], [], {}, {}
    logx = xkind == "freq"
    cir_text0 = pathlib.Path(cir).read_text(encoding="utf-8", errors="replace")
    run_labels, warnings, step_report = step_labels(cir_text0, data, steps)     # {} = single unlabelled run
    if not simulator:
        warnings = list(warnings) + ["WARNING: CONFIG key 'simulator' is missing; the footer says 'simulator: not stated' (e.g. 'ltspice 26.1.1' or 'qspice <version>')"]
    multi = len(steps) > 1
    for pi, (ax, p) in enumerate(zip(axes, panels)):
        series = []
        entries = []
        single_signal = len(p["traces"]) == 1
        for i, t in enumerate(p["traces"]):
            st = trace_style(i, t)
            derived = "expr" in t
            name = trace_name(t) if derived else canon[t["name"].lower()]
            for si_, s in enumerate(steps):
                if multi:    # colour per signal, line style per run (one signal: colour per run); T034
                    st = dict(trace_style(si_ if single_signal else i, t), ls=t.get("ls", STYLES[si_ % len(STYLES)]))
                    if "color" not in t:
                        st["color"] = PALETTE[(si_ if single_signal else i) % len(PALETTE)][1]
                if derived:
                    x, y = derived_series(data, t, s)
                else:
                    x, y = data.series(t["name"], s)
                    y = view_y(y, t.get("view", "real"), t["name"])
                text = f"{name}  {run_labels[s]}" if run_labels else name
                me = max(1, len(x) // 12) if st["marker"] else None
                z = 2 if st["ls"] in ("-", "solid") else 3          # the dashed trace goes on top of the solid one
                (ax.semilogx if logx else ax.plot)(x / scale, y, color=st["color"], ls=st["ls"], lw=1.8, marker=st["marker"],
                                                   ms=5, markevery=me, zorder=z, label=text)
                series.append((x / scale, np.real(y)))
                styles.append(dict(panel=pi, name=name, step=s, label=text, **st))
                entries.append(text)
        legend[pi] = entries
        dtr = [t for t in p["traces"] if "expr" in t]
        ylabel = p.get("ylabel", "")
        if dtr:
            units = ", ".join(dict.fromkeys(f"{t['unit']}" + (f" (x{t['scale']:g})" if t.get("scale", 1.0) != 1.0 else "") for t in dtr))
            if not ylabel:
                ylabel = f"difference [{units}]"
            elif not all(f"({t['unit']})" in ylabel for t in dtr):
                ylabel += f" [{units}]"
        p = dict(p, ylabel=ylabel)
        lines, dots = [], []
        for m in p.get("measures", []):
            r = measure(data, m, m.get("step", steps[0]), xunit)
            measures.append(r)
            lines.append(r["line"])
            if r["point"]:
                ax.plot([r["point"][0] / scale], [r["point"][1]], "o", color=INK, ms=4, zorder=5)
                dots.append((r["point"][0] / scale, r["point"][1], f"[M] {r['label']}"))
        limit_marks = []
        for lim in p.get("limits", []):
            r = judge(data, lim, steps)
            limits.append(r)
            bad = not r["ok"]
            ax.axhline(r["value"], color=RED if bad else GREY, lw=1.1, ls="--")
            tag = f"{r['spec']} {r['kind']} {r['value']:g} {r['unit']}"
            limit_marks.append((r["value"], r["kind"], tag, bad))
            lines.append(r["line"])
        ax.set_ylabel(p.get("ylabel", ""))
        ax.grid(True, alpha=0.3)
        ax.relim()
        ax.autoscale_view()
        aw = ax.get_position().width * figw
        ah = ax.get_position().height * figh

        def to_frac(xv, yv):
            xlo, xhi = ax.get_xlim()
            ylo, yhi = ax.get_ylim()
            fx = (np.log10(np.maximum(xv, 1e-300)) - np.log10(xlo)) / (np.log10(xhi) - np.log10(xlo)) if logx else (xv - xlo) / (xhi - xlo)
            return fx, (yv - ylo) / (yhi - ylo)

        def traces_frac():
            pts = [dense(np.column_stack(to_frac(xv, yv))) for xv, yv in series]
            return np.vstack(pts)
        pts = traces_frac()
        taken = []
        for v, kind, tag, bad in limit_marks:                       # limit tag at the left edge, above (max) or below (min) its line
            w, h = (len(tag) * 8 * 0.55 / 72) / aw, (8 * 1.4 / 72) / ah
            fy = to_frac(0.0, v)[1]
            taken.append((0.005, fy if kind == "max" else fy - h, 0.005 + w, fy + h if kind == "max" else fy))
            ax.text(0.005, v, tag, transform=ax.get_yaxis_transform(), ha="left", va="bottom" if kind == "max" else "top", fontsize=8,
                    color=RED if bad else GREY)
        notes_rect = None
        if lines:
            wrapped = [textwrap.fill(ln, 112, subsequent_indent="    ") for ln in lines]
            nl_ = sum(w_.count("\n") + 1 for w_ in wrapped)
            w = min(0.95, (max(len(s_) for w_ in wrapped for s_ in w_.split("\n")) * 7.5 * 0.55 / 72 + 0.15) / aw)
            h = (nl_ * 7.5 * 1.45 / 72 + 0.12) / ah
            cost, rect, anchor = pick_spot(w, h, pts, taken)
            if cost > 0:                                              # no free spot: headroom above the data, notes on top
                lo, hi = ax.get_ylim()
                frac = min(0.7, h + 0.05)
                ax.set_ylim(lo, hi + (hi - lo) * frac / (1 - frac))
                pts = traces_frac()
                cost, rect, anchor = pick_spot(w, h, pts, taken)
            ax.text(anchor[0], anchor[1], "\n".join(wrapped), transform=ax.transAxes, fontsize=7.5, ha=anchor[2], va=anchor[3],
                    multialignment="left", bbox=dict(fc="#f8fafc", ec="#cbd5e1"))
            taken.append(rect)
            notes_rect = rect
        lw_ = (max(len(e) for e in entries) * 8 * 0.62 / 72 + 0.95) / aw
        lh_ = (len(entries) * 8 * 1.9 / 72 + 0.3) / ah
        lcost, lrect, anchor = pick_spot(lw_, lh_, pts, taken)
        ax.legend(loc=loc_word(anchor[2], anchor[3]), bbox_to_anchor=(anchor[0], anchor[1]), borderaxespad=0, fontsize=8)
        taken.append(lrect)
        boxes = []
        for xv, yv, text in dots:
            px, py = (float(v) for v in to_frac(xv, yv))
            w, h = (len(text) * 7 * 0.55 / 72) / aw, (7 * 1.4 / 72) / ah
            rect = label_spot(px, py, w, h, pts, taken)
            ax.text(rect[0], rect[1], text, transform=ax.transAxes, fontsize=7, color=INK, ha="left", va="bottom")
            taken.append(rect)
            boxes.append(dict(text=text, rect=rect))
        label_boxes[pi] = dict(labels=boxes, notes=notes_rect, legend=lrect, legend_hits=hits(pts, lrect),
                               notes_hits=hits(pts, notes_rect) if notes_rect else 0)
    axes[-1].set_xlabel(xlabel)
    fig.suptitle(textwrap.fill(title, 125), fontsize=10)
    cir_text = pathlib.Path(cir).read_text(encoding="utf-8", errors="replace")
    foot = "\n".join(textwrap.fill(ln, 215) for ln in footer(cir, csv, source, date, cir_text, simulator))
    for ln_not in sorted(not_plotted):
        foot += f"\nnot plotted: {ln_not}: {not_plotted[ln_not]}"
    internal = [s for s in dict.fromkeys(t.get("name") for p in panels for t in p["traces"] if "expr" not in t)
                if re.fullmatch(r"v\([^,():]+(?::[^,():]+)+\)", s or "", re.I)]
    if internal:                      # T052: hierarchical .save names are not probe boxes of circuit.png
        foot += "\ninternal node (not drawn in circuit.png): " + ", ".join(canon[s.lower()] for s in internal)
    fig.text(0.01, 0.005, foot, fontsize=6.4, color=GREY, va="bottom", ha="left")
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    svg = out_dir / "result.svg"
    fig.savefig(str(svg), format="svg", metadata={"Date": None})
    png = svg.with_suffix(".png")      # PNG straight from matplotlib: the SVG renderer of PyMuPDF draws no dashes (line styles must show)
    fig.savefig(str(png), format="png", dpi=150, metadata={"Software": None})
    plt.close(fig)
    return dict(measures=measures, limits=limits, ok=all(r["ok"] for r in limits), svg=svg, png=png, styles=styles, legend=legend,
                label_boxes=label_boxes, warnings=warnings, step_report=step_report)


def run(config, argv=None):
    """Result script entry: plots, prints [M] lines and PASS/FAIL per limit. -> exit code (0 ok, 1 FAIL, 2 unusable input)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--cir", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    a = ap.parse_args(argv)
    try:
        data = Data(a.csv)
        saves = []
        for ln in pathlib.Path(a.cir).read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.strip().lower().startswith(".save"):
                saves += ln.split(";")[0].split()[1:]
        res = plot_result(data, config["panels"], saves, a.cir, a.csv, a.out, a.date, config.get("title", ""), config.get("source", ""),
                          config.get("not_plotted"), tuple(config.get("steps", (1,))), config.get("xkind", "time"),
                          config.get("simulator", ""))
    except (PlotkitError, OSError, KeyError, ValueError) as e:
        print(f"ERROR: {type(e).__name__}: {e}")
        return 2
    for w in res["warnings"]:
        print(w)
    for ln in res["step_report"]:
        print(ln)
    for m in res["measures"]:
        print(m["line"])
    for r in res["limits"]:
        print(r["line"])
    print(f"{'OK' if res['ok'] else 'FAILED'} {res['svg']}: {len(res['measures'])} measurements, {len(res['limits'])} limits")
    return 0 if res["ok"] else 1

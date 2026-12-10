"""Run an LTspice netlist headless with a progress watchdog, parse its log and export the .raw to the plotkit CSV (00_coordination/T041).

Usage
    python toolbox\\ltspice-sim\\run_ltspice.py sim\\<tb>.cir --simdir sim [--long] [--timeout SECONDS] [--out DIR] [--max-points N] [--poll SECONDS]
                                 [--canary [<canary>.cir]] [--keep-raw] [--max-raw-mb MB] [--allow-parallel]
    LTspice.exe: environment variable LTSPICE_EXE, else C:\\Program Files\\ADI\\LTspice\\LTspice.exe (KH-051). A LTSPICE_EXE ending
    in .py is started through the running Python (test hook for the offline stub). The call is `LTspice.exe -b <tb>.cir` in the
    netlist folder (KH-042). Never LTspice's MCP bridge.

Outputs
    next to the netlist (LTspice's own):   <stem>.log, <stem>.raw
    next to the log (watchdog):            <stem>_lt.progress.json (latest state), <stem>_lt.progress.log (one line per poll)
    in --out (default <simdir>\\out):       <stem>_lt.csv (qraw_export layout + "; tool=run_ltspice" in line 1, read unchanged by
                                           docs\\sim\\plotkit.py), <stem>_lt.summary.md
    Every file the tool writes itself carries the suffix _lt, so it never replaces a QSPICE file of the same stem (run_sim.ps1 /
    qraw_export.py write <stem>.csv, <stem>.log, <stem>.meas.txt in sim\\out). An existing <stem>_lt.csv / .summary.md without the tool
    marker, or a <stem>.log / .raw / .op.raw / .log.raw next to the netlist that is not LTspice's (no "LTspice" in its head and no
    earlier <stem>_lt.progress.json), stops the run before anything is written (exit 2).
One process at a time (T045): before each run a process snapshot (PowerShell Get-CimInstance Win32_Process) is taken; LTspice.exe,
    QSPICE64.exe / QSPICE.exe / QUX.exe / QPOST.exe, and python / PowerShell processes whose command line contains run_ltspice or
    run_sim stop the run (names and PIDs printed, nothing written, exit 2). The tool's own PID, its ancestors and its children are
    excluded; no process is ever killed except the tool's own child tree on timeout / size stop. --allow-parallel skips the check
    with one WARNING (only when the engineer's prompt explicitly asks for several instances). The count of LTspice.exe at start and
    at end and the list at start go into <stem>_lt.progress.json ("process_snapshot") and <stem>_lt.summary.md.

Exit codes (same family as toolbox\\qspice-sim\\run_sim.ps1)
    0  ok
    1  simulation failed: no fresh .log/.raw, a failure line in the log (Fatal error, Timestep too small, Singular matrix,
       "Simulation stopped by user"), unreadable .raw, a LONG testbench without --long, OR the hard timeout (the timeout
       returns 1; the progress file says status=timeout)
    2  usage / environment (differs from run_sim, where a missing -SimDir is 1): bad arguments, --simdir or netlist missing,
       another simulator process running, an output file that is not this tool's, LTspice.exe not found. Message: "run_ltspice.py: LTspice executable not found: <path> (set LTSPICE_EXE or install LTspice there)"
    3  MISSING / FORBIDDEN MODEL or include: file not found, not a SPICE model, subckt undefined, include outside the module,
       include into the LTspice installation folder without "* LTSPICE_LIB_OK: <file>" (KH-050), or LTspice itself reports
       "Could not open" / "Unknown subcircuit"
    4  DATA RULE: a .tran netlist without a non-empty .save list (KH-017), not simulated
    5  NUMERICAL ACCURACY: a canary_err_pct_* .meas above 0.01 % (or missing / nan / failed) in the --canary netlist (or in the
       testbench itself); with --canary the canary runs first and the testbench is not run after a failure
    Return code (measured T042 4e, LTspice 26.1.1): 0 on a good run, 1 on a syntax error, a missing .include and a paralleled-voltage-source
    circuit; the tool treats a non-zero code as a failure and ALSO decides from the log and the .raw (a failed run may leave an empty .raw).
    --canary alone: the testbench itself is the canary; --canary <netlist>: that netlist runs first, the testbench only after it passed.
    --clean-raw is the default: after a finished, clean run (no failure line, CSV written, canary passed) the tool deletes <stem>.raw and
    <stem>.op.raw itself and logs name and size; on any failure, timeout or size stop the .raw is kept. --keep-raw keeps it always.
    --max-raw-mb (default 200): the watchdog stops a run whose .raw grew beyond it (status raw_limit in the progress file); the check runs
    once per --poll, so the file can overshoot by roughly poll x write rate. A pre-run estimate of the .raw size is printed as a WARNING.
    A .tran netlist with no .save line at all, or an empty one, stops with exit 4 (LTspice then saves every node and current).

Time axis: abs(raw time) + the header 'Offset:' (= .tran Tstart; the raw time of a run with Tstart starts at 0, measured T042 4f ii).
No negative time sample was seen in the T042 files; abs() is kept as a guard [A]. Header flag 'double' (.options numdgt>6): every
variable is float64 (T042 4c).
.dc / .op / .noise runs (header Plotname other than Transient, T052): the x column is the real SIGNED sweep value, never |x| + Offset;
a sign change or a descending sweep is never a step, a new step only comes from a stepped raw (.step or a second sweep variable) where the
axis turns against the sweep direction. Raw size estimate: .dc from the exact point count; .op and an uncountable .dc print nothing.
"""

SKILL_VERSION = "3.0.0"
import argparse
import importlib.metadata
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "common"))  # toolbox\common\qraw_export.py
import qraw_export  # noqa: E402  (keep_indices / step_info: one implementation of the CSV layout)

VERSION = "1"
DEFAULT_EXE = r"C:\Program Files\ADI\LTspice\LTspice.exe"
DEFAULT_TIMEOUT = 30 * 60
LONG_TIMEOUT = 4 * 3600
CANARY_LIMIT = 0.01          # percent, as run_sim.ps1 (Rule 8)
LOG_TAIL = 30
SUFFIX_LT = "_lt"                  # every file the tool writes itself: <stem>_lt.csv / .summary.md / .progress.json / .progress.log (T045)
TOOL_MARK = "tool=run_ltspice"     # marker in line 1 of the CSV; the summary carries "tool: run_ltspice.py"
WATCH_EXES = {"ltspice.exe", "qspice64.exe", "qspice.exe", "qux.exe", "qpost.exe"}      # names toolbox\qspice-sim\run_sim.ps1 knows + LTspice
SCRIPT_HOSTS = ("python", "py.exe", "pythonw", "powershell", "pwsh")                      # hosts of run_ltspice.py / run_sim.ps1
MAX_SAVE_SIGNALS = 50
DEFAULT_MAX_RAW_MB = 200

# ------------------------------------------------------------------ one-process lock (T045)


def process_snapshot():
    """[{name, pid, ppid, cmd}] of all processes. Windows: PowerShell Get-CimInstance Win32_Process; elsewhere: ps. No package."""
    out = []
    try:
        if sys.platform == "win32":
            ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
                  "Select-Object Name,ProcessId,ParentProcessId,CommandLine | ConvertTo-Json -Compress")
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=60)
            data = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
            for d in (data if isinstance(data, list) else [data]):
                out.append({"name": d.get("Name") or "", "pid": d.get("ProcessId"), "ppid": d.get("ParentProcessId"),
                            "cmd": d.get("CommandLine") or ""})
        else:
            r = subprocess.run(["ps", "-eo", "pid=,ppid=,comm=,args="], capture_output=True, text=True, timeout=30)
            for ln in r.stdout.splitlines():
                p = ln.split(None, 3)
                if len(p) >= 3:
                    out.append({"name": p[2], "pid": int(p[0]), "ppid": int(p[1]), "cmd": p[3] if len(p) > 3 else ""})
    except Exception as e:                                   # a failed snapshot must not hide itself
        out.append({"name": "SNAPSHOT-FAILED", "pid": 0, "ppid": 0, "cmd": str(e)})
    return out


def watched(snap, own_pid=None):
    """Processes that forbid a new run: LTspice / QSPICE executables and python / PowerShell hosts of run_ltspice / run_sim.
    The own PID, its ancestors (the shell or launcher that started the tool) and its own children are excluded."""
    own_pid = os.getpid() if own_pid is None else own_pid
    by_pid = {p["pid"]: p for p in snap}
    skip, pid = set(), own_pid
    while pid in by_pid and pid not in skip:
        skip.add(pid)
        pid = by_pid[pid]["ppid"]
    skip.add(own_pid)
    hits = []
    for p in snap:
        if p["pid"] in skip or p["ppid"] == own_pid or p["name"] == "SNAPSHOT-FAILED":
            continue
        n, cmd = p["name"].lower(), p["cmd"].lower()
        if n in WATCH_EXES or (n.startswith(SCRIPT_HOSTS) and ("run_ltspice" in cmd or "run_sim" in cmd)):
            hits.append(p)
    return hits


def count_ltspice(snap):
    return sum(1 for p in snap if p["name"].lower() == "ltspice.exe")


def owned_by_tool(path, kind):
    """True when the file carries this tool's marker (csv: line 1; summary: first lines)."""
    try:
        head = read_text(path)[:4000]
    except OSError:
        return False
    return (TOOL_MARK in head.split("\n", 1)[0]) if kind == "csv" else ("tool: run_ltspice.py" in head)


def foreign_ltspice_file(path, progress):
    """True when `path` exists next to the netlist but is neither LTspice's (no 'LTspice' in its head) nor from an earlier run of this
    tool (no progress file of the stem). Such a file, e.g. a QSPICE or hand-made file of the same stem, is never replaced."""
    if not path.exists() or progress.exists():
        return False
    with open(path, "rb") as fh:
        head = fh.read(4000)
    return b"LTspice" not in head and "LTspice".encode("utf-16-le") not in head


# ------------------------------------------------------------------ netlist helpers


def read_text(path):
    """LTspice logs and netlists: single-byte text (KH-045b); a UTF-16 BOM is honoured, bad bytes are replaced."""
    b = pathlib.Path(path).read_bytes()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    return b.decode("utf-8", "replace")


def logical_lines(path):
    """[(line_no, text)] with comments dropped and '+' continuations joined."""
    out = []
    for no, raw in enumerate(read_text(path).splitlines(), 1):
        s = raw.strip()
        if not s or s[0] in "*;":
            continue
        s = re.split(r"\s;", s, 1)[0].strip()
        if s.startswith("+") and out:
            out[-1] = (out[-1][0], out[-1][1] + " " + s[1:].strip())
        else:
            out.append((no, s))
    return out


SUFFIX = {"t": 1e12, "g": 1e9, "k": 1e3, "m": 1e-3, "u": 1e-6, "µ": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
NUM_RE = re.compile(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)([a-zµ]*)$", re.I)


def spice_number(tok):
    m = NUM_RE.match(tok.strip())
    if not m:
        return None
    v, suf = float(m.group(1)), m.group(2).lower()
    if suf.startswith("meg"):
        return v * 1e6
    if suf.startswith("mil"):
        return v * 25.4e-6
    return v * SUFFIX.get(suf[:1], 1.0)


def tran_stop(lines):
    """Tstop of the first .tran line, or None (unparseable / unknown expression)."""
    return tran_params(lines)[0]


def eval_value(tok, params):
    """Number of a .tran field: plain SPICE number, {param} or a simple {expression} of numbers and .param names (+ - * / parentheses); else None."""
    inner = tok.strip()
    braced = inner.startswith("{") and inner.endswith("}")
    inner = inner.strip("{}")
    if not braced and (v := spice_number(params.get(inner.lower(), inner))) is not None:
        return v

    def one(m):
        w = m.group(0)
        v = spice_number(params.get(w.lower(), w))
        if v is None:
            raise ValueError(w)
        return repr(v)
    try:
        expr = re.sub(r"[A-Za-z_]\w*|\d+\.?\d*(?:e[-+]?\d+)?[a-zµ]*|\.\d+(?:e[-+]?\d+)?[a-zµ]*", one, inner)
        return float(eval(expr, {"__builtins__": {}}, {})) if re.fullmatch(r"[0-9eE+\-*/(). ]+", expr) else None
    except Exception:
        return None


def tran_params(lines):
    """(Tstop, Tstart, Tmax) of the first .tran line; None where absent or unparseable. Syntax: .tran Tstep Tstop [Tstart [dTmax]] | .tran Tstop"""
    params = {}
    for _, s in lines:
        m = re.match(r"\.param\s+(.*)$", s, re.I)
        if m:
            for k, v in re.findall(r"(\w+)\s*=\s*(\S+)", m.group(1)):
                params[k.lower()] = v
    for _, s in lines:
        if re.match(r"\.tran\b", s, re.I):
            toks = [t for t in s.split()[1:] if "=" not in t and t.lower() not in ("uic", "startup", "steady", "nodiscard")]
            vals = [eval_value(t, params) for t in toks]
            if not vals:
                return None, None, None
            if len(vals) == 1:
                return vals[0], None, None
            vals += [None] * (4 - len(vals))
            return vals[1], vals[2], vals[3]
    return None, None, None


def save_signals(lines):
    """Tokens of all .save lines (each V(x) / I(x) / Id(x) counts as one variable; a wildcard cannot be counted)."""
    sig = []
    for _, s in lines:
        if re.match(r"\.save\b", s, re.I):
            sig += s.split()[1:]
    return sig


def dc_points(lines):
    """Point count of the first .dc line (product over its sweep variables: `.dc src start stop step [src2 start stop step]`), or None."""
    for _, s in lines:
        if re.match(r"\.dc\b", s, re.I):
            toks = s.split()[1:]
            if not toks or len(toks) % 4:
                return None
            pts = 1
            for k in range(0, len(toks), 4):
                a, b, st = (spice_number(t) for t in toks[k + 1:k + 4])
                if None in (a, b, st) or st == 0 or (b - a) / st < 0:
                    return None
                pts *= int(round((b - a) / st, 6) // 1) + 1
            return pts
    return None


def dc_estimate(lines):
    """(bytes, formula) for a .dc run from its exact point count (points x saved vectors x bytes per value, x .step list count); the
    same record layout as .tran (float64 sweep value + float32 per saved vector). (None, None) = nothing to say and nothing printed:
    .op has one point, and a .dc with a wildcard / empty .save or an unparseable sweep cannot be counted. (None, text) = a netlist
    with no analysis this tool can estimate (keeps the old warning)."""
    if any(re.match(r"\.op\b", s, re.I) for _, s in lines) and not any(re.match(r"\.(tran|dc)\b", s, re.I) for _, s in lines):
        return None, None
    pts = dc_points(lines)
    if pts is None:
        return (None, None) if any(re.match(r"\.dc\b", s, re.I) for _, s in lines) else (None, "no parseable .tran Tstop")
    sig = save_signals(lines)
    if not sig or any("*" in t for t in sig):
        return None, None
    text = "\n".join(s for _, s in lines)
    dbl = any(float(v) > 6 for v in re.findall(r"numdgt\s*=\s*([0-9.]+)", text, re.I))
    rec = 8 * (len(sig) + 1) if dbl else 8 + 4 * len(sig)
    m = re.search(r"^\.step\b.*\blist\s+(.*)$", text, re.I | re.M)
    steps = len(m.group(1).split()) if m else 1
    return int(pts * rec * steps + 1000), (f"points = .dc sweep count = {pts}; bytes = points x {rec} B/record "
                                           f"({'8 x (n+1), double' if dbl else '8 + 4 x n'}, n = {len(sig)} saved) x {steps} step(s) + ~1000 B header")


def raw_estimate(lines):
    """(bytes or None, formula text). Upper-bound guide [A]: points = (Tstop - Tstart) / max step, bytes = points x record x steps.
    Max step = Tmax if given, else (Tstop - Tstart) / 1024 (measured once, T042 4g; a Tmax above that default is honoured, 4f iii)."""
    tstop, tstart, tmax = tran_params(lines)
    if not tstop:
        return dc_estimate(lines)
    span = tstop - (tstart or 0.0)
    step = tmax if tmax else span / 1024
    pts = span / step
    sig = save_signals(lines)
    if not sig or any("*" in t for t in sig):
        return None, "number of saved variables unknown (wildcard or empty .save)"
    nsig = len(sig)
    text = "\n".join(s for _, s in lines)
    dbl = any(float(v) > 6 for v in re.findall(r"numdgt\s*=\s*([0-9.]+)", text, re.I))
    rec = 8 * (nsig + 1) if dbl else 8 + 4 * nsig
    steps = 1
    m = re.search(r"^\.step\b.*\blist\s+(.*)$", text, re.I | re.M)
    if m:
        steps = len(m.group(1).split())
    est = int(pts * rec * steps + 1000)
    return est, (f"points = (Tstop - Tstart) / max step = ({tstop:g} - {tstart or 0:g}) / {step:g} = {pts:.0f}; "
                 f"bytes = points x {rec} B/record ({'8 x (n+1), double' if dbl else '8 + 4 x n'}, n = {nsig} saved) x {steps} step(s) + ~1000 B header")


def meas_names(lines):
    names = []
    for _, s in lines:
        m = re.match(r"\.meas(?:ure)?\s+\w+\s+(\w+)", s, re.I)
        if m:
            names.append(m.group(1))
    return names


def prechecks(cir, simdir, exe, long_ok):
    """Return (code, [messages]); code 0 when the netlist may be run."""
    cir = pathlib.Path(cir)
    msgs = []
    lines = logical_lines(cir)
    text = read_text(cir)
    is_long = bool(re.search(r"^\*\s*RUN_CLASS:\s*LONG\b", text, re.I | re.M))
    if is_long and not long_ok:
        return 1, [f"HALT - LONG testbench (Rule 8): add --long once the engineer has approved the run. Not simulated."], is_long
    module = simdir.parent
    models = simdir / "models"
    lib_ok = {x.strip().lower().replace("/", "\\") for x in re.findall(r"^\*\s*LTSPICE_LIB_OK:\s*(.+?)\s*$", text, re.I | re.M)}
    forbidden = [exe.parent.resolve(), pathlib.Path(DEFAULT_EXE).parent]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        forbidden.append(pathlib.Path(local) / "LTspice")

    def inside(p, root):
        try:
            p.resolve().relative_to(root.resolve())
            return True
        except (ValueError, OSError):
            return False

    problems, defined, seen = [], set(), set()
    queue = [cir]
    while queue:
        f = queue.pop(0)
        if f in seen:
            continue
        seen.add(f)
        for no, s in (lines if f == cir else logical_lines(f)):
            m = re.match(r'\.(?:include|inc|lib)\s+(?:"([^"]+)"|(\S+))', s, re.I)
            if m:
                ref = m.group(1) or m.group(2)
                rel = not os.path.isabs(ref)
                cands = [pathlib.Path(ref)] if not rel else [cir.parent / ref, f.parent / ref]
                path = next((c for c in cands if c.is_file()), cands[0])
                where = f"{f.name}:{no}"
                if not path.is_file():
                    problems.append(f"{where}: model file not found: '{ref}' (expected at {path})")
                    continue
                key = ref.lower().replace("/", "\\")
                if any(inside(path, r) for r in forbidden):
                    if key not in lib_ok and path.name.lower() not in lib_ok:
                        problems.append(f"{where}: '{ref}' points into the LTspice installation folder; never use LTspice library "
                                        f"files (KH-050) - put the vendor model in {models} or list it as '* LTSPICE_LIB_OK: {path.name}'")
                        continue
                elif not (inside(path, models) or (rel and inside(path, module))):
                    problems.append(f"{where}: '{ref}' is outside {models} and outside the module {module}")
                    continue
                head = next((ln for ln in read_text(path).splitlines()[:20] if ln.strip()), "")
                if re.match(r"\s*(EESchema-LIBRARY|\(kicad_symbol_lib)", head):
                    problems.append(f"{where}: '{ref}' is a CAD SYMBOL library, not a SPICE model")
                elif not re.search(r"^\s*\.(subckt|model)\s", read_text(path), re.I | re.M):
                    problems.append(f"{where}: '{ref}' contains no .SUBCKT or .MODEL declaration - not a SPICE model file")
                else:
                    queue.append(path)
            m = re.match(r"\.subckt\s+(\S+)", s, re.I)
            if m:
                defined.add(m.group(1).upper())
    for no, s in lines:
        if re.match(r"x\S*\s", s, re.I):
            # 00_coordination/T002: `PARAMS:` (any case) and everything after it is the parameter list, not the subckt name
            toks = [t for t in re.split(r"(?i)(?:^|\s)PARAMS:", s, maxsplit=1)[0].split()[1:] if "=" not in t]
            if re.search(r"(?i)(?:^|\s)PARAMS:", s) and not toks:
                problems.append(f"{cir.name}:{no}: 'PARAMS:' on an X line but no subcircuit name before it")
            elif toks and toks[-1].upper() not in defined:
                problems.append(f"{cir.name}:{no}: subcircuit '{toks[-1]}' is not defined in the netlist or any included model file")
    if problems:
        return 3, ["HALT - MISSING MODEL (Model Pre-loading Doctrine). Not simulated."] + [f"    - {p}" for p in problems], is_long
    if any(re.match(r"\.tran\b", s, re.I) for _, s in lines):
        saves = [s for _, s in lines if re.match(r"\.save\b", s, re.I)]
        nsave = len(save_signals(lines))
        if nsave > MAX_SAVE_SIGNALS:
            msgs.append(f"WARNING: .save lists {nsave} signals (> {MAX_SAVE_SIGNALS}); keep only the signals the .meas lines and analyzers read")
        if any("*" in t for t in save_signals(lines)):
            msgs.append("WARNING: .save contains a wildcard; LTspice then saves every matching node and current")
        if not any(len(s.split()) > 1 for s in saves):
            return 4, ["HALT - DATA RULE (Rule 6 / KH-017, KH-031): .tran without a non-empty .save list (no .save line saves every node and current, T042 4d). Add '.save <only the signals "
                       "the .meas lines and analyzers read>'. Not simulated."], is_long
    return 0, msgs, is_long


# ------------------------------------------------------------------ .raw reader


class RawFile:
    """Minimal LTspice .raw reader: UTF-16LE header, then float64 time + float32 variables (or float64 for all, or complex
    float64 for AC), the layout being chosen from the header counts and the file size (KH-044, KH-052)."""
    MARK = "Binary:\n".encode("utf-16-le")

    def __init__(self, path, partial=False):
        self.path = pathlib.Path(path)
        h = read_header(self.path)
        if h is None:
            raise ValueError(f"{path}: no 'Binary:' marker in the header")
        self.off, self.flags, self.npts_hdr, self.names, self.kinds, self.time_offset = h
        self.nv = len(self.names)
        self.complex = "complex" in self.flags
        if "fastaccess" in self.flags:
            raise ValueError(f"{path}: 'fastaccess' (variable-major) layout is not supported")
        size = self.path.stat().st_size - self.off
        n = self.npts_hdr
        nv = self.nv
        if self.complex:
            rec, kinds = 16 * nv, [("c", "<c16")] * nv
        elif "double" in self.flags.split() or (size == 8 * nv * n and n and size != (8 + 4 * (nv - 1)) * n):
            rec, kinds = 8 * nv, [("c", "<f8")] * nv      # numdgt>6: header flag 'double', every variable float64 (T042 4c)
        else:
            rec, kinds = 8 + 4 * (nv - 1), [("c", "<f8")] + [("c", "<f4")] * (nv - 1)
        self.rec = rec
        if size != rec * n:
            if not partial:
                raise ValueError(f"{path}: {size} data bytes do not match No. Points {n} x {rec} bytes")
            n = size // rec
        self.npts = n
        self.dtype = np.dtype([(f"c{k}", t) for k, (_, t) in enumerate(kinds)])
        self.mm = np.memmap(self.path, dtype=self.dtype, mode="r", offset=self.off, shape=(n,)) if n else None
        self.stepped = "stepped" in self.flags
        self.plotname = plotname_of(self.path)
        # abscissa kinds (T052): time axis (Transient, or no Plotname) = abs + Offset; every other real axis (.dc sweep, .op, .noise)
        # is the signed sweep value; complex (.ac) stays as qraw_export reads it
        self.signed = not self.complex and bool(self.plotname) and not self.plotname.lower().startswith("transient")

    def column(self, k):
        return np.asarray(self.mm[f"c{k}"]) if self.mm is not None else np.zeros(0)

    def abscissa(self):
        x = self.column(0)
        x = x.real if self.complex else x.astype(np.float64)
        if self.complex or self.signed:
            return x          # .dc: the real signed sweep value (T052; |x| made a sign change look like a new step)
        return np.abs(x) + self.time_offset    # header 'Offset:' = .tran Tstart (T042 4f ii)

    def get_trace(self, name):
        """Case-insensitive lookup that returns the column of the printed spelling (LTspice names are case-insensitive)."""
        low = name.lower()
        for k, nm in enumerate(self.names):
            if nm.lower() == low:
                return self.column(k)
        raise KeyError(name)

    def close(self):
        self.mm = None


def header_text(path):
    """(offset of the 'Binary:' marker, decoded header text) or None while the header is incomplete."""
    with open(path, "rb") as fh:
        head = fh.read(1 << 20)
    k = -1
    while True:
        k = head.find(RawFile.MARK, k + 1)
        if k < 0:
            return None
        if k % 2 == 0:
            break
    return k, head[:k].decode("utf-16-le", "replace")


def plotname_of(path):
    """Header 'Plotname:' ('Transient Analysis', 'DC transfer characteristic', 'Operating Point', ...) or ''."""
    h = header_text(path)
    m = re.search(r"Plotname:\s*(.*)", h[1]) if h else None
    return m.group(1).strip() if m else ""


def read_header(path):
    """(data_offset, flags, no_points, names, kinds) or None while the header is incomplete."""
    h = header_text(path)
    if h is None:
        return None
    k, txt = h
    flags = re.search(r"Flags:\s*(.*)", txt)
    npts = re.search(r"No\. Points:\s*(\d+)", txt)
    names = re.findall(r"^\t\d+\t(\S+)\t(\S+)", txt, re.M)
    off = re.search(r"Offset:\s*(\S+)", txt)
    return k + len(RawFile.MARK), (flags.group(1) if flags else ""), (int(npts.group(1)) if npts else 0), \
        [n for n, _ in names], [t for _, t in names], (float(off.group(1)) if off else 0.0)


def raw_progress(path):
    """(points, t_reached) from the growing file without reading it: header + size, last time sample (abs)."""
    p = pathlib.Path(path)
    if not p.is_file():
        return 0, None
    h = read_header(p)
    if h is None:
        return 0, None
    off, flags, _, names, _, toff = h
    nv = len(names)
    # record size from the header flags: 'double' (numdgt>6) = all float64; otherwise float64 time + float32 (T042 4c, KH-052)
    rec = 16 * nv if "complex" in flags else (8 * nv if "double" in flags.split() else 8 + 4 * (nv - 1))
    pts = max(0, (p.stat().st_size - off) // rec) if nv else 0
    if pts == 0:
        return 0, None
    with open(p, "rb") as fh:
        fh.seek(off + (pts - 1) * rec)
        t = struct.unpack("<d", fh.read(8))[0]
    return pts, abs(t) + (0.0 if "complex" in flags else toff)


def step_bounds(x, cplx, signed=False, stepped=False):
    """Step boundaries of the abscissa. Time axis: a sample that goes back in time starts a new run. Signed sweep axis (.dc, T052):
    only a stepped raw has several runs, and a run starts where the axis turns against the sweep direction of the first run; a sign
    change of x, or a descending sweep, is never a step."""
    if cplx:
        return qraw_export.step_bounds(x, True)
    if signed:
        if not stepped or len(x) < 3:
            return [0, len(x)]
        d = next((1 if x[i] > x[i - 1] else -1 for i in range(1, len(x)) if x[i] != x[i - 1]), 1)
        return [0] + [i for i in range(1, len(x)) if (x[i] - x[i - 1]) * d < 0] + [len(x)]
    return [0] + [i for i in range(1, len(x)) if x[i] < x[i - 1]] + [len(x)]


def step_values_from_log(raw_path, nsteps):
    """qraw_export.step_info (k of K steps lines), else the plain '.step p=v' lines in encounter order, one parameter, nsteps runs."""
    raw_path = pathlib.Path(raw_path)
    info = qraw_export.step_info(raw_path, raw_path.with_suffix(".csv"), nsteps)
    if info:
        return info
    log = raw_path.with_suffix(".log")
    if not log.is_file():
        return None
    found = [m.groups() for m in (re.match(r"^\s*\.step\s+(\w+)=(\S+)\s*$", ln) for ln in read_text(log).splitlines()) if m]
    if len(found) == nsteps and len({f[0] for f in found}) == 1:
        return found[0][0], [f[1] for f in found]
    return None


def export_csv(raw, csv, max_points=qraw_export.DEFAULT_MAX):
    csv = pathlib.Path(csv)
    x = raw.abscissa()
    sigs = raw.names[1:]
    bounds = step_bounds(x, raw.complex, raw.signed, raw.stepped)
    body, rows_out = [], 0
    for si in range(len(bounds) - 1):
        a, b = bounds[si], bounds[si + 1]
        Y = np.column_stack([raw.column(k + 1)[a:b] for k in range(len(sigs))]) if sigs else np.zeros((b - a, 0))
        idx = qraw_export.keep_indices(Y.astype(np.float64) if not raw.complex else Y, max_points)
        for i in idx:
            vals = []
            for j in range(len(sigs)):
                v = Y[i, j]
                vals += ["%.10g" % v.real, "%.10g" % v.imag] if raw.complex else ["%.10g" % v]
            body.append(f"{si + 1},{x[a + i]:.12g}," + ",".join(vals))
        rows_out += len(idx)
    head2 = ["step", raw.names[0]]
    for s in sigs:
        head2 += [s + "_re", s + "_im"] if raw.complex else [s]
    csv.parent.mkdir(parents=True, exist_ok=True)
    info = step_values_from_log(raw.path, len(bounds) - 1) if len(bounds) > 2 else None
    extra = f"; step_param={info[0]}; step_values={','.join(info[1])}; step_source=log" if info else ""
    with open(csv, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# testbench={raw.path.stem}.cir; qraw_points={len(x)}; decimated_to={rows_out}; step_count={len(bounds) - 1}{extra}; {TOOL_MARK}\n")
        fh.write(",".join(head2) + "\n")
        fh.write("\n".join(body) + ("\n" if body else ""))
    return len(x), rows_out, len(bounds) - 1


# ------------------------------------------------------------------ log parser

OP_PATTERNS = [
    ("Direct Newton iteration failed", r"Direct Newton iteration.*failed"),
    ("Direct Newton iteration succeeded", r"Direct Newton iteration.*succeeded"),
    ("Gmin stepping failed", r"Gmin stepping.*failed"),
    ("Gmin stepping succeeded", r"Gmin stepping.*succeeded"),
    ("Source stepping failed", r"Source stepping.*failed"),
    ("Source stepping succeeded", r"Source stepping.*succeeded"),
    ("level 2 stage", r"\blevel 2\b"),
]
FAIL_PATTERNS = [
    ("Simulation stopped by user", r"Simulation stopped by user"),
    ("Timestep too small", r"Timestep too small"),
    ("Singular matrix", r"Singular matrix"),
    ("Fatal error", r"\bFatal\b"),
    # measured in LTspice 26.1.1 (T042 4e): these abort the run with return code 1 and no usable .raw
    ("Netlist syntax error", r"Expected .* here|Unknown parameter|Unknown device"),
    ("Over-defined circuit matrix", r"over-defined circuit matrix"),
]
MODEL_PATTERNS = r"Could not open|Unknown subcircuit|File not found"
STEP_RE = re.compile(r"^\s*(?:(\d+) of (\d+) steps:\s+)?\.step\s+(.*?)\s*$")


def num_of(s):
    """(number or None, form): '(122.478dB,180deg)' keeps its dB / deg labels as labels, not as units (KH-023)."""
    m = re.match(r"^\(\s*([-+0-9.eE]+)\s*dB\s*,\s*([-+0-9.eE]+)\s*deg\s*\)$", s)
    if m:
        return float(m.group(1)), "dB-style (x label dB, y label deg; not units)"
    try:
        return float(s), "plain"
    except ValueError:
        return None, "failed" if s.lower() == "failed" else "non-numeric"


def parse_log(text, names):
    lines = text.splitlines()
    res = {"op": {}, "tol_relaxed": 0, "singular": 0, "tstep": 0, "fail": {}, "model": [], "warnings": {}, "step_lines": [],
           "meas": {}, "stepmeas": {}, "done": False}
    low = {n.lower(): n for n in names}
    i = 0
    while i < len(lines):
        ln = lines[i]
        for label, pat in OP_PATTERNS:
            if re.search(pat, ln, re.I):
                res["op"][label] = res["op"].get(label, 0) + 1
        if re.search(r"Simulation tolerance relaxed", ln, re.I):
            res["tol_relaxed"] += 1
        for label, pat in FAIL_PATTERNS:
            if re.search(pat, ln, re.I):
                res["fail"].setdefault(label, []).append(ln.strip())
        if re.search(MODEL_PATTERNS, ln, re.I):
            res["model"].append(ln.strip())
        if re.match(r"^\s*warning\b", ln, re.I):
            w = res["warnings"].setdefault(ln.strip(), [0, i + 1])
            w[0] += 1
        if re.match(r"^\s*Total elapsed time", ln, re.I):
            res["done"] = True
        m = STEP_RE.match(ln)
        if m:
            res["step_lines"].append(m.group(3))
        m = re.match(r"^\s*Measurement:\s*(\w+)\s*$", ln)
        if m and m.group(1).lower() in low:
            name = low[m.group(1).lower()]
            rows = []
            j = i + 1
            while j < len(lines) and lines[j].strip():
                toks = lines[j].split()
                if re.match(r"^\d+$", toks[0]) and len(toks) >= 2:
                    rows.append((int(toks[0]), toks[1], toks[2:4]))
                j += 1
            res["stepmeas"][name] = rows
            i = j
            continue
        m = re.match(r"^\s*(\w+):\s+(.*=.*)$", ln)
        if m and m.group(1).lower() in low:
            body = m.group(2)
            val = body.rsplit("=", 1)[1].strip()
            val = re.sub(r"\s+(?:FROM|at)\s+.*$", "", val)       # 'FIND ... AT=' prints '<value> at <x>' (T042 4a/4b)
            res["meas"][low[m.group(1).lower()]] = (body.rsplit("=", 1)[0].strip(), val)
        i += 1
    return res


def canary_failures(parsed):
    bad, seen = [], False
    for name, (_, val) in parsed["meas"].items():
        if name.lower().startswith("canary_err_pct"):
            seen = True
            n, _ = num_of(val)
            if n is None or n != n or n > CANARY_LIMIT:
                bad.append(f"{name} = {val} % (limit {CANARY_LIMIT} %)")
    for name, rows in parsed["stepmeas"].items():
        if name.lower().startswith("canary_err_pct"):
            seen = True
            for st, val, _ in rows:
                n, _ = num_of(val)
                if n is None or n != n or n > CANARY_LIMIT:
                    bad.append(f"{name} step {st} = {val} % (limit {CANARY_LIMIT} %)")
    return bad, seen


def library_text():
    out = []
    for pkg in ("spicelib", "PyLTSpice"):
        try:
            out.append(f"{pkg} {importlib.metadata.version(pkg)} installed (not used by tool version {VERSION})")
        except importlib.metadata.PackageNotFoundError:
            out.append(f"{pkg} not installed")
    return "; ".join(out) + f"; .raw reader: built-in minimal reader (numpy {np.__version__}, Python {sys.version.split()[0]})"


def write_summary(path, cir, exe, state, parsed, csvinfo, notes, names):
    L = [f"# {cir.stem} - LTspice run summary", "",
         f"- testbench: {cir.name}; tool: run_ltspice.py v{VERSION}; label [C] (tool run, not yet read by the engineer)",
         f"- exe: {exe}", f"- {library_text()}",
         f"- status: {state['status']}; elapsed {state['elapsed_s']} s; points {state['points']}; t_reached {state['t_reached']}; "
         f"t_stop {state['t_stop']}; percent {state['percent']}; LTspice return code {state.get('returncode')} (informational, KH-042)",
         f"- 'Total elapsed time' line in log: {'yes' if parsed['done'] else 'no'}"]
    ps = state.get("process_snapshot")
    if ps:
        listed = "none" if not ps.get("list_at_start") else "; ".join(f"{p['name']} PID {p['pid']}" for p in ps["list_at_start"])
        L.append(f"- process snapshot (T045): LTspice.exe at start {ps.get('ltspice_at_start')}, at end {ps.get('ltspice_at_end')}; "
                 f"watched processes at start: {listed}" + (" (--allow-parallel: check skipped)" if ps.get("allow_parallel") else ""))
    if csvinfo:
        L.append(f"- CSV: {csvinfo}")
    L += ["", "## Log counts", "", "| Item | Count |", "|---|---|"]
    for label, _ in OP_PATTERNS:
        L.append(f"| {label} | {parsed['op'].get(label, 0)} |")
    L += [f"| Simulation tolerance relaxed | {parsed['tol_relaxed']} |",
          f"| Singular matrix | {len(parsed['fail'].get('Singular matrix', []))} |",
          f"| Timestep too small | {len(parsed['fail'].get('Timestep too small', []))} |",
          f"| Simulation stopped by user | {len(parsed['fail'].get('Simulation stopped by user', []))} |",
          f"| other WARNING lines (distinct) | {len(parsed['warnings'])} |"]
    if parsed["fail"]:
        L += ["", "## Failure lines (first of each)", ""] + [f"- {k}: `{v[0]}`" for k, v in parsed["fail"].items()]
    if parsed["model"]:
        L += ["", "## Model errors reported by LTspice", ""] + [f"- `{x}`" for x in parsed["model"]]
    if parsed["warnings"]:
        L += ["", "## WARNING lines (de-duplicated)", "", "| Count | First line no. | Text |", "|---|---|---|"]
        L += [f"| {c} | {n} | {t} |" for t, (c, n) in parsed["warnings"].items()]
    if parsed["meas"]:
        L += ["", "## Measurements (un-stepped)", "", "| Name | Expression | Value as printed | Number | Form |", "|---|---|---|---|---|"]
        for nm, (ex, val) in parsed["meas"].items():
            n, form = num_of(val)
            L.append(f"| {nm} | {ex} | {val} | {n if n is not None else ''} | {form} |")
    if parsed["stepmeas"]:
        sl = parsed["step_lines"]
        L += ["", "## Measurements (stepped; joined by step index)", "",
              "| Name | Step | .step line | Value as printed | Number | Form |", "|---|---|---|---|---|---|"]
        for nm, rows in parsed["stepmeas"].items():
            for st, val, _ in rows:
                n, form = num_of(val)
                L.append(f"| {nm} | {st} | {sl[st - 1] if 0 < st <= len(sl) else '?'} | {val} | {n if n is not None else ''} | {form} |")
    missing = [n for n in names if n not in parsed["meas"] and n not in parsed["stepmeas"]]
    if missing:
        L += ["", "## .meas declared in the netlist but not found in the log", ""] + [f"- {n}" for n in missing]
    if notes:
        L += ["", "## Notes", ""] + [f"- {x}" for x in notes]
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ run + watchdog


def kill_tree(proc):
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def tail(path, n=LOG_TAIL):
    try:
        return read_text(path).splitlines()[-n:]
    except OSError:
        return []


def write_progress(pjson, plog, state, first):
    tmp = pjson.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    os.replace(tmp, pjson)
    line = " ".join(f"{k}={state[k]}" for k in ("elapsed_s", "raw_bytes", "points", "t_reached", "percent", "status"))
    with open(plog, "w" if first else "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def run_one(cir, args, exe, is_canary=False):
    """Pre-check, run under the watchdog, parse, export. Returns (exit_code, parsed_or_None)."""
    cir = pathlib.Path(cir).resolve()
    simdir = pathlib.Path(args.simdir).resolve()
    out = pathlib.Path(args.out).resolve() if args.out else simdir / "out"
    stem = cir.stem
    ostem = stem + SUFFIX_LT
    snap0 = process_snapshot()
    busy = watched(snap0)
    if busy and not args.allow_parallel:
        print(f"[{stem}] NOT STARTED: another simulator process is running (one simulator process at a time):")
        for p in busy:
            print(f"    - {p['name']} PID {p['pid']}  {p['cmd'][:160]}")
        print("    Nothing was written. The tool never kills a process it did not start.")
        return 2, None
    if busy:
        print(f"[{stem}] WARNING: --allow-parallel: {len(busy)} watched process(es) already running, check skipped "
              "(only for an explicit request of several instances)")
    proc_info = {"ltspice_at_start": count_ltspice(snap0), "ltspice_at_end": None, "allow_parallel": bool(args.allow_parallel),
                 "list_at_start": [{"name": p["name"], "pid": p["pid"], "cmd": p["cmd"][:200]} for p in busy]}
    code, msgs, is_long = prechecks(cir, simdir, exe, args.long)
    for m in msgs:
        print(f"[{stem}] {m}" if not m.startswith("    ") else m)
    if code:
        return code, None
    # output guards (T045): the tool writes only <stem>_lt.* files and never replaces a file it did not write
    pjson0 = cir.with_name(ostem + ".progress.json")
    clash = []
    for target, kind in ((out / f"{ostem}.csv", "csv"), (out / f"{ostem}.summary.md", "summary")):
        if target.exists() and not owned_by_tool(target, kind):
            clash.append(f"{target} exists and carries no run_ltspice.py marker")
    for f in (cir.with_name(stem + e) for e in (".log", ".raw", ".op.raw", ".log.raw")):
        if foreign_ltspice_file(f, pjson0):
            clash.append(f"{f} is not an LTspice file written by this tool (a QSPICE or hand-made file of the same stem?)")
    if clash:
        print(f"[{stem}] NOT STARTED: refusing to replace files this tool did not write:")
        for c in clash:
            print(f"    - {c}")
        return 2, None
    lines = logical_lines(cir)
    names = meas_names(lines)
    t_stop = tran_stop(lines)
    timeout = args.timeout if args.timeout else (LONG_TIMEOUT if is_long else DEFAULT_TIMEOUT)
    log, raw, oraw = (cir.with_name(stem + e) for e in (".log", ".raw", ".op.raw"))
    removed = []
    for f in (log, raw, oraw, cir.with_name(stem + ".log.raw")):          # .log.raw: stepped .meas table file (T042 4b)
        if f.exists():
            f.unlink()
            removed.append(f.name)
    print(f"[{stem}] removed old outputs: {', '.join(removed) if removed else 'none'}")
    pjson, plog = cir.with_name(ostem + ".progress.json"), cir.with_name(ostem + ".progress.log")
    est, formula = raw_estimate(lines)
    limit_bytes = int(args.max_raw_mb * 1024 * 1024)
    if est is None:
        if formula:                          # .op and an uncountable .dc print nothing (T052: harmless, nothing to estimate)
            print(f"[{stem}] WARNING: raw size estimate not possible: {formula}")
    else:
        over = f" - EXCEEDS --max-raw-mb {args.max_raw_mb:g}" if est > limit_bytes else ""
        print(f"[{stem}] WARNING: estimated .raw size {est / 1048576:.2f} MB{over}. {formula} [A upper-bound guide]")
    cmd = ([sys.executable] if exe.suffix.lower() == ".py" else []) + [str(exe), "-b", str(cir)]
    t0 = time.monotonic()
    kw = {"start_new_session": True} if sys.platform != "win32" else {}
    proc = subprocess.Popen(cmd, cwd=str(cir.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    t_run = time.monotonic()                 # T-042: the timeout clock starts when Popen returns (a slow process start must not eat it)
    first, status, state = True, "running", {}

    def snapshot(st):
        pts, t = raw_progress(raw)
        s = {"testbench": cir.name, "elapsed_s": round(time.monotonic() - t0, 2),
             "raw_bytes": raw.stat().st_size if raw.exists() else 0, "points": pts, "t_reached": t, "t_stop": t_stop,
             "percent": round(min(100.0, 100.0 * t / t_stop), 2) if (t is not None and t_stop) else None,
             "log_bytes": log.stat().st_size if log.exists() else 0, "status": st}
        if st != "running":
            proc_info["ltspice_at_end"] = count_ltspice(process_snapshot())
        s["process_snapshot"] = dict(proc_info)
        return s

    while True:
        try:
            proc.wait(timeout=args.poll)
            break
        except subprocess.TimeoutExpired:
            pass
        state = snapshot("running")
        write_progress(pjson, plog, state, first)
        first = False
        if state["raw_bytes"] > limit_bytes:
            kill_tree(proc)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            state = snapshot("raw_limit")
            state["message"] = f"raw size limit reached ({args.max_raw_mb:g} MB) at t_reached={state['t_reached']}"
            state["returncode"] = proc.returncode
            state["last_log_lines"] = tail(log)
            write_progress(pjson, plog, state, first)
            print(f"[{stem}] SIM STOPPED: {state['message']}; the .raw is kept for diagnosis")
            return 1, None
        if time.monotonic() - t_run > timeout:
            kill_tree(proc)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            state = snapshot("timeout")
            state["returncode"] = proc.returncode
            state["last_log_lines"] = tail(log)
            write_progress(pjson, plog, state, first)
            print(f"[{stem}] SIM FAILED: stopped after {timeout} s (timeout); last state in {pjson.name}: "
                  f"t_reached={state['t_reached']} of t_stop={t_stop}, {state['points']} points")
            return 1, None
    text = read_text(log) if log.exists() else ""
    parsed = parse_log(text, names)
    stopped = bool(parsed["fail"].get("Simulation stopped by user"))
    state = snapshot("stopped" if stopped else "finished")
    state["returncode"] = proc.returncode
    if stopped:
        state["last_log_lines"] = tail(log)
    write_progress(pjson, plog, state, first)
    notes, csvinfo = [], None
    problems = []
    if not log.exists():
        problems.append("no fresh .log")
    if not raw.exists():
        problems.append("no fresh .raw")
    rawfile = None
    if raw.exists():
        try:
            rawfile = RawFile(raw, partial=bool(parsed["fail"]))
            if rawfile.npts == 0:
                problems.append(".raw holds no points")
        except Exception as e:
            problems.append(f".raw unreadable: {e}")
    for k, v in parsed["fail"].items():
        problems.append(f"log: {k}: {v[0]}")
    if proc.returncode not in (0, None) and not stopped:
        problems.append(f"LTspice return code {proc.returncode} (measured T042 4e: 1 on every failed run, 0 on a good run)")
    if rawfile is not None and rawfile.npts:
        try:
            n, m, k = export_csv(rawfile, out / f"{ostem}.csv", args.max_points)
            csvinfo = f"{ostem}.csv: {n} points, {m} rows written, {k} step(s)"
            if parsed["fail"]:
                notes.append("the .raw is partial (failed run); CSV written from the complete records only")
        except Exception as e:
            problems.append(f"CSV export failed: {e}")
        rawfile.close()
    notes += [f"FAILED: {p}" for p in problems]
    write_summary(out / f"{ostem}.summary.md", cir, exe, state, parsed, csvinfo, notes, names)
    print(f"[{stem}] {state['status']}: {state['points']} points, t_reached={state['t_reached']}, summary {out / (ostem + '.summary.md')}")
    code = 0
    if parsed["model"]:
        print(f"[{stem}] HALT - MISSING MODEL reported by LTspice:")
        for x in parsed["model"]:
            print(f"    - {x}")
        code = 3
    elif problems:
        for p in problems:
            print(f"[{stem}] SIM FAILED: {p}")
        code = 1
    else:
        bad, seen = canary_failures(parsed)
        if bad or (is_canary and not seen):
            print(f"[{stem}] NUMERICAL ACCURACY FAILURE (Rule 8): " + ("; ".join(bad) if bad else "no canary_err_pct_* measurement found"))
            code = 5
    # --clean-raw (default): CSV + summary are written; the .raw (and .op.raw) go only after a clean, finished run
    if args.keep_raw:
        print(f"[{stem}] raw kept (--keep-raw)")
    elif code or csvinfo is None:
        print(f"[{stem}] raw kept for diagnosis: " + (f"exit code {code}" if code else "the CSV was not written"))
    else:
        gone = []
        for f in (raw, oraw):
            if f.exists():
                size = f.stat().st_size
                f.unlink()                                        # the one allowed deletion: the tool's own raw of this testbench
                gone.append(f"{f.name} ({size} bytes)")
        print(f"[{stem}] cleanup (--clean-raw): deleted {', '.join(gone) if gone else 'nothing'}")
        with open(out / f"{ostem}.summary.md", "a", encoding="utf-8", newline="\n") as fh:
            fh.write(f"\n- raw cleanup: deleted {', '.join(gone) if gone else 'nothing'} after the CSV and summary were written\n")
    return code, parsed


def main(argv):
    ap = argparse.ArgumentParser(prog="run_ltspice.py", description="LTspice batch runner with watchdog")
    ap.add_argument("tb")
    ap.add_argument("--simdir", required=True)
    ap.add_argument("--long", action="store_true")
    ap.add_argument("--timeout", type=float, default=0)
    ap.add_argument("--out")
    ap.add_argument("--max-points", type=int, default=qraw_export.DEFAULT_MAX)
    ap.add_argument("--poll", type=float, default=5.0)
    ap.add_argument("--canary", nargs="?", const="self", help="bare: the testbench itself is a canary (needs canary_err_pct_* .meas); "
                    "with a netlist: run that canary first, the testbench only after it passed")
    ap.add_argument("--max-raw-mb", type=float, default=DEFAULT_MAX_RAW_MB, help="stop the run when the .raw grows beyond this (default 200)")
    ap.add_argument("--allow-parallel", action="store_true",
                    help="skip the one-process check (only when the engineer's prompt explicitly asks for several instances)")
    ap.add_argument("--keep-raw", action="store_true", help="diagnostics: do not delete the .raw / .op.raw after a clean run")
    args = ap.parse_args(argv)
    simdir = pathlib.Path(args.simdir)
    if not simdir.is_dir():
        print(f"run_ltspice.py: --simdir folder does not exist: {simdir}")
        return 2
    for p in [args.tb] + ([args.canary] if args.canary not in (None, "self") else []):
        if not pathlib.Path(p).is_file():
            print(f"run_ltspice.py: netlist does not exist: {p}")
            return 2
    exe = pathlib.Path(os.environ.get("LTSPICE_EXE") or DEFAULT_EXE)
    if not exe.is_file():
        print(f"run_ltspice.py: LTspice executable not found: {exe} (set LTSPICE_EXE or install LTspice there)")
        return 2
    if args.canary not in (None, "self"):
        code, _ = run_one(args.canary, args, exe, is_canary=True)
        if code:
            return code
    code, _ = run_one(args.tb, args, exe, is_canary=args.canary == "self")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

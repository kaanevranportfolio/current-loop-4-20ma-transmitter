"""Stub for LTspice.exe (offline tests of tools\\run_ltspice.py, 00_coordination/T041). Usage: stub_ltspice.py -b <netlist.cir>
Environment: STUB_MODE = ok | slow | hang | nolog | noraw | rc1 (good files, return code 1) ; STUB_HELPER_DIR = folder of ltspice_fixtures.py.
A <stem>.log.tpl next to the netlist, if present, is copied as the log (plus a 'Total elapsed time' line in ok/slow mode)."""
import os
import pathlib
import sys
import time

sys.path.insert(0, os.environ["STUB_HELPER_DIR"])
import ltspice_fixtures as fx  # noqa: E402

cir = pathlib.Path(sys.argv[sys.argv.index("-b") + 1])
mode = os.environ.get("STUB_MODE", "ok")
stem = cir.with_suffix("")
names = ["time", "V(out)"]
N, TSTOP = 40, 1e-3
rows = [((k / (N - 1)) ** 2 * TSTOP, 0.25 * (k % 4)) for k in range(N)]     # non-uniform time axis, float32-exact values
tpl = cir.with_suffix(".log.tpl")
base = tpl.read_text(encoding="utf-8") if tpl.exists() else "Circuit: * stub\nDirect Newton iteration succeeded\n"
done = "Total elapsed time: 0.1 seconds.\n"
if mode != "nolog":
    stem.with_suffix(".log").write_text(base + (done if mode in ("ok", "slow", "rc1") else ""), encoding="utf-8")
if mode == "noraw":
    sys.exit(0)
raw = stem.with_suffix(".raw")
if mode in ("slow", "hang"):
    if mode == "hang":                       # first beat at start-up, not after the raw rows: a slow Popen (T-041) must not hide it
        cir.with_name("heartbeat.txt").write_text(str(time.time()))
    with open(raw, "wb") as fh:
        fh.write(fx.header(names, 0))
        step = 10 if mode == "slow" else 5
        for a in range(0, N if mode == "slow" else 10, step):
            for row in rows[a:a + step]:
                fh.write(fx.record(row))
            fh.flush()
            time.sleep(0.25)
        if mode == "hang":
            beat = cir.with_name("heartbeat.txt")
            while True:
                beat.write_text(str(time.time()))
                time.sleep(0.1)
fx.write_raw(raw, names, [rows])
if mode == "rc1":
    sys.exit(1)

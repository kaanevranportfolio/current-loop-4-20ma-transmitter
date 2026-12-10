"""Offline tests of tools\\run_ltspice.py (00_coordination/T041): stub executable, synthetic .raw and logs, no real LTspice.
Run: python -m unittest discover tools\\tests"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "common"))            # toolbox\common\qraw_export.py
sys.path.insert(0, str(HERE.parents[1] / "common" / "tests"))  # toolbox\common\tests\test_qraw_export.py (write_qraw helper)
import ltspice_fixtures as fx  # noqa: E402
import qraw_export  # noqa: E402
import run_ltspice as rl  # noqa: E402
from test_qraw_export import write_qraw  # noqa: E402

STUB = HERE / "fixtures" / "stub_ltspice.py"
TB = (".param X=1\nV1 in 0 PULSE(0 1 0 1n 1n 1 2)\nR1 in out 1k\nC1 out 0 1n\n.tran 0 1m\n.save V(out)\n"
      ".meas tran v1 FIND V(out) AT=1u\n.end\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.sim = self.root / "mod" / "sim"
        (self.sim / "models").mkdir(parents=True)
        self.tb = self.sim / "tb.cir"
        self.tb.write_text(TB, encoding="utf-8")
        self.exe = STUB
        self.mode = "ok"
        self.snap = []                       # fake process list; the real snapshot (PowerShell) is not taken in the tests

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *extra, tb=None, mode=None):
        env = {"LTSPICE_EXE": str(self.exe), "STUB_MODE": mode or self.mode, "STUB_HELPER_DIR": str(HERE)}
        buf = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch.object(rl, "process_snapshot", side_effect=lambda: list(self.snap)), \
                contextlib.redirect_stdout(buf):
            code = rl.main([str(tb or self.tb), "--simdir", str(self.sim), "--poll", "0.1", *extra])
        return code, buf.getvalue()


class PreChecks(Base):
    def test_empty_save_stops_with_4(self):
        self.tb.write_text(TB.replace(".save V(out)", ".save"), encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 4)
        self.assertIn("KH-017", out)
        self.assertFalse((self.sim / "tb.log").exists())

    def test_missing_include_is_3_and_listed_per_line(self):
        self.tb.write_text(TB.replace(".end", '.include "models/nope.lib"\n.end'), encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 3)
        self.assertIn("tb.cir:8: model file not found: 'models/nope.lib'", out)

    def test_include_into_ltspice_folder_forbidden_unless_listed(self):
        lt = self.root / "LTspice"
        (lt / "lib" / "sub").mkdir(parents=True)
        shutil.copy(STUB, lt / "LTspice.py")
        lib = lt / "lib" / "sub" / "UniversalOpAmp2.lib"
        lib.write_text(".subckt UniversalOpAmp2 1 2 3\n.ends\n", encoding="utf-8")
        self.exe = lt / "LTspice.py"
        body = TB.replace(".end", f'.include "{lib}"\n.end')
        self.tb.write_text(body, encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 3)
        self.assertIn("LTspice installation folder", out)
        self.tb.write_text(f"* LTSPICE_LIB_OK: {lib.name}\n" + body, encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    def test_model_inside_models_ok_and_undefined_subckt_3(self):
        (self.sim / "models" / "m.lib").write_text(".subckt amp 1 2 3\n.ends\n", encoding="utf-8")
        self.tb.write_text(TB.replace(".end", '.include "models/m.lib"\nX1 in out 0 amp\n.end'), encoding="utf-8")
        self.assertEqual(self.run_main()[0], 0)
        self.tb.write_text(TB.replace(".end", '.include "models/m.lib"\nX1 in out 0 other\n.end'), encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 3)
        self.assertIn("'other' is not defined", out)

    def test_long_marker_needs_flag(self):
        self.tb.write_text("* RUN_CLASS: LONG\n" + TB, encoding="utf-8")
        self.assertEqual(self.run_main()[0], 1)
        self.assertEqual(self.run_main("--long")[0], 0)

    def test_missing_exe_is_2_with_exact_message(self):
        self.exe = self.root / "nope.exe"
        code, out = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn(f"run_ltspice.py: LTspice executable not found: {self.exe} (set LTSPICE_EXE or install LTspice there)", out)


class Watchdog(Base):
    def test_progress_while_running_and_final_state(self):
        (self.sim / "tb.raw").write_bytes(b"LTspice stale")
        (self.sim / "tb.log").write_text("LTspice stale", encoding="utf-8")
        code, out = self.run_main(mode="slow")
        self.assertEqual(code, 0, out)
        self.assertIn("removed old outputs: tb.log, tb.raw", out)
        lines = (self.sim / "tb_lt.progress.log").read_text(encoding="utf-8").splitlines()
        running = [ln for ln in lines if "status=running" in ln]
        self.assertGreaterEqual(len(running), 2)
        pts = [int(ln.split("points=")[1].split()[0]) for ln in running]
        self.assertEqual(pts, sorted(pts))
        self.assertTrue(any(p > 0 for p in pts))
        self.assertIn("percent=", running[-1])
        st = json.loads((self.sim / "tb_lt.progress.json").read_text(encoding="utf-8"))
        self.assertEqual(st["status"], "finished")
        self.assertEqual(st["points"], 40)
        self.assertAlmostEqual(st["t_reached"], 1e-3)
        self.assertEqual(st["t_stop"], 1e-3)
        self.assertEqual(st["percent"], 100.0)
        for key in ("elapsed_s", "raw_bytes", "log_bytes"):
            self.assertIn(key, st)

    def test_timeout_kills_the_stub_and_keeps_the_last_state(self):
        (self.sim / "tb.log.tpl").write_text("Circuit: * stub\nline A\nline B\n", encoding="utf-8")
        code, out = self.run_main("--timeout", "1.5", mode="hang")
        self.assertEqual(code, 1)
        st = json.loads((self.sim / "tb_lt.progress.json").read_text(encoding="utf-8"))
        self.assertEqual(st["status"], "timeout")
        self.assertGreater(st["points"], 0)
        self.assertIsNotNone(st["t_reached"])
        self.assertIn("line B", st["last_log_lines"])
        self.assertLessEqual(len(st["last_log_lines"]), 30)
        beat = self.sim / "heartbeat.txt"
        a = beat.read_text()
        time.sleep(0.6)
        self.assertEqual(a, beat.read_text(), "the stub is still writing after the timeout")

    def test_timeout_clock_starts_after_popen_returns(self):
        # T-042: a slow process start (simulated: Popen blocks 0.8 s) must not eat the timeout; kill comes >= timeout after Popen returned
        real_popen, real_kill, seen = rl.subprocess.Popen, rl.kill_tree, {}

        def slow_popen(cmd, *a, **k):
            if "-b" not in cmd:
                return real_popen(cmd, *a, **k)
            time.sleep(0.8)
            p = real_popen(cmd, *a, **k)
            seen["returned"] = time.monotonic()
            return p

        def timed_kill(proc):
            seen["killed"] = time.monotonic()
            real_kill(proc)

        with mock.patch.object(rl.subprocess, "Popen", side_effect=slow_popen), mock.patch.object(rl, "kill_tree", side_effect=timed_kill):
            code, _ = self.run_main("--timeout", "1.0", mode="hang")
        self.assertEqual(code, 1)
        self.assertGreaterEqual(seen["killed"] - seen["returned"], 1.0, "the timeout clock must not include the Popen call")

    def test_no_log_or_no_raw_is_a_failure(self):
        self.assertEqual(self.run_main(mode="nolog")[0], 1)
        self.assertEqual(self.run_main(mode="noraw")[0], 1)

    def test_stopped_by_user_is_status_stopped_and_exit_1(self):
        (self.sim / "tb.log.tpl").write_text("x\nSimulation stopped by user.\n", encoding="utf-8")
        code, _ = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(json.loads((self.sim / "tb_lt.progress.json").read_text(encoding="utf-8"))["status"], "stopped")

    def test_canary_above_limit_is_5_and_testbench_is_not_run(self):
        can = self.sim / "canary_rc.cir"
        can.write_text(TB.replace(".meas tran v1 FIND V(out) AT=1u", ".meas tran canary_err_pct_1tau PARAM 1"), encoding="utf-8")
        (self.sim / "canary_rc.log.tpl").write_text("canary_err_pct_1tau: 1=0.5\n", encoding="utf-8")
        code, out = self.run_main("--canary", str(can))
        self.assertEqual(code, 5, out)
        self.assertFalse((self.sim / "tb.log").exists())
        (self.sim / "canary_rc.log.tpl").write_text("canary_err_pct_1tau: 1=0.002\n", encoding="utf-8")
        self.assertEqual(self.run_main("--canary", str(can))[0], 0)
        self.assertTrue((self.sim / "tb.log").exists())


class LogParser(unittest.TestCase):
    LOG = """Circuit: * x
Direct Newton iteration failed to find .op point.  (Use ".option noopt" to skip.)
Gmin stepping failed
Source stepping failed
Starting Source stepping, level 2
Source stepping succeeded
WARNING: Node u2:n16782719 is floating.
WARNING: Node u2:n16782719 is floating.
WARNING: N=0.01 too small
Simulation tolerance relaxed to achieve convergence
Simulation tolerance relaxed to achieve convergence
Singular matrix:  Check node n004
.step r=1k
.step r=2k
duty_error: AVG(v(x))=0.5 FROM 0 TO 1m
gain_error: PARAM 1+1=2
Measurement: v_1
step  V(out)  FROM  TO
   1  0.5  0  1m
   2  0.7  0  1m

Measurement: gbw
step  gbw
   1  (122.478dB,180deg)
   2  failed

Total elapsed time: 0.5 seconds.
"""
    NAMES = ["duty_error", "gain_error", "v_1", "gbw"]

    def test_counts_dedupe_and_no_bare_error_match(self):
        p = rl.parse_log(self.LOG, self.NAMES)
        self.assertEqual(p["op"]["Direct Newton iteration failed"], 1)
        self.assertEqual(p["op"]["Gmin stepping failed"], 1)
        self.assertEqual(p["op"]["Source stepping failed"], 1)
        self.assertEqual(p["op"]["Source stepping succeeded"], 1)
        self.assertEqual(p["op"]["level 2 stage"], 1)
        self.assertEqual(p["tol_relaxed"], 2)
        self.assertEqual(len(p["fail"]["Singular matrix"]), 1)
        self.assertNotIn("Timestep too small", p["fail"])
        self.assertEqual(p["warnings"]["WARNING: Node u2:n16782719 is floating."], [2, 7])
        self.assertEqual(len(p["warnings"]), 2)
        self.assertTrue(p["done"])
        self.assertEqual(set(p["fail"]), {"Singular matrix"})          # duty_error / gain_error do not count as errors
        self.assertEqual(p["meas"]["duty_error"], ("AVG(v(x))", "0.5 FROM 0 TO 1m".split(" FROM")[0]))

    def test_stepped_tables_join_by_step_index(self):
        p = rl.parse_log(self.LOG, self.NAMES)
        self.assertEqual(p["step_lines"], ["r=1k", "r=2k"])
        self.assertEqual(p["stepmeas"]["v_1"], [(1, "0.5", ["0", "1m"]), (2, "0.7", ["0", "1m"])])
        d = pathlib.Path(tempfile.mkdtemp())
        out = d / "s.md"
        state = {"status": "finished", "elapsed_s": 1, "points": 2, "t_reached": 1, "t_stop": 1, "percent": 100.0}
        rl.write_summary(out, pathlib.Path("tb.cir"), pathlib.Path("LTspice.exe"), state, p, None, [], self.NAMES)
        md = out.read_text(encoding="utf-8")
        self.assertIn("| v_1 | 2 | r=2k | 0.7 | 0.7 | plain |", md)
        self.assertIn("| gbw | 1 | r=1k | (122.478dB,180deg) | 122.478 | dB-style (x label dB, y label deg; not units) |", md)
        self.assertIn("| gbw | 2 | r=2k | failed |  | failed |", md)
        self.assertNotIn("122.478 dB", md)
        self.assertIn("spicelib", md)
        shutil.rmtree(d)

    def test_db_style_value_has_no_unit(self):
        self.assertEqual(rl.num_of("(42.6825dB,180deg)"), (42.6825, "dB-style (x label dB, y label deg; not units)"))
        self.assertEqual(rl.num_of("1.5e-3")[0], 0.0015)

    def test_deterministic(self):
        self.assertEqual(rl.parse_log(self.LOG, self.NAMES), rl.parse_log(self.LOG, self.NAMES))

    def test_spice_numbers_and_tstop(self):
        self.assertEqual(rl.spice_number("10m"), 0.01)
        self.assertEqual(rl.spice_number("1Meg"), 1e6)
        self.assertAlmostEqual(rl.spice_number("10ms"), 0.01)
        lines = [(1, ".param tstop=5m"), (2, ".tran 0 {tstop} 1m 10n")]
        self.assertEqual(rl.tran_stop(lines), 0.005)
        self.assertEqual(rl.tran_stop([(1, ".tran 20m")]), 0.02)


class RawReader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_nonuniform_time_axis_is_taken_from_the_raw(self):
        t = [0.0, 1e-9, 3e-9, 5e-7, 2e-4, 1e-3]
        fx.write_raw(self.d / "tb_x.raw", ["time", "V(Out)"], [[(tt, 0.5) for tt in t]])
        raw = rl.RawFile(self.d / "tb_x.raw")
        rl.export_csv(raw, self.d / "tb_x.csv")
        rows = (self.d / "tb_x.csv").read_text(encoding="utf-8").splitlines()[2:]
        self.assertEqual([float(r.split(",")[1]) for r in rows], t)
        lin = [i * 1e-3 / 5 for i in range(6)]
        self.assertNotEqual([float(r.split(",")[1]) for r in rows], lin)

    def test_negative_time_samples_are_taken_as_abs(self):
        fx.write_raw(self.d / "a.raw", ["time", "V(a)"], [[(0.0, 1.0), (-1e-6, 1.0), (2e-6, 1.0)]])
        self.assertEqual(list(rl.RawFile(self.d / "a.raw").abscissa()), [0.0, 1e-6, 2e-6])
        self.assertEqual(rl.raw_progress(self.d / "a.raw"), (3, 2e-6))

    def test_case_insensitive_lookup_keeps_printed_spelling(self):
        fx.write_raw(self.d / "a.raw", ["time", "V(Out)", "I(R1)"], [[(0.0, 1.0, 2.0), (1.0, 3.0, 4.0)]])
        raw = rl.RawFile(self.d / "a.raw")
        self.assertEqual(list(raw.get_trace("v(OUT)")), [1.0, 3.0])
        self.assertEqual(raw.names, ["time", "V(Out)", "I(R1)"])
        rl.export_csv(raw, self.d / "a.csv")
        self.assertEqual((self.d / "a.csv").read_text(encoding="utf-8").splitlines()[1], "step,time,V(Out),I(R1)")
        with self.assertRaises(KeyError):
            raw.get_trace("V(nope)")

    def test_double_layout_and_size_mismatch(self):
        fx.write_raw(self.d / "d.raw", ["time", "V(a)"], [[(0.0, 0.1), (1.0, 0.2)]], layout="f64")
        self.assertEqual(list(rl.RawFile(self.d / "d.raw").column(1)), [0.1, 0.2])
        (self.d / "bad.raw").write_bytes(fx.raw_bytes(["time", "V(a)"], [[(0.0, 1.0), (1.0, 2.0)]])[:-3])
        with self.assertRaises(ValueError):
            rl.RawFile(self.d / "bad.raw")
        self.assertEqual(rl.RawFile(self.d / "bad.raw", partial=True).npts, 1)

    def test_csv_layout_equals_qraw_export(self):
        runs = [[(0.0, 1.0 * k), (1e-6, 2.0 * k), (2e-6, 3.0 * k)] for k in (1, 2, 3)]
        write_qraw(self.d / "tb_x.qraw", runs)
        fx.write_raw(self.d / "tb_x.raw", ["Time", "V(a)"], runs)
        (self.d / "tb_x.log").write_text("1 of 3 steps:  .step x=1\n2 of 3 steps:  .step x=2\n3 of 3 steps:  .step x=3\n", encoding="utf-8")
        qraw_export.export(self.d / "tb_x.qraw", self.d / "q.csv")
        rl.export_csv(rl.RawFile(self.d / "tb_x.raw"), self.d / "l.csv")
        lt = (self.d / "l.csv").read_text(encoding="utf-8").replace("; " + rl.TOOL_MARK, "")        # T045: the only addition is the tool marker
        self.assertEqual((self.d / "q.csv").read_text(encoding="utf-8"), lt)
        self.assertIn("; " + rl.TOOL_MARK + "\n", (self.d / "l.csv").read_text(encoding="utf-8"))
        self.assertIn("step_param=x; step_values=1,2,3; step_source=log", (self.d / "l.csv").read_text(encoding="utf-8"))

    def test_stepped_values_from_plain_step_lines_and_decimation(self):
        runs = [[(i * 1e-6, float(i % 5)) for i in range(50)] for _ in range(2)]
        fx.write_raw(self.d / "s.raw", ["time", "V(a)"], runs)
        (self.d / "s.log").write_text(".step r=1k\n.step r=2k\n", encoding="utf-8")
        n, m, k = rl.export_csv(rl.RawFile(self.d / "s.raw"), self.d / "s.csv", max_points=20)
        self.assertEqual((n, k), (100, 2))
        self.assertLessEqual(m, 40)
        head = (self.d / "s.csv").read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue("step_param=r; step_values=1k,2k; step_source=log" in head, head)

    def test_deterministic_csv(self):
        fx.write_raw(self.d / "a.raw", ["time", "V(a)"], [[(0.0, 1.0), (1e-6, 2.0)]])
        for name in ("1.csv", "2.csv"):
            rl.export_csv(rl.RawFile(self.d / "a.raw"), self.d / name)
        self.assertEqual((self.d / "1.csv").read_bytes(), (self.d / "2.csv").read_bytes())


class DcSweep(unittest.TestCase):
    """T052: .dc x axis is the real signed sweep value; a sign change or a descending sweep is never a step."""
    PLOT = "DC transfer characteristic"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, runs, stem="dc"):
        fx.write_raw(self.d / f"{stem}.raw", ["v-sweep", "V(out)"], runs, plotname=self.PLOT)
        n, m, k = rl.export_csv(rl.RawFile(self.d / f"{stem}.raw"), self.d / f"{stem}.csv", max_points=100000)
        rows = (self.d / f"{stem}.csv").read_text(encoding="utf-8").splitlines()
        return (n, m, k), rows[0], [r.split(",") for r in rows[2:]]

    def test_ascending_through_zero_is_one_step_with_signed_x(self):
        xs = [round(-1 + 0.01 * i, 10) for i in range(201)]
        (n, m, k), head, rows = self.export([[(x, 2 * x) for x in xs]])
        self.assertEqual((n, k), (201, 1))
        self.assertIn("step_count=1", head)
        self.assertEqual({r[0] for r in rows}, {"1"})
        self.assertEqual([float(r[1]) for r in rows], xs)

    def test_descending_through_zero_is_one_step_in_descending_order(self):
        xs = [round(1 - 0.01 * i, 10) for i in range(201)]
        (n, m, k), head, rows = self.export([[(x, 2 * x) for x in xs]])
        self.assertEqual((n, k), (201, 1))
        self.assertEqual([float(r[1]) for r in rows], xs)

    def test_second_sweep_variable_gives_real_steps_in_both_directions(self):
        up = [-0.5, 0.0, 0.5]
        for xs in (up, up[::-1]):
            (n, m, k), _, rows = self.export([[(x, x) for x in xs]] * 2, stem="s%d" % (xs[0] > 0))
            self.assertEqual((n, k), (6, 2))
            self.assertEqual([float(r[1]) for r in rows], xs * 2)

    def test_transient_time_axis_keeps_abs_and_offset(self):
        fx.write_raw(self.d / "t.raw", ["time", "V(a)"], [[(0.0, 1.0), (-1e-6, 1.0)]], offset=1e-6)
        self.assertEqual(list(rl.RawFile(self.d / "t.raw").abscissa()), [1e-6, 2e-6])

    def test_dc_estimate_from_the_point_count_and_op_is_silent(self):
        est, text = rl.raw_estimate([(1, ".dc V_D -0.05 0.05 0.5m"), (2, ".save V(a) I(R1)")])
        self.assertEqual(est, 201 * 16 + 1000)
        self.assertIn("points = .dc sweep count = 201", text)
        self.assertEqual(rl.raw_estimate([(1, ".dc V1 1 -1 -10m"), (2, ".save V(a)")])[0], 201 * 12 + 1000)
        self.assertEqual(rl.raw_estimate([(1, ".dc V1 0 1 0.5 V2 0 2 1"), (2, ".save V(a)")])[0], 3 * 3 * 12 + 1000)
        self.assertEqual(rl.raw_estimate([(1, ".op"), (2, ".save V(a)")]), (None, None))
        self.assertEqual(rl.raw_estimate([(1, ".dc V1 0 1 0.1"), (2, ".save V(*)")]), (None, None))
        self.assertEqual(rl.raw_estimate([(1, "R1 a 0 1k")])[1], "no parseable .tran Tstop")


class CleanRawAndGuard(Base):
    def raws(self):
        return sorted(p.name for p in self.sim.glob("tb*.raw"))

    def test_raw_removed_after_a_good_run_csv_and_summary_stay(self):
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.raws(), [])
        self.assertRegex(out, r"cleanup \(--clean-raw\): deleted tb\.raw \(\d+ bytes\)")
        self.assertTrue((self.sim / "out" / "tb_lt.csv").is_file())
        self.assertIn("raw cleanup: deleted tb.raw", (self.sim / "out" / "tb_lt.summary.md").read_text(encoding="utf-8"))

    def test_raw_kept_with_keep_raw(self):
        code, out = self.run_main("--keep-raw")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.raws(), ["tb.raw"])
        self.assertIn("raw kept (--keep-raw)", out)

    def test_raw_kept_after_a_failed_run(self):
        (self.sim / "tb.log.tpl").write_text("Timestep too small; time = 1e-6\n", encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(self.raws(), ["tb.raw"])
        self.assertIn("raw kept for diagnosis", out)

    def test_nonzero_return_code_alone_is_a_failure_and_keeps_the_raw(self):
        code, out = self.run_main(mode="rc1")
        self.assertEqual(code, 1)
        self.assertIn("LTspice return code 1", out)
        self.assertEqual(self.raws(), ["tb.raw"])

    def test_raw_kept_when_the_csv_step_failed(self):
        with mock.patch.object(rl, "export_csv", side_effect=RuntimeError("disk full")):
            code, out = self.run_main()
        self.assertEqual(code, 1)
        self.assertEqual(self.raws(), ["tb.raw"])
        self.assertIn("CSV export failed", out)

    def test_raw_kept_when_the_canary_failed(self):
        self.tb.write_text(TB.replace(".meas tran v1 FIND V(out) AT=1u", ".meas tran canary_err_pct_x PARAM 1"), encoding="utf-8")
        (self.sim / "tb.log.tpl").write_text("canary_err_pct_x: 1=0.5\n", encoding="utf-8")
        code, out = self.run_main("--canary")
        self.assertEqual(code, 5, out)
        self.assertEqual(self.raws(), ["tb.raw"])

    def test_bare_canary_flag_needs_a_canary_measurement(self):
        self.assertEqual(self.run_main("--canary")[0], 5)

    def test_tran_without_any_save_line_is_4(self):
        self.tb.write_text(TB.replace(".save V(out)\n", ""), encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 4)
        self.assertIn("no .save line saves every node", out)
        self.assertFalse((self.sim / "tb.log").exists())

    def test_more_than_50_signals_warns_but_runs(self):
        sig = " ".join(f"V(n{i})" for i in range(51))
        self.tb.write_text(TB.replace(".save V(out)", f".save V(out) {sig}"), encoding="utf-8")
        code, out = self.run_main("--keep-raw")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: .save lists 52 signals (> 50)", out)

    def test_estimate_is_printed_with_formula(self):
        code, out = self.run_main("--keep-raw")
        self.assertIn("WARNING: estimated .raw size", out)
        self.assertIn("= (0.001 - 0) / 9.76563e-07 = 1024", out)
        self.assertIn("12 B/record (8 + 4 x n, n = 1 saved)", out)

    def test_raw_size_limit_stops_the_run_and_records_t_reached(self):
        code, out = self.run_main("--max-raw-mb", "0.0004", mode="hang")
        self.assertEqual(code, 1)
        st = json.loads((self.sim / "tb_lt.progress.json").read_text(encoding="utf-8"))
        self.assertEqual(st["status"], "raw_limit")
        self.assertIn("raw size limit reached", st["message"])
        self.assertIsNotNone(st["t_reached"])
        self.assertEqual(self.raws(), ["tb.raw"])
        size = (self.sim / "tb.raw").stat().st_size
        time.sleep(0.8)
        self.assertEqual(size, (self.sim / "tb.raw").stat().st_size, "the stub is still writing after the size stop")

    def test_estimate_function(self):
        est, _ = rl.raw_estimate([(1, ".tran 0 10u 5u 3n"), (2, ".save V(a) V(b)")])
        self.assertAlmostEqual(est, 5e-6 / 3e-9 * 16 + 1000, delta=20)
        self.assertIsNone(rl.raw_estimate([(1, ".tran 0 10u"), (2, ".save V(*)")])[0])
        est2, _ = rl.raw_estimate([(1, ".tran 0 10u 0 100p"), (2, ".options numdgt=7"), (3, ".save V(a)"), (4, ".step param X list 3 1 2")])
        self.assertAlmostEqual(est2, 1e5 * 16 * 3 + 1000, delta=20)
        est3, _ = rl.raw_estimate([(1, ".param tr=1n"), (2, ".tran 0 10u 0 {tr*3}"), (3, ".save V(a)")])      # T042 4f iv: brace expression
        self.assertAlmostEqual(est3, 10e-6 / 3e-9 * 12 + 1000, delta=20)


class LiveFindings(unittest.TestCase):
    """T042: measured behaviour of LTspice 26.1.1, replayed on synthetic files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_header_offset_is_added_to_the_time_axis_and_progress(self):
        fx.write_raw(self.d / "a.raw", ["time", "V(a)"], [[(0.0, 1.0), (1e-6, 2.0), (5e-6, 3.0)]], offset=5e-6)
        self.assertEqual(list(rl.RawFile(self.d / "a.raw").abscissa()), [5e-6, 6e-6, 1e-5])
        pts, t = rl.raw_progress(self.d / "a.raw")
        self.assertEqual(pts, 3)
        self.assertAlmostEqual(t, 1e-5)

    def test_double_flag_layout_in_the_reader_and_the_progress_reader(self):
        fx.write_raw(self.d / "d.raw", ["time", "V(a)", "V(b)"], [[(0.0, 0.1, 0.2), (1e-6, 0.3, 0.4)]], layout="f64")
        raw = rl.RawFile(self.d / "d.raw")
        self.assertEqual((raw.rec, list(raw.column(2))), (24, [0.2, 0.4]))
        self.assertEqual(rl.raw_progress(self.d / "d.raw"), (2, 1e-6))

    def test_find_at_measurement_value_loses_its_at_suffix(self):
        p = rl.parse_log("v_1tau: V(V_RC)=0.63193655014 at 1e-06\ncanary_err_pct_a: abs(1)*100=1e-06\n", ["v_1tau", "canary_err_pct_a"])
        self.assertEqual(p["meas"]["v_1tau"], ("V(V_RC)", "0.63193655014"))
        self.assertEqual(rl.canary_failures(p), ([], True))

    def test_stepped_table_with_at_column(self):
        p = rl.parse_log("Measurement: v_1tau\n  step\tV(V_RC)\tat\n     1\t0.63\t1e-06\n     2\t0.39\t1e-06\n", ["v_1tau"])
        self.assertEqual(p["stepmeas"]["v_1tau"], [(1, "0.63", ["1e-06"]), (2, "0.39", ["1e-06"])])

    def test_measured_failure_messages_are_failures_or_model_errors(self):
        syn = rl.parse_log("x.cir(8): Expected node name here.\nx.cir(4): Unknown parameter\n", [])
        self.assertEqual(list(syn["fail"]), ["Netlist syntax error"])
        self.assertEqual(len(syn["fail"]["Netlist syntax error"]), 2)
        sing = rl.parse_log("Voltage source V_B and voltage source V_A are paralleled making an over-defined circuit matrix.\n", [])
        self.assertIn("Over-defined circuit matrix", sing["fail"])
        self.assertEqual(rl.parse_log("x.cir(6): File not found.\n", [])["model"], ["x.cir(6): File not found."])

    def test_step_lines_without_k_of_K_prefix_give_the_csv_step_values(self):
        runs = [[(0.0, float(k)), (1e-6, 2.0 * k)] for k in (1, 2, 3)]
        fx.write_raw(self.d / "s.raw", ["time", "V(v_rc)"], runs)
        (self.d / "s.log").write_text("\n.step x=1\nsolver = Normal\n\n.step x=2\n\n.step x=3\n", encoding="utf-8")
        rl.export_csv(rl.RawFile(self.d / "s.raw"), self.d / "s.csv")
        head = (self.d / "s.csv").read_text(encoding="utf-8").split("\n")[0]
        self.assertTrue("step_param=x; step_values=1,2,3; step_source=log" in head, head)


def proc(name, pid, ppid=1, cmd=""):
    return {"name": name, "pid": pid, "ppid": ppid, "cmd": cmd}


class ProcessLock(Base):
    def test_running_ltspice_refuses_the_run_and_writes_nothing(self):
        self.snap = [proc("LTspice.exe", 4242, 10, r"C:\Program Files\ADI\LTspice\LTspice.exe -b x.cir"), proc("explorer.exe", 5)]
        code, out = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("LTspice.exe PID 4242", out)
        self.assertIn("Nothing was written", out)
        self.assertEqual(sorted(p.name for p in self.sim.iterdir()), ["models", "tb.cir"])

    def test_qspice_and_run_sim_processes_also_refuse(self):
        for snap in ([proc("QSPICE64.exe", 77)], [proc("powershell.exe", 78, 1, "powershell -File tools\\run_sim.ps1 -SimDir x")],
                     [proc("python.exe", 79, 1, "python tools\\run_ltspice.py other.cir")]):
            self.snap = snap
            code, out = self.run_main()
            self.assertEqual(code, 2, snap)
            self.assertIn(f"PID {snap[0]['pid']}", out)

    def test_own_pid_parent_and_children_are_ignored(self):
        me = os.getpid()
        self.snap = [proc("python.exe", me, 901, "python tools\\run_ltspice.py tb.cir"),
                     proc("powershell.exe", 900, 1, "powershell -Command python tools\\run_ltspice.py tb.cir"),
                     proc("py.exe", 901, 900, "py tools\\run_ltspice.py tb.cir"),
                     proc("powershell.exe", 902, me, "powershell Get-CimInstance")]
        self.assertEqual(rl.watched(self.snap, me), [])
        self.assertEqual(self.run_main()[0], 0)

    def test_allow_parallel_passes_with_a_warning_and_records_the_snapshot(self):
        self.snap = [proc("LTspice.exe", 4242, 10)]
        code, out = self.run_main("--allow-parallel")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("WARNING: --allow-parallel"), 1)
        st = json.loads((self.sim / "tb_lt.progress.json").read_text(encoding="utf-8"))
        ps = st["process_snapshot"]
        self.assertEqual((ps["ltspice_at_start"], ps["ltspice_at_end"], ps["allow_parallel"]), (1, 1, True))
        self.assertEqual(ps["list_at_start"][0]["pid"], 4242)

    def test_snapshot_counts_are_in_progress_json_and_summary(self):
        code, out = self.run_main("--keep-raw")
        self.assertEqual(code, 0, out)
        st = json.loads((self.sim / "tb_lt.progress.json").read_text(encoding="utf-8"))
        self.assertEqual(st["process_snapshot"], {"ltspice_at_start": 0, "ltspice_at_end": 0, "allow_parallel": False, "list_at_start": []})
        md = (self.sim / "out" / "tb_lt.summary.md").read_text(encoding="utf-8")
        self.assertIn("LTspice.exe at start 0, at end 0; watched processes at start: none", md)


class OutputNames(Base):
    def test_all_tool_files_carry_the_lt_suffix(self):
        code, out = self.run_main("--keep-raw")
        self.assertEqual(code, 0, out)
        for n in ("tb_lt.progress.json", "tb_lt.progress.log", "out\\tb_lt.csv", "out\\tb_lt.summary.md", "tb.log", "tb.raw"):
            self.assertTrue((self.sim / n).is_file(), n)
        self.assertFalse((self.sim / "out" / "tb.csv").exists())
        self.assertFalse((self.sim / "out" / "tb.summary.md").exists())
        self.assertFalse((self.sim / "tb.progress.json").exists())
        self.assertIn("; " + rl.TOOL_MARK, (self.sim / "out" / "tb_lt.csv").read_text(encoding="utf-8").split("\n")[0])

    def test_qspice_csv_of_the_same_stem_is_untouched(self):
        (self.sim / "out").mkdir()
        q = self.sim / "out" / "tb.csv"
        q.write_text("# testbench=tb.cir; qraw_points=1; decimated_to=1; step_count=1\nstep,Time,V(a)\n1,0,0\n", encoding="utf-8")
        before = q.read_bytes()
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(q.read_bytes(), before)

    def test_unmarked_existing_lt_csv_is_not_overwritten(self):
        (self.sim / "out").mkdir()
        f = self.sim / "out" / "tb_lt.csv"
        f.write_text("# testbench=tb.cir; qraw_points=1\nstep,Time,V(a)\n", encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("carries no run_ltspice.py marker", out)
        self.assertEqual(f.read_text(encoding="utf-8"), "# testbench=tb.cir; qraw_points=1\nstep,Time,V(a)\n")
        self.assertFalse((self.sim / "tb.log").exists())

    def test_marked_lt_csv_of_an_earlier_run_is_replaced(self):
        self.assertEqual(self.run_main("--keep-raw")[0], 0)
        f = self.sim / "out" / "tb_lt.csv"
        f.write_text(f"# testbench=tb.cir; old=1; {rl.TOOL_MARK}\nold\n", encoding="utf-8")
        self.assertEqual(self.run_main("--keep-raw")[0], 0)
        self.assertNotIn("old=1", f.read_text(encoding="utf-8"))

    def test_foreign_log_or_raw_of_the_same_stem_is_not_replaced(self):
        (self.sim / "tb.log").write_text("QSPICE console output\n", encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("tb.log is not an LTspice file", out)
        self.assertEqual((self.sim / "tb.log").read_text(encoding="utf-8"), "QSPICE console output\n")
        (self.sim / "tb.log").write_text("LTspice 26.1.1 for Windows\n", encoding="utf-8")        # a real LTspice log is replaced
        self.assertEqual(self.run_main()[0], 0)

    def test_relative_include_still_works_with_the_new_names(self):
        (self.sim / "models" / "m.lib").write_text(".subckt amp 1 2 3\n.ends\n", encoding="utf-8")
        self.tb.write_text(TB.replace(".end", '.include "models/m.lib"\nX1 in out 0 amp\n.end'), encoding="utf-8")
        code, out = self.run_main()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.sim / "out" / "tb_lt.csv").is_file())


if __name__ == "__main__":
    unittest.main()

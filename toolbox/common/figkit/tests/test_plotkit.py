"""Offline tests for docs\\sim\\plotkit.py and docs\\sim\\result_template.py (00_coordination/T029).
Synthetic CSV only (no real part values, nothing here is [V]); output in a temp dir.
Run: python -m unittest discover docs\\sim\\tests"""
import contextlib
import copy
import hashlib
import io
import pathlib
import sys
import tempfile
import unittest

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import plotkit  # noqa: E402
import result_template  # noqa: E402

CIR = HERE / "fixtures" / "result_tb.cir"
MODEL = HERE / "fixtures" / "models" / "opampx.sub"
DATE = "2026-10-23"
RED_FILL = "#fee2e2"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def g(t, a=3.75e7, w=2.5e7):
    """Step response of a second-order system with ~0.9 % overshoot."""
    t = np.maximum(t, 0)
    return 1 - np.exp(-a * t) * (np.cos(w * t) + a / w * np.sin(w * t))


def step_csv(path):
    t = np.arange(0, 22e-6 + 1e-9, 10e-9)
    vin = np.interp(t, [0, 2e-6, 2.1e-6, 12e-6, 12.1e-6, 22e-6], [2, 2, 8, 8, 2, 2])
    vout = np.where(t < 12e-6, 2 + 6 * g(t - 2e-6) * (t >= 2e-6), 8 - 6 * g(t - 12e-6))
    rows = ["# testbench=result_tb.cir; qraw_points=%d; decimated_to=%d; step_count=1" % (len(t), len(t)), "step,Time,V(inp),V(out),I(RL)"]
    rows += [f"1,{a:.12g},{b:.10g},{c:.10g},{c / 1e4:.10g}" for a, b, c in zip(t, vin, vout)]
    pathlib.Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")


def run(cfg, cir, csv, out, *extra):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = plotkit.run(cfg, ["--cir", str(cir), "--csv", str(csv), "--out", str(out), "--date", DATE, *extra])
    return code, buf.getvalue()


class Plotkit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)
        cls.csv = cls.d / "result_tb.csv"
        step_csv(cls.csv)
        cls.cfg = copy.deepcopy(result_template.CONFIG)
        cls.cfg["panels"][0]["limits"][0]["spec"] = "K03"
        cls.code, cls.out = run(cls.cfg, CIR, cls.csv, cls.d / "a")
        cls.svg = (cls.d / "a" / "result.svg").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def plot(self, cfg, csv, sub, cir=CIR):
        saves = [t for ln in pathlib.Path(cir).read_text(encoding="utf-8").splitlines() if ln.lower().startswith(".save") for t in ln.split()[1:]]
        return plotkit.plot_result(plotkit.Data(csv), cfg["panels"], saves, cir, csv, self.d / sub, DATE, cfg.get("title", ""),
                                   cfg.get("source", ""), cfg.get("not_plotted"), tuple(cfg.get("steps", (1,))), cfg.get("xkind", "time"),
                                   cfg.get("simulator", "qspice test"))

    def write(self, name, text):
        p = self.d / name
        p.write_text(text, encoding="utf-8")
        return p

    def test_run_ok_and_png(self):
        self.assertEqual(self.code, 0, self.out)
        self.assertGreater((self.d / "a" / "result.png").stat().st_size, 10000)
        self.assertIn("4 measurements, 2 limits", self.out)

    def test_no_red_boxes_and_legend_names(self):
        self.assertNotIn(RED_FILL, self.svg)                   # red boxes belong to circuit.png only
        res = self.plot(self.cfg, self.csv, "legend")
        self.assertEqual(res["legend"][0], ["V(INP)", "V(OUT)"])   # exactly the .save names, no extra words
        for name in ("V(INP)", "V(OUT)"):
            self.assertIn(f">{name}<", self.svg)
        self.assertNotIn(">I(RL)<", self.svg)                  # listed in not_plotted
        self.assertNotIn("input<", self.svg)

    def test_limit_line_with_its_spec_tag(self):
        self.assertIn("K03 max 8.2 V", self.svg)
        self.assertIn("[A] min 7.9 V", self.svg)
        self.assertIn("PASS K03 V(OUT) max 8.2 V", self.out)

    def test_measurement_labels_are_marked_measured(self):
        for lab in ("t_cross_5V", "v_final", "overshoot", "v_max"):
            self.assertIn(f"[M] {lab}", self.svg)
        line = [ln for ln in self.out.splitlines() if ln.startswith("[M] t_cross_5V")][0]
        self.assertIn("linear interpolation", line)            # formula in the label
        self.assertIn("us", line)

    def test_crossing_value_is_read_from_the_data(self):
        data = plotkit.Data(self.csv)
        x, y = data.series("V(OUT)")
        t5 = plotkit.cross(x, y, 5.0, True, 2e-6)
        self.assertTrue(2e-6 < t5 < 2.2e-6)
        self.assertIn(plotkit.si(t5, "s"), self.out)

    def test_footer_fields(self):
        self.assertIn(sha(CIR), self.svg)
        self.assertIn(sha(MODEL), self.svg)
        self.assertIn("result_tb.cir", self.svg)
        self.assertIn(".tran 0 22u 0 2n", self.svg)
        self.assertIn(DATE, self.svg)
        self.assertIn("not plotted: I(RL)", self.svg)

    def test_determinism(self):
        code, _ = run(self.cfg, CIR, self.csv, self.d / "b")
        self.assertEqual(code, 0)
        for f in ("result.svg", "result.png"):
            self.assertEqual((self.d / "b" / f).read_bytes(), (self.d / "a" / f).read_bytes())

    # ---- self-check and refusals
    def test_self_check_unlisted_save_fails(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["not_plotted"] = {}
        code, out = run(cfg, CIR, self.csv, self.d / "sc")
        self.assertEqual(code, 2)
        self.assertIn("self-check", out)
        self.assertIn("I(RL)", out)
        self.assertFalse((self.d / "sc" / "result.svg").exists())

    def test_not_plotted_needs_a_reason(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["not_plotted"] = {"I(RL)": " "}
        self.assertEqual(run(cfg, CIR, self.csv, self.d / "nr")[0], 2)

    def test_plotted_name_must_be_a_save_name(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["panels"][0]["traces"].append(dict(name="V(NOPE)"))
        code, out = run(cfg, CIR, self.csv, self.d / "ns")
        self.assertEqual(code, 2)
        self.assertIn("not a .save name", out)

    def test_limit_without_spec_tag_is_refused(self):
        for tag in ("", "K3", "guess", "[V]"):
            cfg = copy.deepcopy(self.cfg)
            cfg["panels"][0]["limits"][0]["spec"] = tag
            code, out = run(cfg, CIR, self.csv, self.d / "nt")
            self.assertEqual(code, 2, tag)
            self.assertIn("never invented", out)

    def test_violated_limit_exits_nonzero(self):
        cfg = copy.deepcopy(result_template.CONFIG)         # the template itself
        self.assertEqual(run(cfg, CIR, self.csv, self.d / "t_ok")[0], 0)
        cfg["panels"][0]["limits"][0]["value"] = 7.9        # peak is about 8.05 V
        code, out = run(cfg, CIR, self.csv, self.d / "t_bad")
        self.assertEqual(code, 1)
        self.assertIn("FAIL [A] V(OUT) max 7.9 V", out)
        self.assertTrue((self.d / "t_bad" / "result.svg").exists())   # the plot is still written, with the failing limit

    def test_unknown_measurement_and_signal(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["panels"][0]["measures"] = [dict(kind="slope", signal="V(OUT)", label="x")]
        self.assertEqual(run(cfg, CIR, self.csv, self.d / "m1")[0], 2)
        cfg = copy.deepcopy(self.cfg)
        cfg["panels"][0]["measures"] = [dict(kind="crossing", signal="V(OUT)", level=99.0, label="never")]
        code, out = run(cfg, CIR, self.csv, self.d / "m2")
        self.assertEqual(code, 2)
        self.assertIn("never crosses", out)

    # ---- other data shapes
    def test_ramp_with_free_abscissa(self):
        rows = ["# testbench=result_tb.cir; qraw_points=101; decimated_to=101; step_count=1", "step,Time,V(inp),V(out),I(RL)"]
        rows += [f"1,{i * 1e-5:.9g},{i / 10:.9g},{i / 10:.9g},{i / 1e5:.9g}" for i in range(101)]
        csv = self.write("ramp.csv", "\n".join(rows) + "\n")
        cfg = dict(title="ramp", source="fixture", xkind="x", panels=[dict(ylabel="V", traces=[dict(name="V(INP)"), dict(name="V(OUT)")],
                   measures=[dict(kind="minmax", signal="V(OUT)", which="min", label="v_min"),
                             dict(kind="steady", signal="V(OUT)", window=(0.9e-3, 1e-3), label="v_end")],
                   limits=[dict(kind="min", signal="V(OUT)", value=-0.1, spec="[A]")])], not_plotted={"I(RL)": "not needed"})
        code, out = run(cfg, CIR, csv, self.d / "ramp")
        self.assertEqual(code, 0, out)
        self.assertIn("[M] v_end: 9.5 V", out)

    def test_complex_data_needs_a_view(self):
        f = np.logspace(0, 4, 41)
        h = 1 / (1 + 1j * f / 1e2)
        rows = ["# testbench=result_tb.cir; qraw_points=41; decimated_to=41; step_count=1", "step,Frequency,V(inp)_re,V(inp)_im,V(out)_re,V(out)_im,I(RL)_re,I(RL)_im"]
        rows += [f"1,{a:.9g},1,0,{b.real:.9g},{b.imag:.9g},0,0" for a, b in zip(f, h)]
        csv = self.write("ac.csv", "\n".join(rows) + "\n")
        cfg = dict(title="ac", source="fixture", xkind="freq", panels=[
            dict(ylabel="gain (dB)", traces=[dict(name="V(OUT)", view="mag_db")], limits=[]),
            dict(ylabel="phase (deg)", traces=[dict(name="V(INP)", view="phase_deg")], limits=[])], not_plotted={"I(RL)": "complex zero"})
        code, out = run(cfg, CIR, csv, self.d / "ac")
        self.assertEqual(code, 0, out)
        cfg["panels"][0]["traces"][0].pop("view")
        code, out = run(cfg, CIR, csv, self.d / "ac2")
        self.assertEqual(code, 2)
        self.assertIn("is complex", out)

    # ---- palette, line styles, placement (T030)
    def four_trace_setup(self):
        cir = self.write("four_tb.cir", "* four traces\nR1 a 0 1k\n.tran 0 22u 0 2n\n.save V(A) V(B) V(C) V(D)\n.end\n")
        t = np.arange(0, 22e-6 + 1e-9, 10e-9)
        rows = ["# testbench=four_tb.cir; qraw_points=%d; decimated_to=%d; step_count=1" % (len(t), len(t)), "step,Time,V(a),V(b),V(c),V(d)"]
        rows += [f"1,{x:.12g},{1 + k:.9g},{2 + 0.5 * k:.9g},{3 - k:.9g},{4 + 2 * k * k:.9g}" for x, k in zip(t, t / 22e-6)]
        csv = self.write("four.csv", "\n".join(rows) + "\n")
        cfg = dict(title="four", source="fixture", panels=[dict(ylabel="V", traces=[dict(name=n) for n in ("V(A)", "V(B)", "V(C)", "V(D)")])])
        return cir, csv, cfg

    def test_palette_order_and_styles_of_traces_1_to_4(self):
        cir, csv, cfg = self.four_trace_setup()
        res = self.plot(cfg, csv, "four", cir)
        got = [(s["name"], s["color"], s["ls"], s["marker"]) for s in res["styles"]]
        self.assertEqual(got, [("V(A)", "#0072B2", "-", None), ("V(B)", "#C62828", "--", None),
                               ("V(C)", "#A66F00", "-", None), ("V(D)", "#009E73", "--", None)])   # solid, dashed, solid, dashed
        self.assertEqual(res["legend"][0], ["V(A)", "V(B)", "V(C)", "V(D)"])
        svg = (self.d / "four" / "result.svg").read_text(encoding="utf-8")
        for col in ("#0072b2", "#c62828", "#a66f00", "#009e73"):
            self.assertIn(col, svg)
        self.assertNotIn(RED_FILL, svg)

    def test_palette_contrast_against_white(self):
        self.assertAlmostEqual(plotkit.contrast("#000000"), 21.0, places=1)
        self.assertAlmostEqual(plotkit.contrast("#ffffff"), 1.0, places=2)
        for name, col in plotkit.PALETTE:
            self.assertGreaterEqual(plotkit.contrast(col), 3.0, f"{name} {col}")
        self.assertEqual([n for n, _ in plotkit.PALETTE], ["blue", "red", "amber", "green", "purple", "black"])

    def test_line_styles_alternate_solid_dashed(self):
        """T031: only solid and dashed, alternating; no default markers. Dropped from T030: a distinct style per trace for the first
        six traces and markers from the 4th trace on (traces of the same parity now differ by colour only)."""
        self.assertEqual(plotkit.STYLES, ["-", "--"])
        styles = [plotkit.trace_style(i) for i in range(8)]
        self.assertEqual([s["ls"] for s in styles], ["-", "--"] * 4)
        self.assertEqual({s["marker"] for s in styles}, {None})
        self.assertEqual(len({s["color"] for s in styles[:6]}), 6)          # six different colours in palette order

    def test_style_override_per_trace(self):
        self.assertEqual(plotkit.trace_style(0, dict(color="#123456", ls=":", marker="s")), dict(color="#123456", ls=":", marker="s"))
        self.assertEqual(plotkit.trace_style(1)["color"], "#C62828")

    def test_dashed_trace_is_on_top_with_the_same_width(self):
        svg = (self.d / "a" / "result.svg").read_text(encoding="utf-8")
        import re
        widths = {m.group(2) for m in re.finditer(r'stroke: (#0072b2|#c62828); stroke-width: ([0-9.]+)', svg)}
        self.assertEqual(widths, {"1.8"})                                   # solid and dashed trace: same width
        blue, red = svg.index("stroke: #0072b2; stroke-width: 1.8"), svg.index("stroke: #c62828; stroke-width: 1.8")
        self.assertLess(blue, red)                                          # drawn later = on top
        self.assertIn("stroke-dasharray", svg[svg.rindex("<path", 0, red):red])      # the later (top) trace is the dashed one
        self.assertNotIn("stroke-dasharray", svg[svg.rindex("<path", 0, blue):blue])

    def coincident_png(self):
        cir = self.write("co_tb.cir", "* coincident\nR1 a 0 1k\n.tran 0 22u 0 2n\n.save V(INP) V(OUT)\n.end\n")
        t = np.arange(0, 22e-6 + 1e-9, 10e-9)
        rows = ["# testbench=co_tb.cir; qraw_points=%d; decimated_to=%d; step_count=1" % (len(t), len(t)), "step,Time,V(inp),V(out)"]
        rows += [f"1,{x:.12g},5,5" for x in t]                              # V(INP) = V(OUT) exactly
        csv = self.write("co.csv", "\n".join(rows) + "\n")
        cfg = dict(title="coincident", source="fixture", panels=[dict(ylabel="V", traces=[dict(name="V(INP)"), dict(name="V(OUT)")])])
        self.plot(cfg, csv, "co", cir)
        return self.d / "co" / "result.png"

    def test_coincident_traces_both_visible_in_the_png(self):
        from PIL import Image
        a = np.asarray(Image.open(self.coincident_png()).convert("RGB")).astype(int)

        def near(c, tol=45):
            return (np.abs(a - np.array(c)) < tol).all(axis=2)
        blue, red = near((0x00, 0x72, 0xB2)), near((0xC6, 0x28, 0x28))
        best = max(range(a.shape[0]), key=lambda r: min(blue[r].sum(), red[r].sum()))
        self.assertGreaterEqual(blue[best].sum(), 30, "solid blue trace must show between the dashes")
        self.assertGreaterEqual(red[best].sum(), 30, "dashed red trace on top")
        seq = [("r" if red[best][i] else "b" if blue[best][i] else "-") for i in range(a.shape[1])]
        runs = [k for i, k in enumerate(seq) if k != "-" and (i == 0 or seq[i - 1] != k)]
        self.assertGreaterEqual(len(runs), 12)                               # alternating red dash / blue gap along the line

    def test_dash_and_gap_lengths_in_the_png(self):
        from PIL import Image
        a = np.asarray(Image.open(self.coincident_png()).convert("RGB")).astype(int)
        red = (np.abs(a - np.array((0xC6, 0x28, 0x28))) < 45).all(axis=2)
        row = red[max(range(a.shape[0]), key=lambda r: red[r].sum())]
        runs, n = [], 0
        for v in row:                                                        # lengths of red runs (dashes) and gaps
            if v:
                n += 1
            elif n:
                runs.append(n)
                n = 0
        inner = runs[1:-1]
        self.assertTrue(inner and min(inner) >= 6, inner)                    # dash >= 6 px at the default size (150 dpi)
        gaps, g, seen = [], 0, False
        for v in row:
            if v:
                if seen and g:
                    gaps.append(g)
                seen, g = True, 0
            elif seen:
                g += 1
        self.assertTrue(gaps and min(gaps) >= 4, gaps)                       # gap >= 4 px

    def test_single_trace_figure(self):
        cir = self.write("one_tb.cir", "* one\nR1 a 0 1k\n.tran 0 22u 0 2n\n.save V(OUT)\n.end\n")
        res = self.plot(dict(panels=[dict(ylabel="V", traces=[dict(name="V(OUT)")])]), self.csv, "one", cir)
        self.assertEqual(res["legend"][0], ["V(OUT)"])
        self.assertEqual(res["styles"][0]["color"], "#0072B2")
        self.assertNotIn(RED_FILL, (self.d / "one" / "result.svg").read_text(encoding="utf-8"))

    def test_measurement_labels_do_not_overlap(self):
        res = self.plot(self.cfg, self.csv, "ov")
        box = res["label_boxes"][0]
        rects = [b["rect"] for b in box["labels"]] + [box["notes"], box["legend"]]
        texts = {b["text"] for b in box["labels"]}
        self.assertIn("[M] overshoot", texts)
        self.assertIn("[M] v_max", texts)                    # the two points sit on the same sample
        for i, a in enumerate(rects):
            for b in rects[i + 1:]:
                self.assertFalse(plotkit.overlap(a, b), (a, b))

    def test_legend_and_notes_do_not_cover_traces(self):
        res = self.plot(self.cfg, self.csv, "lg1")
        cir, csv, cfg = self.four_trace_setup()
        res4 = self.plot(cfg, csv, "lg2", cir)
        for r in (res, res4):
            box = r["label_boxes"][0]
            self.assertEqual(box["legend_hits"], 0)
            self.assertEqual(box["notes_hits"], 0)

    def test_png_shows_line_styles_and_matches_the_svg_run(self):
        png = (self.d / "a" / "result.png").read_bytes()
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertIn("stroke-dasharray", self.svg)          # the dashed second trace and the limit lines are in the SVG

    def test_si_format(self):
        self.assertEqual(plotkit.si(235.8e-9, "s"), "235.8 ns")
        self.assertEqual(plotkit.si(8.0, "V"), "8 V")
        self.assertEqual(plotkit.si(2.5e6, "Hz"), "2.5 MHz")

    # ---- .step labels, per-run styles, derived traces (T034)
    def two_step_setup(self, step_line=".step param SGN list 1 -1", signals=("V(A)", "V(B)")):
        """Two runs; the runs coincide until 11 us. V(A) 1 V + ramp, V(B) = V(A) + 1 mV (so the difference is 1 mV)."""
        cir = self.write("st_tb.cir", "* two runs\nR1 a 0 1k\n.tran 0 22u 0 2n\n" + (step_line + "\n" if step_line else "")
                         + ".save V(A) V(B)\n.end\n")
        t = np.arange(0, 22e-6 + 1e-9, 20e-9)
        rows = ["# testbench=st_tb.cir; qraw_points=%d; decimated_to=%d; step_count=2" % (len(t), len(t)), "step,Time,V(a),V(b)"]
        for run, sgn in ((1, 1), (2, -1)):
            for x in t:
                a = 1 + 4 * x / 22e-6 if x < 11e-6 else 3 + sgn * 0.5 * (x - 11e-6) / 11e-6
                rows.append(f"{run},{x:.12g},{a:.10g},{a + 1e-3:.10g}")
        csv = self.write("st.csv", "\n".join(rows) + "\n")
        cfg = dict(title="two runs", source="fixture", steps=[1, 2],
                   panels=[dict(ylabel="V", traces=[dict(name=n) for n in signals])],
                   not_plotted={} if len(signals) == 2 else {"V(B)": "fixture: V(A) + 1 mV"})
        return cir, csv, cfg

    def test_step_legend_labels_from_step_line(self):
        cir, csv, cfg = self.two_step_setup()
        res = self.plot(cfg, csv, "st1", cir)
        # T035: no step_values header -> QSPICE order (list sorted ascending), marked [A] + WARNING (replaces the T034 written-order labels)
        self.assertEqual(res["legend"][0], ["V(A)  SGN=-1 [A]", "V(A)  SGN=1 [A]", "V(B)  SGN=-1 [A]", "V(B)  SGN=1 [A]"])
        self.assertEqual(len(res["warnings"]), 1)
        svg = (self.d / "st1" / "result.svg").read_text(encoding="utf-8")
        for e in ("V(A)  SGN=1 [A]", "V(B)  SGN=-1 [A]"):
            self.assertIn(e, svg)

    def test_step_labels_lin_dec_and_si(self):
        v = lambda line: plotkit.step_values(f"* x\n{line}\n")
        self.assertEqual(v(".step param RL list 1k 4.7k 10meg"), ("RL", [1e3, 4.7e3, 1e7]))
        self.assertEqual(v(".step param C lin 1u 3u 1u")[1], [1e-6, 2e-6, 3e-6][:3])
        self.assertEqual(len(v(".step dec param F 10 1k 2")[1]), 5)
        self.assertEqual(v(".step temp list -40 125"), ("temp", [-40.0, 125.0]))
        csv_data = type("D", (), {"steps": {1: 0, 2: 0, 3: 0}})()
        labels, w, _ = plotkit.step_labels("* x\n.step param C lin 1u 3u 1u\n", csv_data, [1, 2, 3])
        self.assertEqual(labels, {1: "C=1u [A]", 2: "C=2u [A]", 3: "C=3u [A]"})
        self.assertEqual(len(w), 1)

    def test_step_fallback_label_and_warning(self):
        cir, csv, cfg = self.two_step_setup(step_line="")            # two runs, no .step line
        res = self.plot(cfg, csv, "st2", cir)
        self.assertEqual(res["legend"][0][:2], ["V(A)  run 1", "V(A)  run 2"])
        self.assertEqual(len(res["warnings"]), 1)
        self.assertTrue(res["warnings"][0].startswith("WARNING"))
        code, out = run(cfg, cir, csv, self.d / "st2b")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING", out)
        cir2, csv2, cfg2 = self.two_step_setup(step_line=".step param SGN list 1 -1 5")   # 3 values, 2 runs
        self.assertIn("WARNING", self.plot(cfg2, csv2, "st2c", cir2)["warnings"][0])

    def test_run_styles_solid_then_dashed_colour_per_signal(self):
        cir, csv, cfg = self.two_step_setup()
        res = self.plot(cfg, csv, "st3", cir)
        got = [(s["name"], s["step"], s["color"], s["ls"]) for s in res["styles"]]
        self.assertEqual(got, [("V(A)", 1, "#0072B2", "-"), ("V(A)", 2, "#0072B2", "--"),
                               ("V(B)", 1, "#C62828", "-"), ("V(B)", 2, "#C62828", "--")])
        svg = (self.d / "st3" / "result.svg").read_text(encoding="utf-8")
        import re
        styles = re.findall(r'style="([^"]*stroke-width: 1\.8[^"]*)"', svg)
        self.assertEqual(len(styles), 4 + 4)                                    # 4 plotted runs + 4 legend handles
        self.assertFalse([x for x in styles if "opacity" in x])                 # no alpha / lightness trick (replaces T030/T031 alpha)

    def test_three_runs_alternate_solid_dashed_solid(self):
        t = np.arange(0, 22e-6 + 1e-9, 1e-6)
        cir = self.write("st3_tb.cir", "* r\nR1 a 0 1k\n.tran 0 22u 0 2n\n.step param X list 1 2 3\n.save V(A)\n.end\n")
        rows = ["# testbench=st3_tb.cir; qraw_points=1; decimated_to=1; step_count=3", "step,Time,V(a)"]
        rows += [f"{r},{x:.9g},{r * x * 1e5:.9g}" for r in (1, 2, 3) for x in t]
        csv = self.write("st3.csv", "\n".join(rows) + "\n")
        res = self.plot(dict(steps=[1, 2, 3], panels=[dict(ylabel="V", traces=[dict(name="V(A)")])]), csv, "st3r", cir)
        self.assertEqual([s["ls"] for s in res["styles"]], ["-", "--", "-"])

    def test_one_signal_several_runs_colour_per_run(self):
        cir, csv, cfg = self.two_step_setup(signals=("V(A)",))
        res = self.plot(cfg, csv, "st4", cir)
        self.assertEqual([(s["color"], s["ls"]) for s in res["styles"]], [("#0072B2", "-"), ("#C62828", "--")])
        self.assertEqual(res["legend"][0], ["V(A)  SGN=-1 [A]", "V(A)  SGN=1 [A]"])

    def test_coincident_runs_both_visible_in_the_png(self):
        from PIL import Image
        cir, _, cfg = self.two_step_setup(signals=("V(A)",))
        t = np.arange(0, 22e-6 + 1e-9, 20e-9)
        rows = ["# testbench=st_tb.cir; qraw_points=1; decimated_to=1; step_count=2", "step,Time,V(a),V(b)"]
        rows += [f"{r},{x:.12g},5,5" for r in (1, 2) for x in t]               # both runs identical and flat
        csv = self.write("st5.csv", "\n".join(rows) + "\n")
        self.plot(cfg, csv, "st5", cir)
        a = np.asarray(Image.open(self.d / "st5" / "result.png").convert("RGB")).astype(int)
        near = lambda c: (np.abs(a - np.array(c)) < 45).all(axis=2)
        blue, red = near((0x00, 0x72, 0xB2)), near((0xC6, 0x28, 0x28))
        best = max(range(a.shape[0]), key=lambda r: min(blue[r].sum(), red[r].sum()))
        self.assertGreaterEqual(blue[best].sum(), 30)       # run 1 (solid) shows between the dashes of run 2
        self.assertGreaterEqual(red[best].sum(), 30)        # run 2 (dashed) on top
        seq = [("r" if red[best][i] else "b" if blue[best][i] else "-") for i in range(a.shape[1])]
        runs = [k for i, k in enumerate(seq) if k != "-" and (i == 0 or seq[i - 1] != k)]
        self.assertGreaterEqual(len(runs), 8)

    def derived_cfg(self, expr="V(B)-V(A)", **kw):
        cir, csv, cfg = self.two_step_setup()
        cfg["panels"].append(dict(ylabel="difference", traces=[dict(expr=expr, label=kw.pop("label", expr), scale=1e3, unit="mV")]))
        return cir, csv, cfg

    def test_derived_trace_is_the_column_difference(self):
        cir, csv, cfg = self.derived_cfg()
        res = self.plot(cfg, csv, "dv", cir)
        data = plotkit.Data(csv)
        x, y = plotkit.derived_series(data, cfg["panels"][1]["traces"][0], 2)
        _, ya = data.series("V(A)", 2)
        _, yb = data.series("V(B)", 2)
        np.testing.assert_allclose(y, (yb - ya) * 1e3)
        self.assertAlmostEqual(float(y.mean()), 1.0, places=6)                  # 1 mV, shown as 1.0 on the mV scale
        self.assertEqual(res["legend"][1], ["V(B)-V(A)  SGN=-1 [A]", "V(B)-V(A)  SGN=1 [A]"])
        svg = (self.d / "dv" / "result.svg").read_text(encoding="utf-8")
        self.assertIn("difference [mV (x1000)]", svg)                          # unit and scale on the axis label
        self.assertEqual(len(res["warnings"]), 1)

    def test_derived_trace_is_no_save_name_and_save_check_stays(self):
        cir, csv, cfg = self.derived_cfg()
        cfg["panels"][0]["traces"] = cfg["panels"][0]["traces"][:1]             # V(B) no longer plotted -> self-check fires
        with self.assertRaises(plotkit.PlotkitError) as cm:
            self.plot(cfg, csv, "dv2", cir)
        self.assertIn("V(B)", str(cm.exception))

    def test_unsupported_expressions_are_errors(self):
        for expr in ("V(A)*V(B)", "V(A)-V(B)-V(C)", "__import__('os')", "-V(A)", "V(A)-2", "abs(V(A))-V(B)", "V(A)"):
            with self.assertRaises(plotkit.PlotkitError, msg=expr):
                cir, csv, cfg = self.derived_cfg(expr)
                self.plot(cfg, csv, "dve", cir)
        with self.assertRaises(plotkit.PlotkitError):                           # unknown column
            cir, csv, cfg = self.derived_cfg("V(A)-V(Z)")
            self.plot(cfg, csv, "dvz", cir)
        with self.assertRaises(plotkit.PlotkitError):                           # label must show the real expression
            cir, csv, cfg = self.derived_cfg()
            cfg["panels"][1]["traces"][0]["label"] = "something else"
            self.plot(cfg, csv, "dvl", cir)
        cir, csv, cfg = self.derived_cfg("V(A)-V(B)", label="V(A) - V(B)")      # whitespace in the label is fine
        self.plot(cfg, csv, "dvw", cir)

    def test_step_plot_is_deterministic(self):
        cir, csv, cfg = self.derived_cfg()
        self.plot(cfg, csv, "dd1", cir)
        self.plot(cfg, csv, "dd2", cir)
        for f in ("result.svg", "result.png"):
            self.assertEqual((self.d / "dd1" / f).read_bytes(), (self.d / "dd2" / f).read_bytes())

    # ---- step order (T035): QSPICE runs `.step list` ascending; the real values come from the CSV header (engine log)
    def with_header(self, csv, param, values):
        lines = pathlib.Path(csv).read_text(encoding="utf-8").split("\n")
        lines[0] += f"; step_param={param}; step_values={','.join(values)}; step_source=log"
        return self.write(pathlib.Path(csv).stem + "_h.csv", "\n".join(lines))

    def three_run_setup(self, line=".step param X list 3 1 2"):
        cir = self.write("o3_tb.cir", "* r\nR1 a 0 1k\n.tran 0 22u 0 2n\n" + line + "\n.save V(A)\n.end\n")
        t = np.arange(0, 22e-6 + 1e-9, 1e-6)
        rows = ["# testbench=o3_tb.cir; qraw_points=1; decimated_to=1; step_count=3", "step,Time,V(a)"]
        rows += [f"{r},{x:.9g},{r * x * 1e5:.9g}" for r in (1, 2, 3) for x in t]
        csv = self.write("o3.csv", "\n".join(rows) + "\n")
        return cir, csv, dict(steps=[1, 2, 3], panels=[dict(ylabel="V", traces=[dict(name="V(A)")])])

    def test_header_values_give_the_labels_in_run_order(self):          # (i) list 3 1 2 with step_values header
        cir, csv, cfg = self.three_run_setup()
        res = self.plot(cfg, self.with_header(csv, "x", ["1", "2", "3"]), "o3h", cir)
        self.assertEqual(res["legend"][0], ["V(A)  X=1", "V(A)  X=2", "V(A)  X=3"])   # case of the name from the .cir, no [A]
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["step_report"], ["run 1 = X=1 (source: log)", "run 2 = X=2 (source: log)", "run 3 = X=3 (source: log)"])

    def test_without_header_ascending_is_assumed(self):                 # (ii) same data, no header
        cir, csv, cfg = self.three_run_setup()
        res = self.plot(cfg, csv, "o3n", cir)
        self.assertEqual(res["legend"][0], ["V(A)  X=1 [A]", "V(A)  X=2 [A]", "V(A)  X=3 [A]"])
        self.assertEqual(len(res["warnings"]), 1)
        self.assertIn("step order assumed ascending", res["warnings"][0])
        self.assertEqual(res["step_report"][0], "run 1 = X=1 (source: cir-ascending)")

    def test_list_1_minus_1_is_run1_minus1(self):                       # (iii) the tb_pol_967 case
        cir, csv, cfg = self.two_step_setup()
        res = self.plot(cfg, csv, "o2", cir)
        self.assertEqual(res["step_report"], ["run 1 = SGN=-1 (source: cir-ascending)", "run 2 = SGN=1 (source: cir-ascending)"])
        res = self.plot(cfg, self.with_header(csv, "sgn", ["-1", "1"]), "o2h", cir)
        self.assertEqual(res["step_report"], ["run 1 = SGN=-1 (source: log)", "run 2 = SGN=1 (source: log)"])
        self.assertEqual(res["legend"][0][:2], ["V(A)  SGN=-1", "V(A)  SGN=1"])

    def test_header_wrong_count_is_ignored_with_warning(self):
        cir, csv, cfg = self.three_run_setup()
        res = self.plot(cfg, self.with_header(csv, "x", ["1", "2"]), "o3w", cir)
        self.assertTrue(any("do not match" in w for w in res["warnings"]))
        self.assertEqual(res["legend"][0][0], "V(A)  X=1 [A]")

    def test_lin_descending_is_marked_unknown(self):
        cir, csv, cfg = self.three_run_setup(".step param X lin 3 1 -1")
        res = self.plot(cfg, csv, "o3d", cir)
        self.assertEqual(res["legend"][0], ["V(A)  X=3 [A]", "V(A)  X=2 [A]", "V(A)  X=1 [A]"])
        self.assertTrue(any("order is unknown" in w for w in res["warnings"]))

    def test_old_csv_without_header_still_plots(self):                  # (v)
        cir, csv, cfg = self.two_step_setup()
        code, out = run(cfg, cir, csv, self.d / "old")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: step order assumed ascending", out)
        self.assertIn("run 1 = SGN=-1 (source: cir-ascending)", out)


class SimulatorField(unittest.TestCase):
    """T044: CONFIG key `simulator` in the footer; LTspice-layout CSV (hand-made fixture, same layout as run_ltspice.py writes)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def cfg(self, **kw):
        c = dict(title="LTspice RC fixture", source="fixture", steps=[1, 2, 3],
                 panels=[dict(ylabel="voltage (V)", traces=[dict(name="V(V_RC)")], measures=[], limits=[])])   # name as the .save line writes it
        c.update(kw)
        return c

    def test_footer_contains_the_simulator_text(self):
        csv = self.d / "r.csv"
        step_csv(csv)
        cfg = copy.deepcopy(result_template.CONFIG)
        cfg["panels"][0]["limits"][0]["spec"] = "K03"
        cfg["simulator"] = "qspice 1.2.3"
        code, out = run(cfg, CIR, csv, self.d / "a")
        self.assertEqual(code, 0, out)
        self.assertNotIn("'simulator' is missing", out)
        svg = (self.d / "a" / "result.svg").read_text(encoding="utf-8")
        self.assertRegex(svg, r"SHA256 [0-9a-f]{64}\s+\|\s+simulator: qspice 1\.2\.3\s+\|\s+data: r\.csv")

    def test_missing_simulator_says_not_stated_with_warning_and_still_writes_files(self):
        csv = self.d / "r2.csv"
        step_csv(csv)
        cfg = copy.deepcopy(result_template.CONFIG)
        cfg["panels"][0]["limits"][0]["spec"] = "K03"
        del cfg["simulator"]
        code, out = run(cfg, CIR, csv, self.d / "b")
        self.assertEqual(code, 0, out)                                   # a warning, not an error
        self.assertEqual(out.count("WARNING: CONFIG key 'simulator' is missing"), 1)
        svg = (self.d / "b" / "result.svg").read_text(encoding="utf-8")
        self.assertIn("simulator: not stated", svg)
        self.assertTrue((self.d / "b" / "result.png").stat().st_size > 1000)

    def test_old_config_without_the_key_keeps_working(self):
        cfg = self.cfg()
        code, out = run(cfg, HERE / "fixtures" / "ltspice_rc.cir", HERE / "fixtures" / "ltspice_rc.csv", self.d / "c")
        self.assertEqual(code, 0, out)

    def test_ltspice_csv_resolves_a_save_name_case_insensitively(self):
        cfg = self.cfg(simulator="ltspice 26.1.1")
        cir, csv = HERE / "fixtures" / "ltspice_rc.cir", HERE / "fixtures" / "ltspice_rc.csv"
        self.assertIn("V(v_rc)", csv.read_text(encoding="utf-8").splitlines()[1])          # lower-case column
        self.assertIn(".save V(V_RC)", cir.read_text(encoding="utf-8"))                      # upper-case .save name
        code, out = run(cfg, cir, csv, self.d / "e")
        self.assertEqual(code, 0, out)
        self.assertIn("run 1 = X=1 (source: log)", out)
        self.assertIn("run 3 = X=3 (source: log)", out)
        self.assertNotIn("[A]", out)
        svg = (self.d / "e" / "result.svg").read_text(encoding="utf-8")
        self.assertIn("V(V_RC)  X=1", svg)                                  # legend: .save spelling
        self.assertIn("simulator: ltspice 26.1.1", svg)
        self.assertTrue((self.d / "e" / "result.png").is_file())


if __name__ == "__main__":
    unittest.main()

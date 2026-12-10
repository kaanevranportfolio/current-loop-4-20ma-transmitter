"""Offline tests for hierarchical `.save V(<instance>:<node>)` names (00_coordination/T052): circuits.py accepts them without a probe
box and with one WARNING each, a misspelled normal net or instance is still an error; plotkit plots them and marks them in the footer.
Run: python -m unittest discover docs\\sim\\tests"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import circuits  # noqa: E402
import plotkit  # noqa: E402

FIX = HERE / "fixtures"
CIR, LAYOUT = FIX / "opa2192_buffer_step.cir", FIX / "opa2192_buffer_step_layout.py"
SAVE = ".save V(OUT) V(INP)"


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = circuits.main([*map(str, args), "--date", "2026-10-24"])
    return code, buf.getvalue()


class InternalSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)
        cls.text = CIR.read_text(encoding="utf-8")
        assert SAVE in cls.text

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def variant(self, name, save):
        p = self.d / name
        p.write_text(self.text.replace(SAVE, save), encoding="utf-8")
        return p

    def test_hierarchical_name_passes_with_one_warning_and_no_new_probe(self):
        base_code, base = run(CIR, "--layout", LAYOUT, "--check-only")
        p = self.variant("h.cir", SAVE + " V(xu1:vclp) V(XU1:VCLN)")
        code, out = run(p, "--layout", LAYOUT, "--check-only")
        self.assertEqual((base_code, code), (0, 0), out)
        self.assertEqual(out.count("internal node, not drawn"), 2)           # one WARNING per name
        self.assertIn("WARNING: .save V(xu1:vclp): internal node, not drawn", out)
        self.assertEqual(out.count("WARNING"), base.count("WARNING") + 2)    # nothing else changed

    def test_figure_has_no_new_probe(self):
        p = self.variant("f.cir", SAVE + " V(xu1:vclp)")
        a, b = self.d / "a", self.d / "b"
        self.assertEqual(run(CIR, "--layout", LAYOUT, "--out", a)[0], 0)
        self.assertEqual(run(p, "--layout", LAYOUT, "--out", b)[0], 0)
        sa, sb = (x / "circuit.svg" for x in (a, b))
        ta, tb = sa.read_text(encoding="utf-8"), sb.read_text(encoding="utf-8")
        self.assertNotIn("xu1:vclp)</text>", tb.split("SHA256")[0].replace(".save V(OUT) V(INP) V(xu1:vclp)", ""))   # only the .save note names it
        self.assertEqual(ta.count(RED_PROBE), tb.count(RED_PROBE))

    def test_misspelled_normal_net_and_unknown_instance_are_still_errors(self):
        code, out = run(self.variant("n.cir", SAVE + " V(OUTT)"), "--layout", LAYOUT, "--check-only")
        self.assertNotEqual(code, 0)
        self.assertIn("net OUTT is not in the netlist", out)
        code, out = run(self.variant("i.cir", SAVE + " V(xu9:vclp)"), "--layout", LAYOUT, "--check-only")
        self.assertNotEqual(code, 0)
        self.assertIn("subcircuit instance xu9 is not in the netlist", out)

    def test_plotkit_plots_the_hierarchical_name_and_marks_it_internal(self):
        csv = self.d / "r.csv"
        csv.write_text("# testbench=x.cir; step_count=1\nstep,Time,V(out),V(xu1:vclp)\n" +
                       "".join(f"1,{i * 1e-6},{i * 0.1},{5 - i * 0.1}\n" for i in range(11)), encoding="utf-8")
        cir = self.d / "p.cir"
        cir.write_text(self.text.replace(SAVE, ".save V(OUT) V(xu1:vclp)"), encoding="utf-8")
        panels = [dict(ylabel="voltage (V)", traces=[dict(name="V(OUT)"), dict(name="V(XU1:VCLP)")], measures=[], limits=[])]
        res = plotkit.plot_result(plotkit.Data(csv), panels, ["V(OUT)", "V(xu1:vclp)"], cir, csv, self.d / "plot", "2026-10-24",
                                  simulator="ltspice 26.1.1")
        self.assertEqual(res["legend"][0], ["V(OUT)", "V(xu1:vclp)"])        # legend = the .save spelling
        self.assertIn("internal node (not drawn in circuit.png): V(xu1:vclp)", (self.d / "plot" / "result.svg").read_text(encoding="utf-8"))


RED_PROBE = 'stroke="#b91c1c"'

if __name__ == "__main__":
    unittest.main()

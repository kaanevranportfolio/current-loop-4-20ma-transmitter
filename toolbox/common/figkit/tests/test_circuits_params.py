"""Offline tests for X-line `PARAMS:` parsing and the DRAFT-layout footer of docs\sim\circuits.py (00_coordination/T002).
Fixtures: tests/fixtures/params_*.cir with a dummy `.SUBCKT FOO IN OUT PARAMS: STEADY_STATE=0` (no vendor model). No simulator.
Run: python -m unittest discover docs/sim/tests"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import circuits  # noqa: E402

FIX = HERE / "fixtures"
DATE = "2026-10-26"


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = circuits.main([*map(str, args), "--date", DATE])
    return code, out.getvalue(), err.getvalue()


class XLine(unittest.TestCase):
    def x(self, case):
        return circuits.Netlist(FIX / f"params_{case}.cir").comps["X1"]

    def check(self, case):
        c = self.x(case)
        self.assertEqual((c["value"], c["nodes"]), ("FOO", ["in", "out"]))

    def test_a_params_steady_state_0(self):
        self.check("a_params0")

    def test_b_params_steady_state_1(self):
        self.check("b_params1")

    def test_c_no_parameters(self):
        self.check("c_noparams")

    def test_d_name_value_without_params_keyword(self):
        self.check("d_nameval")

    def test_e_lowercase_params(self):
        self.check("e_lower")

    def test_f_params_without_subckt_name_is_a_clear_error(self):
        with self.assertRaises(circuits.NetlistError) as cm:
            circuits.Netlist(FIX / "params_f_nosubckt.cir")
        self.assertIn("PARAMS:", str(cm.exception))
        code, out, _ = run(FIX / "params_f_nosubckt.cir", "--check-only")
        self.assertEqual(code, 2)
        self.assertIn("ERROR: NetlistError", out)


class Draft(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)
        cls.tb = FIX / "loop_tb.cir"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_g_unedited_draft_gets_footer_and_warning_exit_0(self):
        lay = self.d / "g_layout.py"
        self.assertEqual(run(self.tb, "--draft", lay)[0], 0)
        self.assertTrue(lay.read_text(encoding="utf-8").startswith("# DRAFT layout for"))
        out_dir = self.d / "g"
        code, out, err = run(self.tb, "--layout", lay, "--out", out_dir)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING", err)
        svg = (out_dir / "circuit.svg").read_text(encoding="utf-8")
        self.assertIn("DRAFT layout, not a final figure", svg)
        self.assertNotIn("(hand layout)", svg)

    def test_h_normal_layout_footer_unchanged(self):
        out_dir = self.d / "h"
        code, out, err = run(self.tb, "--layout", FIX / "loop_tb_layout.py", "--out", out_dir)
        self.assertEqual(code, 0, out)
        self.assertEqual(err, "")
        svg = (out_dir / "circuit.svg").read_text(encoding="utf-8")
        self.assertIn("loop_tb_layout.py (hand layout)", svg)
        self.assertNotIn("DRAFT layout", svg)

    def test_i_empty_layout_file_does_not_crash(self):
        lay = self.d / "i_layout.py"
        lay.write_text("", encoding="utf-8")
        code, out, _ = run(self.tb, "--layout", lay, "--out", self.d / "i")
        self.assertEqual(code, 2)
        self.assertIn("must define layout", out)


if __name__ == "__main__":
    unittest.main()

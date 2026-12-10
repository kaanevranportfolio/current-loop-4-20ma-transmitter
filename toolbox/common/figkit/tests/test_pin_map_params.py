"""Offline tests for X-line `PARAMS:` handling in docs\\sim\\pin_map.py instance_nets (00_coordination/T003).
Fixtures: tests/fixtures/pinmap_params_*.cir (dummy `.SUBCKT FOO IN OUT PARAMS: STEADY_STATE=0`, no vendor model). No simulator.
Run: python -m unittest discover docs/sim/tests"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import pin_map  # noqa: E402

FIX = HERE / "fixtures"


def nets(case):
    return pin_map.instance_nets((FIX / f"pinmap_params_{case}.cir").read_text(encoding="utf-8"), "XU1")


class InstanceNets(unittest.TestCase):
    def test_a_params_steady_state_0(self):
        self.assertEqual(nets("a_params0"), ["in", "out"])

    def test_b_params_steady_state_1(self):
        self.assertEqual(nets("b_params1"), ["in", "out"])

    def test_c_no_parameters(self):
        self.assertEqual(nets("c_noparams"), ["in", "out"])

    def test_d_name_value_without_params_keyword(self):
        self.assertEqual(nets("d_nameval"), ["in", "out"])

    def test_e_lowercase_params(self):
        self.assertEqual(nets("e_lower"), ["in", "out"])

    def test_f_params_without_subckt_name_is_a_clear_problem(self):
        with self.assertRaises(ValueError) as cm:
            nets("f_nosubckt")
        self.assertIn("PARAMS:", str(cm.exception))
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(buf):
            code = pin_map.main(["--cir", str(FIX / "pinmap_params_f_nosubckt.cir"), "--instance", "XU1",
                                 "--part", "FOO", "--out", str(pathlib.Path(d) / "x.svg")])
        self.assertEqual(code, 2)
        self.assertIn("ERROR:", buf.getvalue())


if __name__ == "__main__":
    unittest.main()

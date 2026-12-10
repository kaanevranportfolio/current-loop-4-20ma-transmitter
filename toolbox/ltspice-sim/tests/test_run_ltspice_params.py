"""Offline test of the X-line pre-check in tools/run_ltspice.py: `PARAMS:` is the parameter list, not the subcircuit name
(00_coordination/T002). Fixtures: tests/fixtures/params_*.cir (dummy `.SUBCKT FOO IN OUT PARAMS: STEADY_STATE=0`, no vendor model);
the stub LTspice is used, no simulator is started.
Run: python -m unittest discover tools/tests"""
import pathlib
import shutil
import unittest

from test_run_ltspice import Base

FIX = pathlib.Path(__file__).resolve().parent / "fixtures"


class PreCheckParams(Base):
    def setUp(self):
        super().setUp()
        shutil.copy(FIX / "params_dummy_model.lib", self.sim / "models" / "m.lib")

    def run_case(self, case):
        text = (FIX / f"params_{case}.cir").read_text(encoding="utf-8").replace("params_dummy_model.lib", "models/m.lib")
        self.tb.write_text(text, encoding="utf-8")
        return self.run_main()

    def test_a_params_steady_state_0(self):
        self.assertEqual(self.run_case("a_params0")[0], 0)

    def test_b_params_steady_state_1(self):
        self.assertEqual(self.run_case("b_params1")[0], 0)

    def test_c_no_parameters(self):
        self.assertEqual(self.run_case("c_noparams")[0], 0)

    def test_d_name_value_without_params_keyword(self):
        self.assertEqual(self.run_case("d_nameval")[0], 0)

    def test_e_lowercase_params(self):
        self.assertEqual(self.run_case("e_lower")[0], 0)

    def test_f_params_without_subckt_name_is_a_clear_problem(self):
        code, out = self.run_case("f_nosubckt")
        self.assertEqual(code, 3)
        self.assertIn("no subcircuit name before it", out)
        self.assertNotIn("Traceback", out)

    def test_g_undefined_subckt_still_rejected(self):
        code, out = self.run_case("g_undefined")
        self.assertEqual(code, 3)
        self.assertIn("'BAR' is not defined", out)


if __name__ == "__main__":
    unittest.main()

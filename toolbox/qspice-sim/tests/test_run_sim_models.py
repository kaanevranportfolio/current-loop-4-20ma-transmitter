"""Offline test of Test-Models in tools\run_sim.ps1, X-line parsing (00_coordination/T001). Fixtures: tests\fixtures\run_sim_*.cir with a
dummy `.SUBCKT FOO IN OUT PARAMS: STEADY_STATE=0` (no vendor model). Only the Test-Models function is loaded (run_sim_testmodels.ps1);
no simulator is started.
Run: python -m unittest discover tools\tests"""
import os
import pathlib
import shutil
import subprocess
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]
FIX = pathlib.Path(__file__).resolve().parent / "fixtures"
PS = shutil.which("powershell") or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                                "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def problems(case):
    r = subprocess.run([PS, "-NoProfile", "-File", str(FIX / "run_sim_testmodels.ps1"),
                        "-Script", str(TOOLS / "run_sim.ps1"), "-Cir", str(FIX / f"run_sim_{case}.cir")],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    return int(lines[0].split("=")[1]), lines[1:]


@unittest.skipUnless(os.name == "nt", "needs Windows PowerShell")
class TestModelsXLine(unittest.TestCase):
    def test_a_params_steady_state_0(self):
        self.assertEqual(problems("a_params0")[0], 0)

    def test_b_params_steady_state_1(self):
        self.assertEqual(problems("b_params1")[0], 0)

    def test_c_no_parameters(self):
        self.assertEqual(problems("c_noparams")[0], 0)

    def test_d_name_value_without_params_keyword(self):
        self.assertEqual(problems("d_nameval")[0], 0)

    def test_e_undefined_subckt_still_rejected(self):
        n, lines = problems("e_undefined")
        self.assertEqual(n, 1)
        self.assertIn("'BAR'", lines[0])  # rejected for the right name, not for PARAMS:


if __name__ == "__main__":
    unittest.main()

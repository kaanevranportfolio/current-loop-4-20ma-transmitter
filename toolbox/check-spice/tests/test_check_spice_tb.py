"""T-066 tests of check_spice.py --tb (report section g4: the net each grp=gnd / gnd-r port sits on in the testbench netlists).
SYNTHETIC model, pin map and netlists in a temp dir. Run: python -m pytest toolbox\\check-spice\\tests\\test_check_spice_tb.py -q"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check_spice as cs  # noqa: E402

PORTS = "VIN OUT AGND DGND GND_1 DUM".split()
MODEL = ".subckt GRP " + " ".join(PORTS) + "\nR1 VIN OUT 1k\nR2 AGND 0 1k\nR3 DGND 0 1k\nR4 GND_1 0 1k\n.ends GRP\n"
NOTES = ["", "", "grp=gnd-r", "grp=gnd-r", "grp=gnd", "grp=dummy"]
HEAD = ("| Part | Doc (D<nn>) | Page | Pkg pin no | Datasheet pin name | Model file | .SUBCKT node position | SPICE node name | Label | Note |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n")
PINMAP = "# T\n\n## Pin eşleme\n" + HEAD + "".join(
    f"| GRP | D01 | 3 | {i} | {n} | m.lib | {i} | {n} | [R] | {NOTES[i - 1]} |\n" for i, n in enumerate(PORTS, 1)) + "\n## Ayrıntı\n"
LT = "V1 vin 0 5\nXU1 vin out agnd dgnd 0 dum GRP\nRl out 0 1k\n.end\n"
QS = "V1 vin 0 5\nXU1 vin out agnd dgnd agnd dum GRP\nRl out 0 1k\n.end\n"


class Tb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "m.lib").write_text(MODEL, encoding="utf-8")
        (self.d / "pm.md").write_text(PINMAP, encoding="utf-8")
        (self.d / "lt.cir").write_text(LT, encoding="utf-8")
        (self.d / "qs.cir").write_text(QS, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cs(self, *extra):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cs.main([str(self.d / "m.lib"), "--pinmap", str(self.d / "pm.md"), "--registry", str(self.d / "none.json"),
                            "--out", str(self.d / "r.md"), *extra])
        return code, (self.d / "r.md").read_text(encoding="utf-8") if code == 0 else buf.getvalue()

    def test_without_tb_the_report_has_no_g4(self):
        code, rep = self.run_cs()
        self.assertEqual(code, 0)
        self.assertNotIn("(g4)", rep)

    def test_nets_per_file_and_line(self):
        code, rep = self.run_cs("--tb", str(self.d / "lt.cir"))
        self.assertEqual(code, 0)
        g4 = rep[rep.index("(g4)"):]
        for line in ("`lt.cir` satır 2: XU1 AGND -> agnd", "`lt.cir` satır 2: XU1 DGND -> dgnd", "`lt.cir` satır 2: XU1 GND_1 -> 0"):
            self.assertIn(line, g4)
        self.assertNotIn("DUM ->", g4)                                  # dummy is not a ground-group port
        self.assertNotIn("Farklı dosyalarda", g4)

    def test_two_netlists_and_a_difference_stated_without_verdict(self):
        code, rep = self.run_cs("--tb", str(self.d / "lt.cir"), "--tb", str(self.d / "qs.cir"))
        g4 = rep[rep.index("(g4)"):]
        self.assertIn("`qs.cir` satır 2: XU1 GND_1 -> agnd", g4)
        self.assertIn("Farklı dosyalarda farklı düğüm: xu1 GND_1: `lt.cir` -> 0; `qs.cir` -> agnd.", g4)
        for word in ("doğru", "yanlış", "hatalı", "uygun"):
            self.assertNotIn(word, g4)
        self.assertIn("kanıtlamaz", g4)                                 # the limit is stated: output alone does not prove the connection

    def test_no_instance_and_missing_file(self):
        (self.d / "none.cir").write_text("V1 a 0 1\n.end\n", encoding="utf-8")
        _, rep = self.run_cs("--tb", str(self.d / "none.cir"))
        self.assertIn("`none.cir`: `GRP` örneği (X satırı) yok.", rep)
        code, msg = self.run_cs("--tb", str(self.d / "absent.cir"))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()

r"""T-065: polarity marks of a voltage source follow its DC value (symbols.Schematic.vsource, swap_marks None/True/False).
A plain negative DC value prints `+` at the n- side and `-` at the n+ side (only the two characters change place); a positive,
zero, waveform or AC value is drawn as before; a value that is neither a number nor a waveform gives one sym_warnings entry
(circuits.py prints it as a WARNING line); the label keeps the netlist value with its sign.
Run: python -m pytest toolbox\common\figkit\tests\test_symbols_polarity.py -q"""
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import circuits  # noqa: E402
import symbols  # noqa: E402

X0, Y0 = 500, 500


class Polarity(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def draw(self, value, **kw):
        cir = self.d / "v.cir"
        cir.write_text(f"VE N0 N1 {value}\nRF N0 N1 1k\n", encoding="utf-8")
        sh = symbols.Schematic(circuits.Netlist(cir), "t", 800, 800)
        sh.vsource("VE", X0, Y0, **kw)
        marks = {s: (x, y) for (x, y, s, size, anchor) in sh.texts if s in ("+", "-")}
        labels = [s for (x, y, s, size, anchor) in sh.texts if s not in ("+", "-")]
        return sh, marks, labels

    # y of each mark at R0: `+` at Y0 - 3 (upper, n+ pin side), `-` at Y0 + 13 (lower)
    UP, DOWN = (X0, Y0 - 3), (X0, Y0 + 13)

    def assertNormal(self, marks):
        self.assertEqual(marks, {"+": self.UP, "-": self.DOWN})

    def assertSwapped(self, marks):
        self.assertEqual(marks, {"-": self.UP, "+": self.DOWN})

    def test_negative_dc_values_swap(self):
        for v in ("-2.5", "-5", "-1m", "DC -3", "-100Meg"):
            sh, marks, labels = self.draw(v)
            self.assertSwapped(marks)
            self.assertEqual(sh.sym_warnings, [], v)

    def test_positive_and_zero_do_not_swap(self):
        for v in ("2.5", "5", "1m", "0", "DC 3", "+2"):
            sh, marks, _ = self.draw(v)
            self.assertNormal(marks)
            self.assertEqual(sh.sym_warnings, [], v)

    def test_waveforms_and_ac_do_not_swap_and_do_not_warn(self):
        for v in ("PWL(0 -1 2u -1 2.001u 1 12u 1)", "SIN(0 -1 1k)", "PULSE(-1 1 0 1n 1n 1u 2u)", "0 AC 1", "-1 AC 1"):
            sh, marks, _ = self.draw(v)
            self.assertNormal(marks)
            self.assertEqual(sh.sym_warnings, [], v)

    def test_non_numeric_value_does_not_swap_and_warns(self):
        for v in ("{VNEG}", "VNEG", "{-2*V1}"):
            sh, marks, _ = self.draw(v)
            self.assertNormal(marks)
            self.assertEqual(len(sh.sym_warnings), 1, v)
            self.assertIn("VE", sh.sym_warnings[0])
            self.assertIn("not a plain DC number", sh.sym_warnings[0])

    def test_forced_values(self):
        _, marks, _ = self.draw("2.5", swap_marks=True)
        self.assertSwapped(marks)
        sh, marks, _ = self.draw("-2.5", swap_marks=False)
        self.assertNormal(marks)
        self.assertEqual(sh.sym_warnings, [])

    def test_label_keeps_the_sign(self):
        _, _, labels = self.draw("-2.5")
        self.assertIn("DC -2.5 V", labels)
        _, _, labels = self.draw("-1m", note="-1 mV")
        self.assertIn("DC -1m V", labels)
        self.assertIn("-1 mV", labels)

    def test_pins_and_positions_do_not_move(self):
        a, _, _ = self.draw("2.5")
        b, _, _ = self.draw("-2.5")
        self.assertEqual(a.pin_xy, b.pin_xy)
        self.assertEqual(a.centers, b.centers)
        self.assertEqual(sorted((x, y) for (x, y, s, _z, _a) in a.texts if s in "+-"), sorted((x, y) for (x, y, s, _z, _a) in b.texts if s in "+-"))

    def test_flip_keeps_the_rule(self):
        _, marks, _ = self.draw("-2.5", flip=True)
        self.assertEqual(marks, {"-": (X0, Y0 + 3), "+": (X0, Y0 - 13)})     # R180: the characters swap, the flipped slots stay
        _, marks, _ = self.draw("2.5", flip=True)
        self.assertEqual(marks, {"+": (X0, Y0 + 3), "-": (X0, Y0 - 13)})

    def test_svg_has_the_two_characters_in_swapped_order(self):
        sh_p, _, _ = self.draw("2.5")
        sh_n, _, _ = self.draw("-2.5")
        pos = [s for s in sh_p.out if "<text" in s and (">+<" in s or ">-<" in s)]
        neg = [s for s in sh_n.out if "<text" in s and (">+<" in s or ">-<" in s)]
        self.assertEqual(len(pos), 2)
        self.assertEqual(len(neg), 2)
        self.assertEqual(pos[0].replace(">+<", ">-<"), neg[0])
        self.assertEqual(pos[1].replace(">-<", ">+<"), neg[1])


if __name__ == "__main__":
    unittest.main()

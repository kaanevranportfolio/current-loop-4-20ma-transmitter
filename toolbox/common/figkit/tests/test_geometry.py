"""Offline tests for the geometry checks of docs\\sim\\circuits.py (00_coordination/T047): horizontal / vertical lines only,
wire-to-pin connectivity, no wire through a symbol body, text overlap as WARNING; --check-only; MOSFET body joined to the source.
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
import symbols  # noqa: E402

FIX = HERE / "fixtures"
CIR, LAYOUT = FIX / "geo_tb.cir", FIX / "geo_tb_layout.py"
DATE = "2026-10-23"
WIRE_CGD_LP = "    sh.wire((\"C_GD\", 1), (\"M1\", 0), via=[(300, 100), (436, 100)])"
WIRE_GATE = "    sh.wire((\"V2\", 0), (\"M1\", 1), via=[(200, 240), (300, 240), (300, 300)])"


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = circuits.main([*map(str, args), "--date", DATE])
    return code, buf.getvalue()


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)
        cls.text = LAYOUT.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def variant(self, name, old, new, cir=CIR):
        """Run the fixture layout with one line replaced. -> (exit code, output, out dir)"""
        assert old in self.text, old
        p = self.d / f"{name}_layout.py"
        p.write_text(self.text.replace(old, new), encoding="utf-8")
        out = self.d / name
        code, txt = run(cir, "--layout", p, "--out", out)
        return code, txt, out

    def assertWrote_nothing(self, out):
        self.assertFalse((out / "circuit.svg").exists())
        self.assertFalse((out / "circuit.png").exists())

    # ---- positive
    def test_positive_fixture_passes_and_counts_the_checks(self):
        out = self.d / "pos"
        code, txt = run(CIR, "--layout", LAYOUT, "--out", out)
        self.assertEqual(code, 0, txt)
        self.assertIn("5 elements drawn once", txt)
        self.assertRegex(txt.splitlines()[-1], r"geometry checks: \d+ \(axis \d+, connectivity \d+, bodies \d+, texts \d+, pin axes \d+, text-lines \d+, title \d+\), \d+ warning")
        self.assertTrue((out / "circuit.svg").exists() and (out / "circuit.png").exists())

    def test_check_only_writes_nothing_and_needs_no_out(self):
        before = sorted(p.name for p in self.d.iterdir())
        code, txt = run(CIR, "--layout", LAYOUT, "--check-only")
        self.assertEqual(code, 0, txt)
        self.assertIn("check-only, nothing written", txt)
        self.assertIn("geometry checks:", txt.splitlines()[-1])
        self.assertEqual(before, sorted(p.name for p in self.d.iterdir()))

    def test_check_only_reports_the_error_with_exit_2(self):
        p = self.d / "co_diag_layout.py"
        p.write_text(self.text.replace(WIRE_CGD_LP, WIRE_CGD_LP.replace("via=[(300, 100), (436, 100)]", "via=[]")), encoding="utf-8")
        code, txt = run(CIR, "--layout", p, "--check-only")
        self.assertEqual(code, 2)
        self.assertIn("ERROR: GEOMETRY: diagonal wire of net LP", txt)

    # ---- (a) diagonal
    def test_diagonal_wire_is_an_error_and_writes_nothing(self):
        code, txt, out = self.variant("diag", WIRE_CGD_LP, WIRE_CGD_LP.replace("via=[(300, 100), (436, 100)]", "via=[]"))
        self.assertEqual(code, 2, txt)
        self.assertIn("ERROR: GEOMETRY: diagonal wire of net LP: (300,120) -> (436,240) (dx 136, dy 120)", txt)
        self.assertIn("FAILED: ", txt)
        self.assertWrote_nothing(out)

    def test_diagonal_leader_and_label_stub_are_errors(self):
        nl = circuits.Netlist(CIR)
        sh = symbols.Schematic(nl, "t", 800, 560)
        circuits.load_layout(LAYOUT)["fn"](sh, nl)
        sh.line(10, 10, 60, 40, circuits.RED, 1)                 # a hand-drawn diagonal leader
        sh.line(10, 100, 60, 130, circuits.GREY, 1.4, "4 3")     # a diagonal dashed label stub
        err, _, _ = sh.geometry()
        self.assertTrue(any("diagonal leader" in e and "(10,10) -> (60,40)" in e for e in err), err)
        self.assertTrue(any("diagonal label stub" in e for e in err), err)

    def test_probe_leaders_of_the_symbols_are_orthogonal(self):
        nl = circuits.Netlist(CIR)
        sh = symbols.Schematic(nl, "t", 800, 560)
        circuits.load_layout(LAYOUT)["fn"](sh, nl)
        self.assertEqual([e for e in sh.geometry()[0] if "leader" in e], [])
        red = [ln for ln in sh.lines if ln[4] == circuits.RED]
        self.assertTrue(red)
        for x1, y1, x2, y2, *_ in red:
            self.assertTrue(abs(x1 - x2) < 0.01 or abs(y1 - y2) < 0.01)

    # ---- (b) connectivity: the C_GD case
    def test_wire_through_the_pin_of_another_net_is_an_error(self):
        """C_GD pin 1 (LP) wired to the drain through the pin 0 point (net U1_OUT): label and wire contradict."""
        code, txt, out = self.variant("swap", WIRE_CGD_LP,
                                      "    sh.wire((\"C_GD\", 1), (\"M1\", 0), via=[(300, 200), (436, 200)])")
        self.assertEqual(code, 2, txt)
        self.assertIn("ERROR: GEOMETRY: C_GD pin 0 (1, net U1_OUT) at (300,200): touched by a wire of net LP (300,120) -> (300,200)", txt)
        self.assertWrote_nothing(out)

    def test_label_printed_at_a_pin_must_equal_the_netlist_net(self):
        code, txt, out = self.variant("label", WIRE_CGD_LP, WIRE_CGD_LP + "\n    sh.pin_label[(\"C_GD\", 0)] = \"LP\"")
        self.assertEqual(code, 2, txt)
        self.assertIn("ERROR: GEOMETRY: C_GD pin 0 (1, net U1_OUT) at (300,200): the label printed at the pin is LP, the netlist net is U1_OUT", txt)
        self.assertWrote_nothing(out)

    def test_wire_ending_on_no_pin_or_on_a_foreign_pin(self):
        nl = circuits.Netlist(CIR)
        sh = symbols.Schematic(nl, "t", 800, 560)
        circuits.load_layout(LAYOUT)["fn"](sh, nl)
        sh.segments.append(("LP", [(10, 10), (10, 50)]))               # starts and ends on nothing
        sh.segments.append(("LP", [(200, 340), (210, 340)]))           # starts on the ground pin of V2 (net 0)
        err, _, _ = sh.geometry()
        self.assertTrue(any("wire of net LP ends on no pin at (10,10)" in e for e in err), err)
        self.assertTrue(any("wire of net LP ends at (200,340) on V2 pin 1 (-, net 0), a pin of another net" in e for e in err), err)

    def test_wires_of_different_nets_must_not_overlap_or_touch(self):
        nl = circuits.Netlist(CIR)
        sh = symbols.Schematic(nl, "t", 800, 560)
        circuits.load_layout(LAYOUT)["fn"](sh, nl)
        sh.segments.append(("SRC", [(436, 120), (436, 200)]))          # on top of the C_GD / LP wire (436,100)-(436,240)
        sh.segments.append(("SRC", [(500, 220), (500, 300)]))          # starts on the V1 / LP wire (436..600, 220)
        err, _, _ = sh.geometry()
        self.assertTrue(any("wires of nets LP and SRC overlap" in e for e in err), err)
        self.assertTrue(any("wires of nets LP and SRC touch at (500,220)" in e for e in err), err)

    # ---- (c) bodies
    def test_wire_through_an_element_body_is_an_error(self):
        code, txt, out = self.variant("body", WIRE_GATE, WIRE_GATE.replace("via=[(200, 240), (300, 240), (300, 300)]", "via=[(200, 300)]"))
        self.assertEqual(code, 2, txt)
        self.assertIn("ERROR: GEOMETRY: wire of net U1_OUT (200,260) -> (200,300) passes through the body of V2", txt)
        self.assertWrote_nothing(out)

    def test_wire_along_the_edge_of_a_body_is_not_an_error(self):
        nl = circuits.Netlist(CIR)
        sh = symbols.Schematic(nl, "t", 800, 560)
        circuits.load_layout(LAYOUT)["fn"](sh, nl)
        self.assertEqual([e for e in sh.geometry()[0] if "passes through" in e], [])
        sh.segments.append(("U1_OUT", [(183, 280), (183, 320)]))       # runs along the left edge of the V2 circle's box
        self.assertEqual([e for e in sh.geometry()[0] if "V2" in e and "passes through" in e], [])

    # ---- (d) texts are a WARNING
    def test_overlapping_texts_warn_and_still_draw(self):
        out = self.d / "txt"
        p = self.d / "txt_layout.py"
        p.write_text(self.text + "    sh.text(100, 80, 'OVERLAP-ONE')\n    sh.text(104, 82, 'OVERLAP-TWO')\n", encoding="utf-8")
        code, txt = run(CIR, "--layout", p, "--out", out)
        self.assertEqual(code, 0, txt)
        self.assertIn("WARNING: text overlap: 'OVERLAP-ONE' at (100,80) and 'OVERLAP-TWO' at (104,82)", txt)
        self.assertTrue((out / "circuit.svg").exists())

    # ---- MOSFET body
    def test_body_tied_to_the_source_has_no_pin_to_route(self):
        nl = circuits.Netlist(CIR)
        sh = symbols.Schematic(nl, "t", 800, 560)
        sh.mosfet("M1", 400, 300)
        self.assertEqual(sh.pin_xy[("M1", 3)], sh.pin_xy[("M1", 2)])
        self.assertEqual(sh.find(("M1", 3)), sh.find(("M1", 2)))
        self.assertIn((400, 300, 436, 300, circuits.INK, False), sh.lines)     # body joined to the source inside the symbol
        self.assertIn((436, 300, 436, 324, circuits.INK, False), sh.lines)

    def test_body_on_its_own_net_keeps_a_pin_and_is_not_joined(self):
        cir = self.d / "geo_body.cir"
        cir.write_text(CIR.read_text(encoding="utf-8").replace("M1 LP U1_OUT SRC SRC NM", "M1 LP U1_OUT SRC BULK NM")
                       + "V3 BULK 0 0\n", encoding="utf-8")
        nl = circuits.Netlist(cir)
        sh = symbols.Schematic(nl, "t", 800, 560)
        sh.mosfet("M1", 400, 300)
        self.assertEqual(sh.pin_xy[("M1", 3)], (460, 300))
        self.assertNotEqual(sh.find(("M1", 3)), sh.find(("M1", 2)))
        self.assertNotIn((436, 300, 436, 324, circuits.INK, False), sh.lines)
        self.assertIn((400, 300, 460, 300, circuits.INK, False), sh.lines)
        self.assertEqual(sh.pin_label[("M1", 3)], "BULK")

    # ---- helpers
    def test_clip_inside_helper(self):
        box = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertIsNotNone(circuits.clip_inside((-5, 5), (15, 5), box, 1.0))
        self.assertIsNone(circuits.clip_inside((-5, 0), (15, 0), box, 1.0))     # along the edge
        self.assertIsNone(circuits.clip_inside((-5, 12), (15, 12), box, 1.0))   # outside
        tri = [(0, 0), (0, 10), (10, 5)]
        self.assertIsNone(circuits.clip_inside((8, 0), (8, 1), tri, 1.0))       # corner of the bounding box, outside the triangle


if __name__ == "__main__":
    unittest.main()

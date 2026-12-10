"""Entry tests of the symbol library of docs\\sim\\symbols.py (00_coordination/T048).
Every library symbol is placed at every allowed rotation, each pin is connected by an orthogonal wire leaving the pin on its
exit side, and the geometry checker of circuits.py passes (positive); a wire along the pin axis over the element's own lead and a
wire to the wrong pin must fail (negative, one pair per symbol). A symbol without a test is NOT TESTED and refused by the Sheet.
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
X0, Y0 = 500, 500
ROWS_PINS = circuits.parse_pin_rows((FIX / "FACTS_ic_pins.md").read_text(encoding="utf-8"))
ROWS_PLAIN = circuits.parse_pin_rows((FIX / "FACTS_ic_plain.md").read_text(encoding="utf-8"))
ROT_OF_EXIT = {(1, 0): 0, (0, 1): 90, (-1, 0): 180, (0, -1): 270}      # far resistor: pin 0 on the side facing the symbol

TWO = ("R", "C", "L", "D")
CASES = {   # kind -> list of (variant, rotations, node names, element line, model lines, place(sh, rot))
    "resistor": [("", (0, 90, 180, 270), ["N0", "N1"], "RE N0 N1 1k", [], lambda sh, r: sh.resistor("RE", X0, Y0, rot=r))],
    "capacitor": [("", (0, 90, 180, 270), ["N0", "N1"], "CE N0 N1 1p", [], lambda sh, r: sh.capacitor("CE", X0, Y0, rot=r))],
    "inductor": [("", (0, 90, 180, 270), ["N0", "N1"], "LE N0 N1 1u", [], lambda sh, r: sh.inductor("LE", X0, Y0, rot=r))],
    "diode": [("", (0, 90, 180, 270), ["N0", "N1"], "DE N0 N1 DM", [".model DM D"], lambda sh, r: sh.diode("DE", X0, Y0, rot=r))],
    "vsource": [("", (0, 180), ["N0", "N1"], "VE N0 N1 1", [], lambda sh, r: sh.vsource("VE", X0, Y0, flip=r == 180))],
    "isource": [("", (0, 180), ["N0", "N1"], "IE N0 N1 1", [], lambda sh, r: sh.isource("IE", X0, Y0, flip=r == 180))],
    "opamp": [("TI order", (0,), ["N0", "N1", "N2", "N3", "N4"], "XE N0 N1 N2 N3 N4 OPX", [],
               lambda sh, r: sh.opamp("XE", X0, Y0)),
              ("ST order", (0,), ["N0", "N1", "N2", "N3", "N4"], "XE N0 N1 N2 N3 N4 OPX", [],
               lambda sh, r: sh.opamp("XE", X0, Y0, roles=("INN", "INP", "OUT", "VCC", "VEE")))],
    "bjt": [("3 nodes", (0,), ["N0", "N1", "N2"], "QE N0 N1 N2 QM", [".model QM NPN"], lambda sh, r: sh.bjt("QE", X0, Y0)),
            ("4 nodes", (0,), ["N0", "N1", "N2", "N3"], "QE N0 N1 N2 N3 QM", [".model QM NPN"], lambda sh, r: sh.bjt("QE", X0, Y0))],
    "mosfet": [("body = source", (0,), ["N0", "N1", "N2", "N2"], "ME N0 N1 N2 N2 NM", [".model NM NMOS"],
                lambda sh, r: sh.mosfet("ME", X0, Y0)),
               ("body on its own net", (0,), ["N0", "N1", "N2", "N3"], "ME N0 N1 N2 N3 NM", [".model NM NMOS"],
                lambda sh, r: sh.mosfet("ME", X0, Y0))],
    "subckt": [("4 pins", (0,), ["N0", "N1", "N2", "N3"], "XE N0 N1 N2 N3 SUBX", [], lambda sh, r: sh.subckt("XE", X0, Y0))],
}


def _blk(part):
    def place(sh, rot):
        sh.pin_rows = ROWS_PINS
        sh.icblock("XE", X0, Y0, part=part)
    return place


def _ic_case(label, part, n):
    nets = [f"N{k}" for k in range(n)]
    return (label, (0,), nets, "XE " + " ".join(nets) + " BLK", [], _blk(part))


CASES["icblock"] = [_ic_case("TLV333 (5 pins, four sides)", "TLV333IDBVR", 5), _ic_case("MAX6070 (6 pins)", "MAX6070AAUT12+T", 6),
                    _ic_case("OPA187 (names unknown, by SPICE node)", "OPA187IDBVR", 5), _ic_case("LT6656 (6 pins, NC)", "LT6656AIS6-1.25#TRMPBF", 6),
                    _ic_case("FIX7 (odd, explicit sides)", "FIX7", 7), _ic_case("FIX8 (8 pins, explicit sides)", "FIX8", 8)]


class Lib(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = pathlib.Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ---- harness
    def sheet(self, kind, case, rot, wire=True, skip=()):
        """The symbol with one far resistor per net; the pins are wired straight out along their exit direction.
        -> (sheet, terminals of the symbol, element name)"""
        variant, rots, nets, line, models, place = case
        stem = f"{kind}_{rot}_{abs(hash(variant)) % 997}"
        uniq = list(dict.fromkeys(nets))
        text = "\n".join([line] + [f"RF{nets.index(n)} {n} 0 1k" for n in uniq] + models) + "\n"
        cir = self.d / f"{stem}.cir"
        cir.write_text(text, encoding="utf-8")
        nl = circuits.Netlist(cir)
        sh = symbols.Schematic(nl, "t", 1400, 1200)
        place(sh, rot)
        name = line.split()[0]
        terms = sorted(k for (n, k) in sh.pin_xy if n == name)
        done = {}
        for k in terms:
            net = nets[k]
            far = f"RF{nets.index(net)}"
            if net in done:                               # a tied terminal on the same point: nothing to wire
                self.assertEqual(sh.pin_xy[(name, k)], sh.pin_xy[(name, done[net])])
                continue
            done[net] = k
            (px, py), (ex, ey) = sh.pin_xy[(name, k)], sh.pin_exit[(name, k)]
            sh.resistor(far, px + ex * 100, py + ey * 100, rot=ROT_OF_EXIT[(ex, ey)])
            sh.byname((far, 1))
            if wire and k not in skip:
                sh.wire((name, k), (far, 0))
        return sh, terms, name

    def assertClean(self, sh, what):
        self.assertEqual(sh.finish(), [], what)
        err, _, _ = sh.geometry()
        self.assertEqual(err, [], what)

    def run_kind(self, kind):
        for case in CASES[kind]:
            variant, rots = case[0], case[1]
            self.assertEqual(tuple(rots), symbols.SYMBOLS[kind].rots, f"{kind}: allowed rotations differ from the table")
            for rot in rots:
                what = f"{kind} {variant} R{rot}"
                sh, terms, name = self.sheet(kind, case, rot)
                self.assertClean(sh, what)                                    # positive
                for k in terms:                                              # pin = origin + rotated offset (table), exit from the table
                    self.assertIn((name, k), sh.pin_exit, what)
                # negatives of the exit rule (T049): inward, along the symbol edge, a turn inside the stub
                for label, shape, msg in (
                        ("inward", lambda p, e, q: [p, (p[0] - e[0] * 10, p[1] - e[1] * 10), (p[0] - e[0] * 10 + q[0] * 20, p[1] - e[1] * 10 + q[1] * 20)], "INWARD"),
                        ("along the edge", lambda p, e, q: [p, (p[0] + q[0] * 20, p[1] + q[1] * 20), (p[0] + q[0] * 20 + e[0] * 30, p[1] + q[1] * 20 + e[1] * 30)], "ALONG the symbol edge"),
                        ("turn inside the stub", lambda p, e, q: [p, (p[0] + e[0] * 5, p[1] + e[1] * 5), (p[0] + e[0] * 5 + q[0] * 20, p[1] + e[1] * 5 + q[1] * 20)], "turns after 5 units")):
                    sh, terms, name = self.sheet(kind, case, rot, skip=(0,))
                    p0, e = sh.pin_xy[(name, 0)], sh.pin_exit[(name, 0)]
                    net = circuits.key(sh.nl.comps[name]["nodes"][0])
                    sh.segments.append((net, shape(p0, e, (-e[1], e[0]))))
                    err, _, _ = sh.geometry()
                    self.assertTrue(any(msg in e_ and f"{name} pin 0" in e_ for e_ in err), (what, label, err))
                # negative 2: a wire to the wrong pin (another net) is refused
                sh, terms, name = self.sheet(kind, case, rot, wire=False)
                nets = case[2]
                other = next(f"RF{i}" for i, n in enumerate(nets) if n != nets[0])
                with self.assertRaises(ValueError, msg=what):
                    sh.wire((name, 0), (other, 0))

    # ---- one test per library symbol (the names are the TESTED registry of symbols.py)
    def test_resistor(self):
        self.run_kind("resistor")

    def test_capacitor(self):
        self.run_kind("capacitor")

    def test_inductor(self):
        self.run_kind("inductor")

    def test_diode(self):
        self.run_kind("diode")

    def test_vsource(self):
        self.run_kind("vsource")

    def test_isource(self):
        self.run_kind("isource")

    def test_opamp(self):
        self.run_kind("opamp")

    def test_bjt(self):
        self.run_kind("bjt")

    def test_mosfet(self):
        self.run_kind("mosfet")

    def test_subckt(self):
        self.run_kind("subckt")

    def test_ground(self):
        """Ground glyph (points down): fine on a pin that exits down or sideways, an error on a pin that exits up."""
        cir = self.d / "gnd.cir"
        cir.write_text("VE N0 N1 1\nRF N0 N1 1k\n", encoding="utf-8")
        for rot, ok_pin in ((0, 1), (180, 0)):                         # the pin that exits down at that rotation
            nl = circuits.Netlist(cir)
            sh = symbols.Schematic(nl, "t", 800, 800)
            sh.vsource("VE", X0, Y0, flip=rot == 180)
            sh.ground(("VE", ok_pin))
            sh.resistor("RF", 700, 500, rot=0)
            self.assertEqual([e for e in sh.geometry()[0] if "ground symbol" in e], [], rot)
            nl = circuits.Netlist(cir)
            sh = symbols.Schematic(nl, "t", 800, 800)
            sh.vsource("VE", X0, Y0, flip=rot == 180)
            sh.ground(("VE", 1 - ok_pin))                              # the pin that exits up
            err = sh.geometry()[0]
            self.assertTrue(any("ground symbol on VE pin" in e and "exits up" in e for e in err), (rot, err))

    def test_icblock(self):
        self.run_kind("icblock")

    def rows_by_pos(self, part, rows=None):
        return {int(r[".SUBCKT node position"]): r for r in (rows or ROWS_PINS) if r["Part"] == part}

    def sides(self, part, n, rows=None):
        lay = symbols.ic_layout(n, self.rows_by_pos(part, rows), "t")
        return {q["l1"]: q["side"] for q in lay["pins"]}, lay

    def test_ic_block_sides_from_pin_names(self):
        s, lay = self.sides("TLV333IDBVR", 5, ROWS_PLAIN)             # plain FACTS format (no side column)
        self.assertEqual(s, {"3 +IN": "left", "4 –IN": "left", "5 V+": "top", "2 V–": "bottom", "1 OUT": "right"})
        self.assertEqual({q["side"] for q in lay["pins"]}, set(symbols.IC_SIDES))                     # all four sides used
        s, _ = self.sides("MAX6070AAUT12+T", 6, ROWS_PLAIN)
        self.assertEqual(s, {"1 FILTER": "left", "2 GND": "bottom", "3 EN": "left", "4 IN": "top", "5 OUTS": "right", "6 OUTF": "right"})
        _, lay = self.sides("OPA187IDBVR", 5, ROWS_PLAIN)              # datasheet names unknown: the SPICE node names decide
        self.assertEqual(sorted(q["side"] for q in lay["pins"]), ["bottom", "left", "left", "right", "top"])
        s, _ = self.sides("LT6656AIS6-1.25#TRMPBF", 6)
        self.assertEqual(s, {"1 GND*": "bottom", "2 GND": "bottom", "3 NC": "left", "4 VIN": "top", "5 NC": "left", "6 VOUT": "right"})

    def test_ic_block_explicit_side_column_and_note_token(self):
        s, lay = self.sides("FIX8", 8)
        self.assertEqual(s, {"1 L1": "left", "2 L2": "left", "3 L3": "left", "4 R1": "right", "5 R2": "right", "6 T1": "top",
                             "7 B1": "bottom", "8 B2": "bottom"})
        rows = [dict(r) for r in ROWS_PLAIN if r["Part"] == "TLV333IDBVR"]
        rows[0]["Note"] += " side=top"                                   # `side=` token in Note
        self.assertEqual(symbols.ic_side(rows[0]), "top")
        rows[1]["side"] = "diagonal"
        with self.assertRaises(ValueError):
            symbols.ic_side(rows[1])
        self.assertEqual(symbols.ic_default_side("?", "?"), "left")      # unknown names go left
        self.assertTrue(all("side" not in r for r in ROWS_PLAIN))        # plain header: no side key

    def test_ic_block_grid_and_stub(self):
        for part, n in (("TLV333IDBVR", 5), ("MAX6070AAUT12+T", 6), ("FIX7", 7), ("FIX8", 8)):
            lay = symbols.ic_layout(n, self.rows_by_pos(part), "t")
            self.assertEqual(lay["W"] % 10, 0)
            self.assertEqual(lay["H"] % 10, 0)
            for q in lay["pins"]:
                self.assertEqual((q["off"][0] % 10, q["off"][1] % 10), (0, 0), (part, q))
                self.assertGreaterEqual(symbols.IC_LEAD, circuits.STUB_MIN)
            by = {}
            for q in lay["pins"]:
                by.setdefault(q["side"], []).append(q)
            for sd, qs in by.items():                                      # pins of a side are at least one pitch apart, in node order
                axis = 1 if sd in ("left", "right") else 0
                pos = [q["off"][axis] for q in qs]
                self.assertEqual(pos, sorted(pos))
                pitch = symbols.IC_PITCH_LR if axis else symbols.IC_PITCH_TB
                self.assertTrue(all(b - a >= pitch for a, b in zip(pos, pos[1:])), (part, sd, pos))

    def ic_cli(self, wrong):
        lay = symbols.ic_layout(5, self.rows_by_pos("TLV333IDBVR"), "XE = TLV333IDBVR", "DS D01 p.3")
        lines = ["def layout(sh, nl):", "    sh.icblock('XE', 500, 500, part='TLV333IDBVR')"]
        for q in lay["pins"]:
            k = q["k"]
            px, py = 500 + q["off"][0], 500 + q["off"][1]
            ex, ey = symbols.EXITS[q["exit"]]
            if wrong and q["side"] == "top":
                ex, ey = 1, 0                                              # the wire runs along the top edge
            lines += [f"    sh.resistor('RF{k}', {px + ex * 100}, {py + ey * 100}, rot={ROT_OF_EXIT[(ex, ey)]})",
                      f"    sh.byname(('RF{k}', 1))", f"    sh.wire(('XE', {k}), ('RF{k}', 0))"]
        tag = "wrong" if wrong else "right"
        nl = chr(10)
        (self.d / f"ic_{tag}.cir").write_text("XE N0 N1 N2 N3 N4 BLK" + nl + "".join(f"RF{k} N{k} 0 1k" + nl for k in range(5)), encoding="utf-8")
        (self.d / f"ic_{tag}.py").write_text(nl.join(lines) + nl, encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = circuits.main([str(self.d / f"ic_{tag}.cir"), "--layout", str(self.d / f"ic_{tag}.py"), "--pin-map",
                                  str(FIX / "FACTS_ic_pins.md"), "--part", "XE=TLV333IDBVR", "--check-only", "--no-check-report"])
        return code, buf.getvalue()

    def test_ic_block_through_the_command_line_and_a_wrong_layout(self):
        code, out = self.ic_cli(False)
        self.assertEqual(code, 0, out)
        code, out = self.ic_cli(True)
        self.assertEqual(code, 2, out)
        self.assertIn("ERROR: GEOMETRY: wire of net N2 leaves XE pin 2 (3, net N2) (exit up)", out)
        self.assertIn("ALONG the symbol edge", out)

    # ---- table, rotation, registry, refusal, index
    def test_rotation_formulas_against_a_table(self):
        table = {0: (3, 5), 90: (-5, 3), 180: (-3, -5), 270: (5, -3)}      # KH-047: R90 (-py, px), R180 (-px, -py), R270 (py, -px)
        for rot, want in table.items():
            self.assertEqual(symbols.rotate((3, 5), rot), want)
        with self.assertRaises(ValueError):
            symbols.rotate((1, 1), 45)
        # two-terminal pin 0 at each rotation: R0 left, R90 top, R180 right, R270 bottom
        want = {0: (-40, 0), 90: (0, -40), 180: (40, 0), 270: (0, 40)}
        for rot, w in want.items():
            self.assertEqual(symbols.rotate(symbols.SYMBOLS["resistor"].pins[0][1], rot), w)
        for exit_name, vec in symbols.EXITS.items():                      # exits rotate with the symbol
            self.assertEqual(symbols.rotate(vec, 90), (-vec[1], vec[0]))

    def test_glyph_leads_end_on_the_table_pins(self):
        for kind, cases in CASES.items():
            for case in cases:
                sh, terms, name = self.sheet(kind, case, case[1][0], wire=False)
                ends = {(round(a, 6), round(b, 6)) for x1, y1, x2, y2, col, dash in sh.lines if col == circuits.INK and not dash
                        for a, b in ((x1, y1), (x2, y2))}
                for k in terms:
                    x, y = sh.pin_xy[(name, k)]
                    self.assertIn((round(x, 6), round(y, 6)), ends, f"{kind} {case[0]} terminal {k}: no glyph lead ends on the table pin")

    def test_symbol_without_a_test_is_refused(self):
        saved = symbols.TESTED.pop("resistor")
        try:
            cir = self.d / "ref.cir"
            cir.write_text("R1 a b 1k\nR2 a b 1k\n", encoding="utf-8")
            sh = symbols.Schematic(circuits.Netlist(cir), "t", 400, 400)
            with self.assertRaisesRegex(ValueError, "resistor is NOT TESTED"):
                sh.resistor("R1", 100, 100)
        finally:
            symbols.TESTED["resistor"] = saved

    def test_registry_names_existing_tests_and_the_index_is_current(self):
        for kind, ref in symbols.TESTED.items():
            path, test = ref.split("::")
            self.assertEqual(path, "tests/test_symbols.py")
            self.assertTrue(callable(getattr(Lib, test, None)), f"{kind}: {ref} does not exist")
        self.assertTrue(callable(getattr(Lib, "test_ground")))
        index = (HERE.parent / "SYMBOLS_INDEX.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(index, symbols.index_markdown(), "SYMBOLS_INDEX.md is stale: python docs\\sim\\symbols.py --index")
        self.assertEqual(set(CASES), set(symbols.SYMBOLS))

    def test_exit_rule_accepts_outward_normal_starts(self):
        cir = self.d / "pa.cir"
        cir.write_text("R1 a b 1k\nR2 a b 1k\n", encoding="utf-8")
        sh = symbols.Schematic(circuits.Netlist(cir), "t", 600, 600)
        sh.resistor("R1", 100, 100)                                    # pin 0 (60,100) exits left, pin 1 (140,100) exits right
        sh.resistor("R2", 100, 300)
        sh.wire(("R1", 0), ("R2", 0), via=[(20, 100), (20, 300)])      # outward 40, turn after the stub, arrives from the left
        sh.wire(("R1", 1), ("R2", 1), via=[(180, 100), (180, 300)])
        self.assertEqual([e for e in sh.geometry()[0] if "leaves" in e or "passes through" in e], [])

    def test_wire_passing_through_a_pin_is_an_error(self):
        cir = self.d / "pt.cir"
        cir.write_text("R1 a b 1k\nR2 a b 1k\nR3 a b 1k\n", encoding="utf-8")
        sh = symbols.Schematic(circuits.Netlist(cir), "t", 600, 600)
        sh.resistor("R1", 100, 100)
        sh.resistor("R2", 300, 100)
        sh.resistor("R3", 500, 100)
        sh.wire(("R1", 1), ("R3", 1), via=[])
        err = sh.geometry()[0]
        self.assertTrue(any("passes through R2 pin" in e for e in err), err)


if __name__ == "__main__":
    unittest.main()

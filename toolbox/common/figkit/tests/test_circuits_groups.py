"""Offline tests for the pin groups of the PINMAP Note cell (T-052): pin_map.group_of, circuits.port_plan / fold_ground_resistors and a
hand-layout figure of a SYNTHETIC IC (AGND + DGND + GND_1 + one dummy pin). The real LM317 figure is not regenerated.
Run: python -m pytest toolbox\\common\\figkit\\tests\\test_circuits_groups.py"""
import builtins
import contextlib
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import circuits  # noqa: E402
import pin_map  # noqa: E402

DATE = "2026-11-01"
PORTS = "VIN OUT AGND DGND GND_1 DUM".split()
MODEL = ".subckt GRP " + " ".join(PORTS) + "\nR1 VIN OUT 1k\nR2 AGND 0 1k\nR3 DGND 0 1k\nR4 GND_1 0 1k\n.ends GRP\n"
CLASSES = ("BAĞLI", "BAĞLI", "BAĞLI", "BAĞLI", "BAĞLI", "KULLANILMIYOR")
NOTES = ["side=left", "", "grp=gnd-r side=bottom", "grp=gnd-r side=bottom", "grp=gnd side=bottom", "grp=dummy"]
CIR = ".include m.lib\nV1 vin 0 5\nXU1 vin out agnd dgnd 0 dum GRP\nRa agnd 0 1m\nRd dgnd 0 1m\nRl out 0 1k\n.end\n"
HEAD = ("| Part | Doc (D<nn>) | Page | Pkg pin no | Datasheet pin name | Model file | .SUBCKT node position | SPICE node name | Label | Note |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n")
LAYOUT = '''TITLE = "grp synthetic"
WIDTH, HEIGHT = 900, 520


def layout(sh, nl):
    import builtins
    builtins.LAST_SH = sh
    sh.icblock("XU1", 300, 100, part="GRP")
    (ix, iy), (ox, oy) = sh.pin_xy[("XU1", 0)], sh.pin_xy[("XU1", 1)]
    sh.vsource("V1", 120, 300, note="Vin")
    sh.resistor("Rl", 700, 300, vertical=True)
    rx = sh.pin_xy[("Rl", 0)][0]
    sh.wire(("V1", 0), ("XU1", 0), via=[(120, iy)])
    sh.wire(("Rl", 0), ("XU1", 1), via=[(rx, oy)])
    GROUND_CALLS
    sh.ground(("V1", 1))
    sh.ground(("Rl", 1))
'''


def report_md(sha):
    ports = [dict(name=n, position=i + 1, cls=c, lines=[]) for i, (n, c) in enumerate(zip(PORTS, CLASSES))]
    data = dict(tool="test", model_sha256=sha, subckt="GRP", ports=ports)
    return "# report\n<!-- CHECK_SPICE_JSON_BEGIN -->\n```json\n" + json.dumps(data) + "\n```\n<!-- CHECK_SPICE_JSON_END -->\n"


def pinmap_md(notes=NOTES):
    rows = "".join(f"| GRP | D01 | 3 | {i} | {n} | m.lib | {i} | {n} | [R] | {notes[i - 1]} |\n" for i, n in enumerate(PORTS, 1))
    return "# T\n\n## Pin eşleme\n" + HEAD + rows + "\n## Ayrıntı\n"


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = circuits.main([*map(str, args), "--date", DATE])
    return code, buf.getvalue()


class GroupOf(unittest.TestCase):
    def test_marks(self):
        g = pin_map.group_of
        self.assertEqual(g(""), "")
        self.assertEqual(g("analog return, side=bottom"), "")                 # no mark = normal pin
        self.assertEqual(g("grp=gnd"), "gnd")
        self.assertEqual(g("x grp=gnd-r side=bottom draw=no"), "gnd-r")
        self.assertEqual(g("grp=dummy"), "dummy")
        self.assertEqual(g("grp=iso"), "iso")
        self.assertEqual(g("grp=iso:sec"), "iso:sec")

    def test_bad_marks_are_errors(self):
        for bad in ("grp=ground", "grp=gnd:x", "grp=gnd grp=iso", "grp=", "grp=GND"):
            if bad == "grp=":
                self.assertEqual(pin_map.group_of(bad), "")                    # not a mark at all
                continue
            with self.assertRaises(ValueError, msg=bad):
                pin_map.group_of(bad)

    def test_word_boundary(self):
        self.assertEqual(pin_map.group_of("subgrp=gnd"), "")                  # only a standalone grp= token counts


class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "m.lib").write_text(MODEL, encoding="utf-8")
        sha = hashlib.sha256((self.d / "m.lib").read_bytes()).hexdigest()
        (self.d / "m.check.md").write_text(report_md(sha), encoding="utf-8")
        (self.d / "tb.cir").write_text(CIR, encoding="utf-8")
        (self.d / "pm.md").write_text(pinmap_md(), encoding="utf-8")
        self.layout(" " * 4 + 'sh.ground_group("XU1")')

    def tearDown(self):
        self.tmp.cleanup()
        if hasattr(builtins, "LAST_SH"):
            del builtins.LAST_SH

    def layout(self, calls):
        (self.d / "layout.py").write_text(LAYOUT.replace("    GROUND_CALLS", calls), encoding="utf-8")

    def nl(self):
        return circuits.Netlist(self.d / "tb.cir")

    def go(self):
        return run(self.d / "tb.cir", "--layout", self.d / "layout.py", "--pin-map", self.d / "pm.md", "--part", "XU1=GRP", "--out", self.d / "o")

    def svg(self):
        return (self.d / "o" / "circuit.svg").read_text(encoding="utf-8")


class Plan(Setup):
    def test_plan_carries_group_and_dummy_is_not_drawn(self):
        nl = self.nl()
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        rows = pin_map.parse_pin_map((self.d / "pm.md").read_text(encoding="utf-8"))
        pl = circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)
        self.assertEqual([pl[i]["group"] for i in range(6)], ["", "", "gnd-r", "gnd-r", "gnd", "dummy"])
        self.assertEqual([pl[i]["draw"] for i in range(6)], [True] * 5 + [False])
        self.assertEqual(pl[5]["reason"], "dummy")                              # no draw=no: no "Çizilmedi" legend reason

    def test_draw_no_keeps_its_reason_when_dummy_too(self):
        nl = self.nl()
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        notes = NOTES[:5] + ["grp=dummy draw=no"]
        rows = pin_map.parse_pin_map(pinmap_md(notes))
        pl = circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)
        self.assertEqual((pl[5]["draw"], pl[5]["reason"]), (False, "pinmap"))

    def test_dummy_alone_on_its_net_or_tied_is_never_drawn(self):
        (self.d / "tb.cir").write_text(CIR.replace("out agnd dgnd 0 dum", "out agnd dgnd 0 out"), encoding="utf-8")
        nl = self.nl()
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        rows = pin_map.parse_pin_map((self.d / "pm.md").read_text(encoding="utf-8"))
        self.assertFalse(circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)[5]["draw"])   # tied to `out`, the mark still wins

    def test_fold_only_resistors_to_ground_on_a_net_with_nothing_else(self):
        nl = self.nl()
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        rows = pin_map.parse_pin_map((self.d / "pm.md").read_text(encoding="utf-8"))
        pl = circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)
        self.assertEqual(circuits.fold_ground_resistors(nl, "XU1", pl), ({"Ra", "Rd"}, {"AGND", "DGND"}))
        (self.d / "tb.cir").write_text(CIR.replace(".end\n", "Cx agnd q 1u\n.end\n"), encoding="utf-8")   # a second element on agnd
        nl = self.nl()
        pl = circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)
        self.assertEqual(circuits.fold_ground_resistors(nl, "XU1", pl), ({"Rd"}, {"DGND"}))

    def test_resistor_to_a_non_ground_net_is_not_folded(self):
        (self.d / "tb.cir").write_text(CIR.replace("Ra agnd 0 1m", "Ra agnd vin 1m"), encoding="utf-8")
        nl = self.nl()
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        rows = pin_map.parse_pin_map((self.d / "pm.md").read_text(encoding="utf-8"))
        pl = circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)
        self.assertEqual(circuits.fold_ground_resistors(nl, "XU1", pl), ({"Rd"}, {"DGND"}))


class Figure(Setup):
    def test_one_ground_symbol_for_the_ground_group_and_no_dummy(self):
        code, out = self.go()
        self.assertEqual(code, 0, out)
        sh = builtins.LAST_SH
        self.assertEqual([a for a in sh.ground_at if a[0] == "XU1"], [("XU1", 2)])      # one symbol, hanging on the leftmost ground pin
        self.assertEqual(len(sh.ground_at), 3)                                          # + V1 and Rl
        self.assertEqual(sh.folded, {"Ra", "Rd"})
        self.assertEqual(sh.omitted, {("XU1", 5)})
        svg = self.svg()
        self.assertNotIn("SP 6 DUM", svg)                                               # the dummy pin is not drawn
        for pin in ("SP 3 AGND", "SP 4 DGND", "SP 5 GND_1"):
            self.assertIn(pin, svg)                                                      # the ground pins are on the block
        self.assertIn("UNMAPPED TERMINALS: 0", svg)

    def test_nothing_is_written_about_the_convention_resistors_or_the_dummy(self):
        self.go()
        svg = self.svg()
        for text in (">Ra ", ">Rd ", "mΩ", "direnç", "Çizilmedi", "Modelde kullanılmıyor"):
            self.assertNotIn(text, svg)
        self.assertIn(">Rl 1k ohm<", svg)

    def test_ground_group_pins_are_joined_by_wires_of_the_ground_net(self):
        self.go()
        sh = builtins.LAST_SH
        roots = {sh.find(("XU1", k)) for k in (2, 3, 4)}
        self.assertEqual(len(roots), 1)
        self.assertEqual({net for net, _ in sh.segments if net == circuits.GROUND}, {circuits.GROUND})

    def test_individually_grounded_pins_still_draw_but_resistors_must_then_be_drawn_or_folded(self):
        """The folded resistors are not required in the drawing, whatever way the ground pins are drawn."""
        self.layout("\n".join(" " * 4 + f'sh.ground(("XU1", {k}))' for k in (2, 3, 4)))
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(len([a for a in builtins.LAST_SH.ground_at if a[0] == "XU1"]), 3)

    def test_ground_group_without_marks_is_a_layout_error(self):
        (self.d / "pm.md").write_text(pinmap_md([""] * 6), encoding="utf-8")
        code, out = self.go()
        self.assertNotEqual(code, 0)
        self.assertFalse((self.d / "o" / "circuit.svg").exists())

    def test_without_the_group_support_the_resistors_would_be_missing(self):
        """No marks, ground pins drawn one by one: Ra and Rd are netlist elements nobody drew -> violation (the fold is the marks' effect)."""
        (self.d / "pm.md").write_text(pinmap_md([""] * 6), encoding="utf-8")
        self.layout("\n".join(" " * 4 + f'sh.ground(("XU1", {k}))' for k in (2, 3, 4)))
        code, out = self.go()
        self.assertNotEqual(code, 0)
        self.assertIn("not drawn", out)


if __name__ == "__main__":
    unittest.main()

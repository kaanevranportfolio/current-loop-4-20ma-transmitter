"""Offline tests of T-066: the ground symbol of a gnd / gnd-r pin follows the NETLIST (net 0), not the `grp=` mark. SYNTHETIC IC and
netlists (the GRP model of test_circuits_groups), no real model or project data.
Run: python -m pytest toolbox\\common\\figkit\\tests\\test_circuits_ground_netlist.py"""
import builtins
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import circuits  # noqa: E402
import pin_map  # noqa: E402
import test_circuits_groups as G  # noqa: E402

WARN = "toprak sembolü çizilmedi"
# GND_1 (pin 5, grp=gnd) on net x; Rx x-0 hangs below the IC and is drawn with its own ground
ON_X = G.CIR.replace("agnd dgnd 0 dum", "agnd dgnd x dum").replace(".end", "Rx x 0 1k\n.end")
FLOATING = G.CIR.replace("agnd dgnd 0 dum", "agnd dgnd fl dum")
LAYOUT_X = '''px = sh.pin_xy[("XU1", 4)][0] + 80
    py = sh.pin_xy[("XU1", 4)][1] + 60
    sh.resistor("Rx", px, 420, vertical=True)
    sh.wire(("Rx", 0), ("XU1", 4), via=[(px, py), (sh.pin_xy[("XU1", 4)][0], py)])
    sh.ground(("Rx", 1))
    sh.ground_group("XU1")'''


class Fig(G.Setup):
    def cir(self, text, calls='sh.ground_group("XU1")', notes=G.NOTES):
        (self.d / "tb.cir").write_text(text, encoding="utf-8")
        (self.d / "pm.md").write_text(G.pinmap_md(notes), encoding="utf-8")
        self.layout(" " * 4 + calls)

    def warns(self, out):
        return [ln for ln in out.splitlines() if WARN in ln]

    def test_a_pin_on_zero_gets_the_symbol_and_no_warning(self):
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.warns(out), [])
        sh = builtins.LAST_SH
        self.assertEqual(sh.no_ground, set())
        self.assertEqual([a for a in sh.ground_at if a[0] == "XU1"], [("XU1", 2)])

    def test_b_gnd_r_with_the_convention_resistor_folds_it(self):
        code, out = self.go()
        sh = builtins.LAST_SH
        self.assertEqual(sh.folded, {"Ra", "Rd"})
        self.assertNotIn(">Ra ", self.svg())
        self.assertEqual(self.warns(out), [])

    def test_c_pin_on_another_net_has_no_symbol_a_wire_and_one_warning(self):
        self.cir(ON_X, LAYOUT_X)
        code, out = self.go()
        self.assertEqual(code, 0, out)
        sh = builtins.LAST_SH
        self.assertEqual(sh.no_ground, {("XU1", 4)})
        self.assertNotIn(("XU1", 4), sh.ground_at)
        self.assertEqual([a for a in sh.ground_at if a[0] == "XU1"], [("XU1", 2)])      # the other two pins keep the one symbol
        self.assertEqual(self.warns(out), ["WARNING: XU1 pin GND_1 (grp=gnd): netlist'te net x, 0 değil; " + WARN])
        self.assertTrue(any(n == "X" for n, _ in sh.segments))                           # the real connection is drawn (wire to Rx)
        self.assertIn("to net x", self.svg())                                            # and the pin shows its net name

    def test_c2_all_group_pins_on_other_nets_means_no_symbol_at_all(self):
        cir = ON_X.replace("agnd dgnd x", "x x x").replace("Ra agnd 0 1m\nRd dgnd 0 1m\n", "")
        self.cir(cir, LAYOUT_X)
        (self.d / "pm.md").write_text(G.pinmap_md(["side=left", "", "grp=gnd side=bottom", "grp=gnd side=bottom", "grp=gnd side=bottom", "grp=dummy"]),
                                      encoding="utf-8")
        code, out = self.go()
        self.assertEqual(len(self.warns(out)), 3, out)
        self.assertEqual([a for a in builtins.LAST_SH.ground_at if a[0] == "XU1"], [])

    def test_d_floating_pin_has_no_symbol_and_one_warning(self):
        self.cir(FLOATING)
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.warns(out), ["WARNING: XU1 pin GND_1 (grp=gnd): netlist'te hiçbir elemana bağlı değil (boşta), net fl; " + WARN])
        sh = builtins.LAST_SH
        self.assertEqual(sh.floating, {("XU1", 4)})
        self.assertNotIn(("XU1", 4), sh.ground_at)

    def test_warning_gives_no_advice(self):
        self.cir(FLOATING)
        _, out = self.go()
        for text in ("0 yap", "bağlayın", "olmalı", "should", "must"):
            self.assertNotIn(text, "\n".join(self.warns(out)))

    def test_explicit_symbol_on_a_pin_that_is_not_on_zero_is_a_violation(self):
        self.cir(ON_X, LAYOUT_X.replace('sh.ground_group("XU1")', 'sh.ground(("XU1", 4))'))
        code, out = self.go()
        self.assertEqual(code, 1, out)
        self.assertIn("ground symbol on a ground-group pin whose netlist net is not 0", out)


class Status(G.Setup):
    def plan(self, cir=None, notes=G.NOTES):
        if cir:
            (self.d / "tb.cir").write_text(cir, encoding="utf-8")
        nl = self.nl()
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        rows = pin_map.parse_pin_map(G.pinmap_md(notes))
        pl = circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep, rows)
        return nl, pl, circuits.fold_ground_resistors(nl, "XU1", pl)[1]

    def test_status_per_pin(self):
        nl, pl, nets = self.plan()
        self.assertEqual(circuits.ground_pin_status(nl, "XU1", pl, nets), {2: "ok", 3: "ok", 4: "ok"})
        nl, pl, nets = self.plan(ON_X)
        self.assertEqual(circuits.ground_pin_status(nl, "XU1", pl, nets)[4], "net")
        nl, pl, nets = self.plan(FLOATING)
        self.assertEqual(circuits.ground_pin_status(nl, "XU1", pl, nets)[4], "floating")

    def test_gnd_r_pin_whose_resistor_goes_elsewhere_is_not_ok(self):
        nl, pl, nets = self.plan(G.CIR.replace("Ra agnd 0 1m", "Ra agnd vin 1m"))
        self.assertEqual(circuits.ground_pin_status(nl, "XU1", pl, nets)[2], "net")

    def test_gnd_pin_behind_a_resistor_is_not_ok(self):
        """grp=gnd (not gnd-r) promises nothing about a 1 mOhm resistor: the netlist net is agnd, not 0."""
        notes = list(G.NOTES)
        notes[2] = "grp=gnd side=bottom"
        nl, pl, nets = self.plan(notes=notes)
        self.assertEqual(circuits.ground_pin_status(nl, "XU1", pl, nets)[2], "net")

    def test_iso_and_dummy_are_not_touched(self):
        notes = list(G.NOTES)
        notes[3], notes[5] = "grp=iso side=bottom", "grp=dummy"
        nl, pl, nets = self.plan(G.CIR.replace("agnd dgnd 0 dum", "agnd dgnd 0 q"), notes)
        st = circuits.ground_pin_status(nl, "XU1", pl, nets)
        self.assertEqual(sorted(st), [2, 4])                                            # no entry for iso (3) or dummy (5)


if __name__ == "__main__":
    unittest.main()

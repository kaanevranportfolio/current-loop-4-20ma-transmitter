"""Offline tests for the check-spice report rule of circuits.py (T-044).
Synthetic model + report for the unit cases; the real LM317 files of this project for the end-to-end cases (skipped when absent).
Run: python -m pytest toolbox\\common\\figkit\\tests\\test_circuits_report.py"""
import contextlib
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import circuits  # noqa: E402

ROOT = HERE.parents[3]
REAL = dict(cir=ROOT / "sim" / "lm317_basic.cir", lib=ROOT / "docs" / "sim" / "models" / "LM317_TRANS.LIB",
            rep=ROOT / "docs" / "sim" / "models" / "LM317_TRANS.check.md", pin=ROOT / "docs" / "PINMAP.md",
            lay=ROOT / "docs" / "sim" / "lm317_basic" / "circuit_layout.py")
DATE = "2026-10-30"

MODEL = ".subckt DEMO A B C D\nR1 A C 1k\nE1 X 0 VALUE {V(B)}\n.ends DEMO\n"


def report_md(sha, subckt="DEMO", classes=("BAĞLI", "YALNIZ-OKUNUR", "BAĞLI", "KULLANILMIYOR")):
    ports = [dict(name=n, position=i + 1, cls=c, lines=[]) for i, (n, c) in enumerate(zip("ABCD", classes))]
    data = dict(tool="test", model_sha256=sha, subckt=subckt, ports=ports)
    return "# report\n<!-- CHECK_SPICE_JSON_BEGIN -->\n```json\n" + json.dumps(data) + "\n```\n<!-- CHECK_SPICE_JSON_END -->\n"


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = circuits.main([*map(str, args), "--date", DATE])
    return code, buf.getvalue()


class Unit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "m.lib").write_text(MODEL, encoding="utf-8")
        self.sha = hashlib.sha256((self.d / "m.lib").read_bytes()).hexdigest()

    def tearDown(self):
        self.tmp.cleanup()

    def nl(self, d_net):
        (self.d / "tb.cir").write_text(f".include m.lib\nV1 a 0 1\nXU1 a b c {d_net} DEMO\nRl c 0 1k\nRb b 0 1k\n.end\n", encoding="utf-8")
        return circuits.Netlist(self.d / "tb.cir")

    def write_report(self, **kw):
        (self.d / "m.check.md").write_text(report_md(kw.pop("sha", self.sha), **kw), encoding="utf-8")

    def plan(self, d_net):
        nl = self.nl(d_net)
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        return circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep)

    def test_unused_port_alone_on_its_net_is_omitted(self):
        self.write_report()
        pl = self.plan("d_open")
        self.assertEqual([pl[i]["draw"] for i in range(4)], [True, True, True, False])
        self.assertTrue(pl[3]["unused"] and not pl[3]["connected"])

    def test_unused_port_with_another_element_on_its_net_is_drawn(self):
        self.write_report()
        pl = self.plan("c")                      # same net as C, which Rl loads
        self.assertTrue(pl[3]["unused"] and pl[3]["connected"] and pl[3]["draw"])

    def test_unused_port_on_ground_is_drawn(self):
        self.write_report()
        self.assertTrue(self.plan("0")[3]["draw"])

    def test_unused_port_tied_only_to_another_port_of_the_instance_is_omitted(self):
        self.write_report()
        (self.d / "tb.cir").write_text(".include m.lib\nXU1 a b c c DEMO\n.end\n", encoding="utf-8")
        nl = circuits.Netlist(self.d / "tb.cir")
        rep = circuits.load_report(nl, "XU1", nl.comps["XU1"])
        self.assertFalse(circuits.port_plan(nl, "XU1", nl.comps["XU1"], rep)[3]["draw"])

    def test_read_only_port_is_drawn(self):
        self.write_report()
        self.assertTrue(self.plan("d_open")[1]["draw"])

    def test_report_missing_is_an_error(self):
        nl = self.nl("d_open")
        with self.assertRaisesRegex(circuits.ReportError, "is missing"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])

    def test_sha_mismatch_is_an_error(self):
        self.write_report(sha="0" * 64)
        nl = self.nl("d_open")
        with self.assertRaisesRegex(circuits.ReportError, "SHA-256 differs"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])

    def test_model_edited_after_the_report_is_an_error(self):
        self.write_report()
        (self.d / "m.lib").write_text(MODEL + "* edited\n", encoding="utf-8")
        nl = self.nl("d_open")
        with self.assertRaisesRegex(circuits.ReportError, "SHA-256 differs"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])

    def test_report_for_another_subckt_is_an_error(self):
        self.write_report(subckt="OTHER")
        nl = self.nl("d_open")
        with self.assertRaisesRegex(circuits.ReportError, "report is for .subckt OTHER"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])

    def test_no_model_defines_the_subckt_is_an_error(self):
        (self.d / "tb.cir").write_text(".include m.lib\nXU1 a b c d NOSUCH\n.end\n", encoding="utf-8")
        nl = circuits.Netlist(self.d / "tb.cir")
        with self.assertRaisesRegex(circuits.ReportError, "no included model file defines"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])

    def test_port_count_mismatch_is_an_error(self):
        self.write_report()
        (self.d / "tb.cir").write_text(".include m.lib\nXU1 a b c DEMO\n.end\n", encoding="utf-8")
        nl = circuits.Netlist(self.d / "tb.cir")
        with self.assertRaisesRegex(circuits.ReportError, "4 ports, instance XU1 has 3 nodes"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])

    def test_unreadable_json_is_an_error(self):
        (self.d / "m.check.md").write_text("<!-- CHECK_SPICE_JSON_BEGIN -->\n{not json\n<!-- CHECK_SPICE_JSON_END -->\n", encoding="utf-8")
        nl = self.nl("d_open")
        with self.assertRaisesRegex(circuits.ReportError, "unreadable"):
            circuits.load_report(nl, "XU1", nl.comps["XU1"])


@unittest.skipUnless(all(p.exists() for p in REAL.values()), "LM317 project files not present")
class Lm317(unittest.TestCase):
    """The real lm317_basic testbench, model, report, pin map and layout copied into a temp project tree."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "sim").mkdir()
        (self.d / "docs" / "sim" / "models").mkdir(parents=True)
        shutil.copy(REAL["cir"], self.d / "sim" / "tb.cir")
        shutil.copy(REAL["lib"], self.d / "docs" / "sim" / "models")
        shutil.copy(REAL["rep"], self.d / "docs" / "sim" / "models")
        shutil.copy(REAL["pin"], self.d / "docs")
        shutil.copy(REAL["lay"], self.d / "layout_real.py")
        # the layout of the report rule only (OUT_1 drawn): the real layout minus the draw=no edits
        lay = (self.d / "layout_real.py").read_text(encoding="utf-8")
        for a, b in (('(ox, oy) = sh.pin_xy[("XU1", 2)]', '(ox, oy), (px, py) = sh.pin_xy[("XU1", 2)], sh.pin_xy[("XU1", 3)]'),
                     ('    sh.wire(("D1", 0), ("XU1", 2)', '    sh.wire(("XU1", 2), ("XU1", 3), via=[(RAIL, oy), (RAIL, py)])\n    sh.wire(("D1", 0), ("XU1", 2)'),
                     ('sh.wire(("R1", 0), ("XU1", 2), via=[(RAIL, 340), (RAIL, oy)])', 'sh.wire(("R1", 0), ("XU1", 3), via=[(RAIL, 340), (RAIL, py)])')):
            self.assertIn(a, lay)
            lay = lay.replace(a, b)
        (self.d / "layout.py").write_text(lay, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, cir="tb.cir", layout="layout.py", out="o", *extra, pinmap="PINMAP.md"):
        return run(self.d / "sim" / cir, "--layout", self.d / layout, "--pin-map", self.d / "docs" / pinmap,
                   "--part", "XU1=LM317", "--out", self.d / out, *extra)

    def plain_pinmap(self):
        """The PINMAP without the `draw=no` decision (only the check-spice report rule decides)."""
        t = (self.d / "docs" / "PINMAP.md").read_text(encoding="utf-8")
        self.assertIn("draw=no", t)
        (self.d / "docs" / "PINMAP_plain.md").write_text(t.replace("grp=dummy ", "").replace("draw=no", "draw=yes"), encoding="utf-8")
        return "PINMAP_plain.md"

    def svg(self, out="o"):
        return (self.d / out / "circuit.svg").read_text(encoding="utf-8")

    def open_variant(self):
        """OUT_1 on a net of its own and a layout without pin 4."""
        t = (self.d / "sim" / "tb.cir").read_text(encoding="utf-8")
        self.assertIn("XU1 vin adj vout vout LM317_TRANS", t)
        (self.d / "sim" / "open.cir").write_text(t.replace("XU1 vin adj vout vout LM317_TRANS", "XU1 vin adj vout o1_open LM317_TRANS"), encoding="utf-8")
        shutil.copy(self.d / "layout_real.py", self.d / "open_layout.py")

    def test_connected_unused_port_is_drawn_with_its_netlist_connection_and_noted(self):
        code, out = self.go(pinmap=self.plain_pinmap())
        self.assertEqual(code, 0, out)
        s = self.svg()
        self.assertIn("Simülasyon şeması: lm317_basic", s)
        self.assertIn("SP 4 OUT_1", s)                                   # drawn: block pin and panel row
        self.assertIn("Modelde kullanılmıyor, çizildi: OUT_1 (datasheet pin 4 (TAB) OUTPUT)", s)
        self.assertNotIn("çizilmedi", s)
        self.assertIn("LM317_TRANS.check.md  |  model SHA-256", s)
        self.assertIn("model SHA-256 9b56d7c68b75", s)
        self.assertIn("fiziksel devre ya da KiCad şeması değildir", s)
        self.assertIn("check-spice report: used", s)

    def test_no_pin_is_shorted_to_another(self):
        """OUT_0 and OUT_1 each have their own wire stub to the vout net (no wire runs from one block pin to the other)."""
        self.go(pinmap=self.plain_pinmap())
        s = self.svg()
        self.assertIn("SP 3 OUT_0", s)
        self.assertNotIn("shorted", s)

    def test_unused_port_alone_on_its_net_is_not_drawn_and_listed(self):
        self.open_variant()
        code, out = self.go("open.cir", "open_layout.py", pinmap=self.plain_pinmap())
        self.assertEqual(code, 0, out)
        s = self.svg()
        self.assertNotIn("SP 4 OUT_1", s)
        self.assertNotIn("TB o1_open", s)
        self.assertIn("Modelde kullanılmıyor, çizilmedi: OUT_1 (datasheet pin 4 (TAB) OUTPUT); simülasyona katkısı yok. "
                      "Gerçek devre için gereklilik değerlendirilmedi.", s)
        for word in ("gerekli değil", "geçersiz", "yer tutucu"):
            self.assertNotIn(word, s)
        self.assertIn("UNMAPPED TERMINALS: 0", s)

    def test_pinmap_draw_no_is_never_drawn_and_writes_no_legend_line(self):
        """The engineer's decision (Note `draw=no`): OUT_1 is not drawn although lm317_basic.cir ties it to vout; nothing is written
        under the legend about it (T-054)."""
        code, out = self.go("tb.cir", "layout_real.py")
        self.assertEqual(code, 0, out)
        s = self.svg()
        self.assertNotIn("SP 4 OUT_1", s)
        for text in ("Çizilmedi", "çizilmedi", "OUT_1 (datasheet pin", "mühendis kararı"):
            self.assertNotIn(text, s)
        self.assertNotIn("Modelde kullanılmıyor", s)
        self.assertIn("UNMAPPED TERMINALS: 0", s)

    def test_layout_that_draws_an_omitted_pin_fails(self):
        code, out = self.go("tb.cir", "layout.py")                      # this layout wires pin 4, the PINMAP says draw=no
        self.assertNotEqual(code, 0)
        self.assertFalse((self.d / "o" / "circuit.svg").exists())

    def test_report_missing_no_figure(self):
        (self.d / "docs" / "sim" / "models" / "LM317_TRANS.check.md").unlink()
        code, out = self.go()
        self.assertEqual(code, 2, out)
        self.assertIn("check-spice report", out)
        self.assertFalse((self.d / "o").exists())

    def test_sha_mismatch_no_figure(self):
        rep = self.d / "docs" / "sim" / "models" / "LM317_TRANS.check.md"
        rep.write_text(rep.read_text(encoding="utf-8").replace("9b56d7c68b75d3c0", "0b56d7c68b75d3c0"), encoding="utf-8")
        code, out = self.go()
        self.assertEqual(code, 2, out)
        self.assertIn("SHA-256 differs", out)
        self.assertFalse((self.d / "o").exists())

    def test_no_check_report_flag_is_loud(self):
        code, out = self.go("tb.cir", "layout.py", "o", "--no-check-report", pinmap=self.plain_pinmap())
        self.assertEqual(code, 0, out)
        self.assertIn("NOT USED", out)
        s = self.svg()
        self.assertNotIn("Simülasyon şeması", s)
        self.assertIn("check-spice report: NOT USED", s)
        self.assertNotIn("Modelde kullanılmıyor", s)

    def test_same_input_same_bytes(self):
        self.go("tb.cir", "layout_real.py", "a")
        self.go("tb.cir", "layout_real.py", "b")
        self.assertEqual(self.svg("a"), self.svg("b"))


if __name__ == "__main__":
    unittest.main()

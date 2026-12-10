"""T-027: device scope of multi-device documents (registry `parts`). Offline fixtures drawn with pymupdf; the real ST
document (D04) test is skipped when the file or its `parts` entry is missing. Run: python -m pytest toolbox\\datasheet-lookup\\tests -q"""
import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import pymupdf

TESTS = pathlib.Path(__file__).resolve().parent
SKILL = TESTS.parent
sys.path.insert(0, str(SKILL))
sys.path.insert(0, str(TESTS))
import _common  # noqa: E402
import pdf_crop  # noqa: E402
import pdf_search  # noqa: E402
import pdf_tables  # noqa: E402
from test_datasheet_lookup import SIX, draw_table, group_table, hline, txt  # noqa: E402

FAMILY = {"part": "LM317", "parts": ["LM217", "LM317", "LM317B"], "require": [], "forbid": [], "status": "UNVERIFIED"}
SINGLE = {"part": "LM317", "require": [], "forbid": [], "status": "UNVERIFIED"}
D04 = SKILL.parents[1] / "docs" / "ref" / "D04_LM317.pdf"
_REG = SKILL / "doc_registry.json"
REGISTRY = json.loads(_REG.read_text(encoding="utf-8")) if _REG.exists() else {}
COLS = [(50, 250), (250, 300), (300, 350), (350, 400), (400, 450)]
HEAD = ["Characteristics", "Min", "Typ", "Max", "Unit"]


def run(mod, argv, entry=FAMILY):
    """In-process main() with the gate replaced by one that applies the real device rules to `entry`."""
    def gate(pdf, doc, part=None, need_part=False):
        with mock.patch.object(_common, "load_registry", lambda: {pathlib.Path(pdf).name: entry}):
            return _common.gate(pdf, doc, part, need_part)

    buf, err, code = io.StringIO(), io.StringIO(), 0
    with mock.patch.object(mod, "gate", gate), mock.patch.object(sys, "argv", ["x"] + argv), \
            contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        try:
            mod.main()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
            if not isinstance(e.code, int) and e.code:
                err.write(str(e.code))
    return code, buf.getvalue().splitlines(), err.getvalue()


def vals(out):
    return [[c.strip() for c in x.strip("|").split(" | ")] for x in out if x.startswith("| ") and "Parametre" not in x]


def two_tables(pg, cap1, cap2):
    """Two ruled tables on one page, each with an optional caption line above it."""
    if cap1:
        txt(pg, 50, 95, cap1)
    draw_table(pg, 100, COLS, HEAD, [
        (20, [(0, 13, "Reference Voltage"), (1, 13, "1.2"), (2, 13, "1.25"), (3, 13, "1.3"), (4, 13, "V")]),
        (20, [(0, 13, "Line Regulation"), (1, 13, "-"), (2, 13, "0.01"), (3, 13, "0.02"), (4, 13, "%/V")])])
    if cap2:
        txt(pg, 50, 235, cap2)
    draw_table(pg, 240, COLS, HEAD, [
        (20, [(0, 13, "Reference Voltage"), (1, 13, "1.2"), (2, 13, "1.25"), (3, 13, "1.3"), (4, 13, "V")]),
        (20, [(0, 13, "Line Regulation"), (1, 13, "-"), (2, 13, "0.02"), (3, 13, "0.04"), (4, 13, "%/V")]),
        (20, [(0, 13, "Output current (LM217 only)"), (1, 13, "1.5"), (2, 13, "2.2"), (3, 13, "-"), (4, 13, "A")])])


def make_separate(path, cap1="Table 3. Electrical characteristics for LM217",
                  cap2="Table 4. Electrical characteristics for LM317"):
    doc = pymupdf.open()
    two_tables(doc.new_page(), cap1, cap2)
    doc.save(str(path))


def make_side_by_side(path):
    """One table, two device column groups LM217 / LM317 side by side (header tree, T-023)."""
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 92, [(100, 120, "Load reg", [("TJ=25", SIX, "mV")]),
                         (120, 140, "Vref", [("T=25", ["", "1.25", "", "", "1.26", "1.3"], "V")])])
    txt(pg, 331, 62, "LM217")
    txt(pg, 455, 62, "LM317")
    hline(pg, 302, 418, 66)
    hline(pg, 422, 538, 66)
    doc.save(str(path))


class Fx(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pdf(self, name, maker, *a, **k):
        path = str(self.dir / name)
        maker(path, *a, **k)
        return path


class Registry(unittest.TestCase):
    def test_entry_without_parts_is_single_device(self):
        self.assertEqual(_common.entry_parts(SINGLE), ["LM317"])
        for name in ("D01_TPS630702.pdf", "D02_LM317.pdf", "D03_LM317.pdf"):
            if name not in REGISTRY:                                    # the template has no project registry
                continue
            self.assertNotIn("parts", REGISTRY[name], name)             # existing records are not changed
            self.assertEqual(len(_common.entry_parts(REGISTRY[name])), 1)

    def test_scope_names_whole_tokens_only(self):
        sc = _common.Scope(["LM217", "LM317", "LM317B"], "lm317")
        self.assertEqual(sc.part, "LM317")
        self.assertEqual(sc.named("Electrical characteristics for LM317B"), ["LM317B"])
        self.assertEqual(sc.named("LM217/LM317"), ["LM217", "LM317"])
        self.assertEqual(sc.named("no device here"), [])


class GateRules(Fx):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.p = cls.pdf(cls, "D50_family.pdf", make_separate)

    def gate(self, entry, part=None, need=False):
        doc = pymupdf.open(self.p)
        with mock.patch.object(_common, "load_registry", lambda: {"D50_family.pdf": entry}):
            return _common.gate(self.p, doc, part, need)

    def refused(self, entry, part, need, text):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()) as err:
            self.gate(entry, part, need)
        self.assertEqual(cm.exception.code, 2)
        self.assertIn(text, err.getvalue())

    def test_multi_device_without_part_is_refused_and_lists_parts(self):
        self.refused(FAMILY, None, True, "LM217, LM317, LM317B")

    def test_part_not_in_parts_is_refused(self):
        self.refused(FAMILY, "LM999", True, "--part LM999 is not a device")
        self.refused(SINGLE, "LM999", True, "parts: LM317")

    def test_single_device_part_is_optional(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.gate(SINGLE, None, True), SINGLE)
            self.gate(SINGLE, "lm317", True)

    def test_image_only_tool_does_not_need_part(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.gate(FAMILY, None, False)                              # pdf_crop path

    def test_tools_refuse_without_part(self):
        for mod, argv in ((pdf_tables, [self.p, "1"]), (pdf_search, [self.p, "--page", "1"])):
            code, out, err = run(mod, argv)
            self.assertEqual(code, 2, mod.__name__)
            self.assertIn("give --part", err)
            self.assertEqual(out, [])

    def test_tools_refuse_wrong_part(self):
        for mod, argv in ((pdf_tables, [self.p, "1", "--part", "LM5"]), (pdf_search, [self.p, "x", "--part", "LM5"])):
            code, _, err = run(mod, argv)
            self.assertEqual(code, 2)
            self.assertIn("not a device", err)


class SeparateTables(Fx):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.p = cls.pdf(cls, "D50_two.pdf", make_separate)

    def test_listing_marks_each_table(self):
        _, out, _ = run(pdf_tables, [self.p, "1", "--part", "LM317"])
        t = [x for x in out if x.startswith("table ")]
        self.assertIn("kapsam: atlanır (LM217: Table 3)", t[0])
        self.assertIn("kapsam: LM317 (Table 4)", t[1])

    def test_other_device_table_is_skipped_with_info_line(self):                  # 3a
        code, out, _ = run(pdf_tables, [self.p, "1", "--table", "0", "--md", "--part", "LM317"])
        self.assertEqual(code, 0)
        self.assertIn("Cihaz kapsamı: LM317 (LM217 tablosu atlandı: Table 3)", out)
        self.assertEqual(vals(out), [])
        self.assertTrue(out[-1].startswith("REPORT:") and "tables_used=0" in out[-1])

    def test_named_device_table_is_used_and_row_naming_other_device_is_dropped(self):   # 3b, 3d
        code, out, _ = run(pdf_tables, [self.p, "1", "--table", "1", "--md", "--part", "LM317"])
        self.assertEqual(code, 0)
        self.assertEqual([r[0] for r in vals(out)], ["Reference Voltage", "Line Regulation"])
        self.assertEqual(vals(out)[1][3:7], ["not found", "0.02", "0.04", "%/V"])
        self.assertTrue(any(x.startswith("Cihaz kapsamı: LM317 (LM217 satırı atlandı: Output current") for x in out), out)
        self.assertFalse(any("DEVICE SCOPE UNKNOWN" in x for x in out))

    def test_other_device_gets_its_own_table(self):
        _, out, _ = run(pdf_tables, [self.p, "1", "--table", "0", "--md", "--part", "LM217"])
        self.assertEqual(vals(out)[1][3:7], ["not found", "0.01", "0.02", "%/V"])

    def test_md_starts_with_device_line(self):                                    # (4)
        _, out, _ = run(pdf_tables, [self.p, "1", "--table", "1", "--md", "--part", "LM317"])
        i = next(k for k, x in enumerate(out) if x.startswith("Cihaz:"))
        self.assertEqual(out[i], "Cihaz: LM317 (belge ailesi: LM217/LM317/LM317B)")
        self.assertLess(i, next(k for k, x in enumerate(out) if x.startswith("| Parametre")))

    def test_family_member_is_not_confused_with_longer_name(self):
        p = self.pdf("D50_b.pdf", make_separate, cap1="Table 3. Electrical characteristics for LM217",
                     cap2="Table 5. Electrical characteristics for LM317B")
        _, out, _ = run(pdf_tables, [p, "1", "--table", "1", "--md", "--part", "LM317"])
        self.assertIn("Cihaz kapsamı: LM317 (LM317B tablosu atlandı: Table 5)", out)
        self.assertEqual(vals(out), [])

    def test_caption_naming_both_devices_uses_the_table(self):
        p = self.pdf("D50_c.pdf", make_separate, cap1="Table 3. LM217/LM317 electrical characteristics",
                     cap2="Table 4. LM217/LM317 electrical characteristics")
        _, out, _ = run(pdf_tables, [p, "1", "--table", "0", "--md", "--part", "LM317"])
        self.assertEqual(len(vals(out)), 2)
        self.assertFalse(any("DEVICE SCOPE UNKNOWN" in x for x in out))


class UnknownScope(Fx):
    def test_table_without_device_name_is_flagged_not_guessed(self):             # 3e
        p = self.pdf("D50_n.pdf", make_separate, cap1="Table 3. Electrical characteristics", cap2=None)
        _, out, _ = run(pdf_tables, [p, "1", "--table", "1", "--md", "--part", "LM317"])
        rows = [x for x in out if x.startswith("| ") and "Parametre" not in x]
        self.assertEqual(len(rows), 2)                                           # LM217-only row still dropped
        self.assertTrue(all("[DEVICE SCOPE UNKNOWN" in r for r in rows), rows)
        self.assertTrue(any(x.startswith("Cihaz: LM317") for x in out))

    def test_row_naming_the_device_in_unnamed_table_is_not_flagged(self):
        def mk(path):
            doc = pymupdf.open()
            draw_table(doc.new_page(), 100, COLS, HEAD, [
                (20, [(0, 13, "Operating temperature LM317"), (1, 13, "0"), (2, 13, "-"), (3, 13, "125"), (4, 13, "C")]),
                (20, [(0, 13, "Storage temperature"), (1, 13, "-65"), (2, 13, "-"), (3, 13, "150"), (4, 13, "C")])])
            doc.save(str(path))
        _, out, _ = run(pdf_tables, [self.pdf("D50_r.pdf", mk), "1", "--table", "0", "--md", "--part", "LM317"])
        rows = [x for x in out if x.startswith("| ") and "Parametre" not in x]
        self.assertNotIn("DEVICE SCOPE UNKNOWN", rows[0])
        self.assertIn("DEVICE SCOPE UNKNOWN", rows[1])


class SideBySide(Fx):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.p = cls.pdf(cls, "D50_sbs.pdf", make_side_by_side)

    def test_only_chosen_device_columns_are_returned(self):                      # 3c
        code, out, _ = run(pdf_tables, [self.p, "1", "--table", "0", "--md", "--part", "LM317"])
        self.assertEqual(code, 0)
        head = next(x for x in out if x.startswith("| Parametre"))
        self.assertEqual(head, "| Parametre | Symbol | Condition | LM317 / MIN | LM317 / TYP | LM317 / MAX | UNIT | D50 p. | Crop | Note |")
        r = vals(out)
        self.assertEqual(r[0][3:7], ["4", "5", "6", "mV"])
        self.assertEqual(r[1][3:7], ["not found", "1.26", "1.3", "V"])
        self.assertNotIn("LM217", "\n".join(x for x in out if x.startswith("|")))
        self.assertIn("Cihaz kapsamı: LM317 (LM217 sütunları atlandı)", out)
        self.assertFalse(any("DEVICE SCOPE UNKNOWN" in x for x in out))

    def test_other_device_columns_for_other_part(self):
        _, out, _ = run(pdf_tables, [self.p, "1", "--table", "0", "--md", "--part", "LM217"])
        self.assertEqual(vals(out)[0][3:7], ["1", "2", "3", "mV"])
        self.assertIn("Cihaz: LM217 (belge ailesi: LM217/LM317/LM317B)", out)


class SingleDeviceUnchanged(Fx):
    def test_output_is_identical_with_and_without_part(self):
        p = self.pdf("D50_s.pdf", make_separate)
        _, a, _ = run(pdf_tables, [p, "1", "--table", "1", "--md"], entry=SINGLE)
        _, b, _ = run(pdf_tables, [p, "1", "--table", "1", "--md", "--part", "LM317"], entry=SINGLE)
        self.assertEqual([x for x in a if not x.startswith("GATE")], [x for x in b if not x.startswith("GATE")])
        self.assertFalse(any(x.startswith("Cihaz") for x in a))
        self.assertEqual(len(vals(a)), 3)                                        # nothing dropped, nothing flagged
        self.assertFalse(any("DEVICE SCOPE" in x for x in a))


class LargeDocument(Fx):
    """(5) A page-based tool opens only the pages it needs: a 600-page PDF must not be read as a whole."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        doc = pymupdf.open()
        for i in range(600):
            pg = doc.new_page()
            pg.insert_text((72, 72), f"STM32F405 reference manual page {i + 1}", fontsize=10)
        cls.p = str(cls.dir / "RM50_big.pdf")
        doc.save(cls.p)
        cls.entry = {"part": "STM32F405", "parts": ["STM32F405", "STM32F407"], "require": ["STM32F405"], "forbid": []}

    def counted(self, fn):
        pages, orig = [], pymupdf.Page.get_text

        def spy(page, *a, **k):
            pages.append(page.number)
            return orig(page, *a, **k)
        with mock.patch.object(pymupdf.Page, "get_text", spy):
            t0 = time.perf_counter()
            fn()
            return len(set(pages)), time.perf_counter() - t0

    def test_gate_reads_only_the_first_pages(self):
        doc = pymupdf.open(self.p)
        with mock.patch.object(_common, "load_registry", lambda: {"RM50_big.pdf": self.entry}), \
                contextlib.redirect_stdout(io.StringIO()):
            n, _ = self.counted(lambda: _common.gate(self.p, doc, "STM32F405", True))
        self.assertLessEqual(n, 3)

    def test_one_page_read_opens_one_page_and_is_fast(self):
        n, sec = self.counted(lambda: run(pdf_search, [self.p, "--page", "300", "--part", "STM32F407"], self.entry))
        self.assertLessEqual(n, 4, n)                                            # 3 gate pages + the one read
        self.assertLess(sec, 5.0)

    def test_table_read_of_one_page_is_page_based(self):
        n, sec = self.counted(lambda: run(pdf_tables, [self.p, "400", "--part", "STM32F405"], self.entry))
        self.assertLessEqual(n, 5, n)
        self.assertLess(sec, 5.0)

    def test_crop_needs_no_device(self):
        code = 0
        with mock.patch.object(_common, "load_registry", lambda: {"RM50_big.pdf": self.entry}), \
                contextlib.redirect_stdout(io.StringIO()), mock.patch.object(sys, "argv", [
                    "x", self.p, "5", "0.1", "0.1", "0.6", "0.3", "--out", str(self.dir / "crops")]):
            try:
                pdf_crop.main()
            except SystemExit as e:
                code = e.code
        self.assertEqual(code, 0)


@unittest.skipUnless(D04.exists() and "parts" in REGISTRY.get("D04_LM317.pdf", {}),
                     "D04 (ST LM217/LM317) with a `parts` registry entry not present")
class RealStD04(unittest.TestCase):
    def call(self, *argv):
        r = subprocess.run([sys.executable, "-X", "utf8", str(SKILL / "pdf_tables.py"), str(D04), *argv],
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout.splitlines(), r.stderr

    def test_without_part_is_refused(self):
        code, out, err = self.call("6", "--md")
        self.assertEqual(code, 2)
        self.assertIn("LM217, LM317, LM317B", err)
        self.assertEqual(out, [])

    def test_lm317_table_4_only(self):
        code, out, _ = self.call("6", "--md", "--part", "LM317", "--grep", "Reference voltage")
        self.assertEqual(code, 0)
        self.assertIn("Cihaz: LM317 (belge ailesi: LM217/LM317/LM317B)", out)
        self.assertTrue(any("| VREF |" in x and "| 1.2 | 1.25 | 1.3 | V |" in x for x in out))

    def test_lm217_table_skipped_for_lm317_and_the_other_way_round(self):
        _, out, _ = self.call("5", "--md", "--part", "LM317")
        self.assertIn("Cihaz kapsamı: LM317 (LM217 tablosu atlandı: Table 3)", out)
        self.assertEqual(vals(out), [])
        _, out, _ = self.call("5", "--md", "--part", "LM217", "--grep", "Reference voltage")
        self.assertIn("Cihaz: LM217 (belge ailesi: LM217/LM317/LM317B)", out)
        self.assertEqual(len(vals(out)), 1)
        _, out, _ = self.call("7", "--md", "--part", "LM317")
        self.assertIn("Cihaz kapsamı: LM317 (LM317B tablosu atlandı: Table 5)", out)

    def test_absolute_ratings_keep_only_the_chosen_device_temperature_row(self):
        _, out, _ = self.call("3", "--md", "--part", "LM317")
        top = [x for x in out if "| TOP |" in x]
        self.assertEqual(len(top), 1)
        self.assertIn("Operating junction temperature for: LM317 | 0 to 125", top[0])
        _, out, _ = self.call("3", "--md", "--part", "LM217")
        top = [x for x in out if "| TOP |" in x]
        self.assertEqual(len(top), 1)
        self.assertIn("| LM217 | - 25 to 150 |", top[0])


if __name__ == "__main__":
    unittest.main()

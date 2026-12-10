"""Regression test for tools\check_pdf.py back-to-table links (00_coordination/T023). Offline; output in a temp dir.
Run: python -m pytest tools\tests   (or: python -m unittest discover tools\tests)"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

import pymupdf
from PIL import Image

TOOL = pathlib.Path(__file__).resolve().parents[1] / "check_pdf.py"
CROP_A, CROP_B = "D99_p1_many.png", "D99_p2_few.png"


def build(tmp):
    """14 rows cite CROP_A (cap is 12), 2 rows cite CROP_B, one row cites both."""
    crops = tmp / "docs" / "figures"
    crops.mkdir(parents=True)
    for name, size in ((CROP_A, (1200, 800)), (CROP_B, (400, 900))):
        Image.new("RGB", size, "white").save(crops / name)
    rows = [f"| R{i} | value {i} | {CROP_A} |" for i in range(1, 15)]
    rows += [f"| R15 | value 15 | {CROP_B} |", f"| R16 | both | {CROP_A} {CROP_B} |"]
    md = tmp / "docs" / "sample.md"
    md.write_text("# Sample\n\n| Ref | Value | Crop file |\n|---|---|---|\n" + "\n".join(rows) + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(TOOL), "docs/sample.md", "--crops", "docs/figures"], cwd=tmp,
                       capture_output=True, text=True, encoding="utf-8")
    return r, tmp / "docs" / "sample.pdf"


class BackLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.run_, cls.pdf = build(pathlib.Path(cls.tmpdir.name))
        cls.doc = pymupdf.open(str(cls.pdf))

    @classmethod
    def tearDownClass(cls):
        cls.doc.close()
        cls.tmpdir.cleanup()

    def crop_page(self, name):
        for i, page in enumerate(self.doc):
            if page.get_text().lstrip().startswith(name):
                return i
        self.fail(f"no crop page for {name}")

    def back_links(self, name):
        i = self.crop_page(name)
        first_crop = min(self.crop_page(CROP_A), self.crop_page(CROP_B))
        # reportlab named links come back resolved as LINK_GOTO with the destination page
        # a link that wraps over two lines is two annotations: count distinct destinations
        dests = {(lk["page"], round(lk["to"].y)) for lk in self.doc[i].get_links()
                 if lk["kind"] == pymupdf.LINK_GOTO and lk["page"] < first_crop}
        return sorted(dests)

    def test_run_ok(self):
        self.assertEqual(self.run_.returncode, 0, self.run_.stderr)
        self.assertIn("2 crops, 0 missing", self.run_.stdout)

    def test_back_link_count_capped_at_12(self):
        self.assertEqual(len(self.back_links(CROP_A)), 12)  # 15 rows use it

    def test_back_link_count_equals_rows(self):
        self.assertEqual(len(self.back_links(CROP_B)), 2)

    def test_every_destination_resolves(self):
        n = 0
        for page in self.doc:
            for lk in page.get_links():
                self.assertEqual(lk["kind"], pymupdf.LINK_GOTO, f"unresolved destination {lk}")
                self.assertTrue(0 <= lk["page"] < self.doc.page_count, lk)
                n += 1
        self.assertGreater(n, 0)

    def test_back_links_have_distinct_row_targets(self):
        rows = [y for _, y in self.back_links(CROP_A)]
        self.assertEqual(len(set(rows)), 12)  # each link jumps to its own row

    def test_same_input_twice_identical_bytes(self):
        with tempfile.TemporaryDirectory() as t2:
            r2, pdf2 = build(pathlib.Path(t2))
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(self.pdf.read_bytes(), pdf2.read_bytes())

    def test_crop_image_not_clipped(self):
        for name in (CROP_A, CROP_B):
            page = self.doc[self.crop_page(name)]
            self.assertEqual(len(page.get_images()), 1, name)


DS_HEAD = "| Parametre | Symbol | Condition | MIN | TYP | MAX | UNIT | D01 p. | Crop | Note |\n|---|---|---|---|---|---|---|---|---|---|\n"
DS_ROW = "| Output current | IOUT | VIN >= 4.5 V | {mn} | {ty} | 2 | A | PDF p.6 | D99_p1_many.png | |\n"


def run_md(text):
    """Write text as docs\\ds.md in a temp project with one crop, run the tool -> (CompletedProcess, pdf path)."""
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        (tmp / "docs" / "figures").mkdir(parents=True)
        Image.new("RGB", (400, 300), "white").save(tmp / "docs" / "figures" / CROP_A)
        (tmp / "docs" / "ds.md").write_text(text, encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOL), "docs/ds.md", "--crops", "docs/figures"], cwd=tmp,
                           capture_output=True, text=True, encoding="utf-8")
        return r, (tmp / "docs" / "ds.pdf").exists()


class DatasheetTable(unittest.TestCase):
    def test_valid_table_ok(self):
        r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="1", ty="1.5"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_not_found_accepted(self):
        r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="not found", ty="not found"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_missing_column(self):
        head = DS_HEAD.replace(" UNIT |", "", 1).replace("---|", "", 1)
        r, pdf = run_md("# T\n\n" + head + "| a | b | c | 1 | 2 | 3 | p | x | y |\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CHECK FAIL: datasheet value table lacks column(s): UNIT", r.stderr)
        self.assertFalse(pdf)

    def test_empty_cell(self):
        for empty in ("", "-", "n/a", "yok"):
            r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn=empty, ty="1"))
            self.assertNotEqual(r.returncode, 0, empty)
            self.assertIn("CHECK FAIL: row 1: empty MIN/TYP/MAX cell (write 'not found')", r.stderr)
            self.assertFalse(pdf)

    def test_split_row(self):
        r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="1", ty="2") + DS_ROW.format(mn="3", ty="4"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CHECK FAIL: rows 1 and 2 repeat parameter/symbol/condition", r.stderr)
        self.assertFalse(pdf)

    def test_different_condition_not_split(self):
        second = DS_ROW.format(mn="3", ty="4").replace("VIN >= 4.5 V", "VIN < 4.5 V")
        r, _ = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="1", ty="2") + second)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_unit_cell_with_value_fails(self):
        row = DS_ROW.format(mn="1", ty="2").replace("| A |", "| 2 A |")
        r, pdf = run_md("# T\n\n" + DS_HEAD + row)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CHECK FAIL: row 1: UNIT cell holds a value ('2 A'); fix the column shift", r.stderr)
        self.assertIn("expected header:", r.stderr)
        self.assertFalse(pdf)

    def test_bare_units_pass(self):
        for unit in ("A", "µA", "%", "mV/°C", "V"):
            row = DS_ROW.format(mn="1", ty="2").replace("| A |", f"| {unit} |")
            r, pdf = run_md("# T\n\n" + DS_HEAD + row)
            self.assertEqual(r.returncode, 0, f"{unit}: {r.stderr}")

    def test_unit_shift_marker_in_note_fails(self):
        row = DS_ROW.format(mn="1", ty="2").replace("D99_p1_many.png | |", "D99_p1_many.png | [VALUE IN UNIT COLUMN: shifted? verify on crop] |")
        r, pdf = run_md("# T\n\n" + DS_HEAD + row)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CHECK FAIL: row 1: Note still carries [VALUE IN UNIT COLUMN", r.stderr)
        self.assertFalse(pdf)

    def test_escaped_pipe_keeps_columns(self):
        row = DS_ROW.format(mn="1", ty="2").replace("Output current", "Output \\| current")
        r, pdf = run_md("# T\n\n" + DS_HEAD + row)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_split_cells(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_pdf_mod", TOOL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.split_cells("| a \\| b | c |"), ["a | b", "c"])
        self.assertEqual(mod.split_cells("| a | b | |"), ["a", "b", ""])   # unescaped: as before
        self.assertEqual(mod.split_cells("a | b"), ["a", "b"])

    def test_non_datasheet_table_unchecked(self):
        r, pdf = run_md("# T\n\n| Ref | MIN | Crop |\n|---|---|---|\n| R1 | | D99_p1_many.png |\n"
                        "| R1 | | D99_p1_many.png |\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)


class AmbiguousMarker(unittest.TestCase):
    MARK = "[AMBIGUOUS: '50 100' is one cell holding 2 values; min/typ/max unknown: verify in image]"

    def test_marker_in_note_fails(self):
        row = DS_ROW.format(mn="1", ty="2").replace("| |\n", f"| {self.MARK} |\n")
        r, pdf = run_md("# T\n\n" + DS_HEAD + row)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("CHECK FAIL: row 1: Note still carries [AMBIGUOUS ...]; read the crop, split the cell by hand", r.stderr)
        self.assertIn("expected header:", r.stderr)
        self.assertFalse(pdf)

    def test_marker_in_value_cell_fails(self):
        r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="50 100 [AMBIGUOUS: x]", ty="not found"))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[AMBIGUOUS", r.stderr)
        self.assertFalse(pdf)

    def test_same_row_without_marker_passes(self):
        r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="not found", ty="50"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_marker_in_ordinary_table_fails(self):
        r, pdf = run_md("# T\n\n| Ref | Value | Crop |\n|---|---|---|\n| R1 | 1 2 [AMBIGUOUS: x] | D99_p1_many.png |\n")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("row 1: Note still carries [AMBIGUOUS", r.stderr)
        self.assertFalse(pdf)

VAL_HEAD = "| Parametre | Symbol | Condition | VALUE | UNIT | D01 p. | Crop | Note |\n|---|---|---|---|---|---|---|---|\n"
VAL_ROW = "| Input voltage | VI-VO | MAXIMUM RATINGS | {v} | Vdc | PDF p.2 | D99_p1_many.png | |\n"


class ValueTable(unittest.TestCase):
    def test_value_table_ok_and_makes_pdf(self):
        r, pdf = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v="40"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_unicode_minus_range_is_a_valid_value(self):
        for v in ("−0.3 to 40", "-0.3 to 40", "–55 to +150"):
            r, pdf = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v=v))
            self.assertEqual(r.returncode, 0, (v, r.stderr))
            self.assertTrue(pdf, v)

    def test_value_table_not_found_value_accepted(self):
        r, pdf = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v="not found"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_empty_value_cell_fails_also_for_lone_unicode_dash(self):
        for v in ("", "-", "−", "–", "—", "n/a"):
            r, pdf = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v=v))
            self.assertEqual(r.returncode, 2, (v, r.stderr))
            self.assertIn("CHECK FAIL: row 1: empty VALUE cell (write 'not found')", r.stderr)
            self.assertFalse(pdf)

    def test_value_table_lacks_unit_column(self):
        head = VAL_HEAD.replace(" UNIT |", "", 1).replace("---|", "", 1)
        r, pdf = run_md("# T\n\n" + head + "| a | b | c | 1 | PDF p.1 | D99_p1_many.png | |\n")
        self.assertEqual(r.returncode, 2)
        self.assertIn("lacks column(s): UNIT", r.stderr)
        self.assertFalse(pdf)

    def test_value_table_unit_shift_and_split_row(self):
        r, pdf = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v="40").replace("| Vdc |", "| 2 Vdc |"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("UNIT cell holds a value ('2 Vdc')", r.stderr)
        r, pdf = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v="40") + VAL_ROW.format(v="41"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("rows 1 and 2 repeat parameter/symbol/condition", r.stderr)
        self.assertFalse(pdf)

    def test_hint_names_both_header_forms(self):
        r, _ = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v=""))
        self.assertIn("MIN | TYP | MAX | UNIT", r.stderr)
        self.assertIn("Parametre | Symbol | Condition | VALUE | UNIT", r.stderr)

    def test_min_typ_max_table_unicode_dash_is_empty(self):
        for dash in ("−", "–", "—"):
            r, pdf = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn=dash, ty="1"))
            self.assertEqual(r.returncode, 2, dash)
            self.assertIn("empty MIN/TYP/MAX cell", r.stderr)
            self.assertFalse(pdf)

    def test_unit_cell_with_unicode_minus_value_fails(self):
        row = DS_ROW.format(mn="1", ty="2").replace("| A |", "| −0.3 A |")
        r, _ = run_md("# T\n\n" + DS_HEAD + row)
        self.assertEqual(r.returncode, 2)
        self.assertIn("UNIT cell holds a value", r.stderr)


class BadGlyphAndNotFound(unittest.TestCase):
    def test_bad_glyph_in_note_or_cell_fails_and_corrected_passes(self):
        marker = "[BAD GLYPH: control code 0x02 has no Unicode mapping in its font; verify on crop]"
        row = DS_ROW.format(mn="1", ty="2")
        r, pdf = run_md("# T\n\n" + DS_HEAD + row.replace("| |\n", f"| {marker} |\n"))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("CHECK FAIL: row 1: Note still carries [BAD GLYPH ...]; read the crop, fix the character by hand "
                      "and remove the marker", r.stderr)
        self.assertIn("expected header:", r.stderr)
        self.assertFalse(pdf)
        r, pdf = run_md("# T\n\n" + DS_HEAD + row.replace("| A |", "| ?A [BAD GLYPH: x] |"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("[BAD GLYPH", r.stderr)
        r, pdf = run_md("# T\n\n" + DS_HEAD + row.replace("| A |", "| μA |"))     # fixed by hand
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_parametre_not_found_fails(self):
        for name in ("not found", "Not Found", ""):
            row = DS_ROW.format(mn="1", ty="2").replace("Output current", name)
            r, pdf = run_md("# T\n\n" + DS_HEAD + row)
            self.assertEqual(r.returncode, 2, name)
            self.assertIn("CHECK FAIL: row 1: Parametre cell is 'not found'", r.stderr)
            self.assertFalse(pdf)

    def test_condition_not_found_fails_unless_engineer_marked_it(self):
        row = DS_ROW.format(mn="1", ty="2").replace("VIN >= 4.5 V", "not found")
        r, pdf = run_md("# T\n\n" + DS_HEAD + row)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("CHECK FAIL: row 1: Condition cell is 'not found'", r.stderr)
        self.assertIn("[NO CONDITION: crop checked]", r.stderr)
        self.assertFalse(pdf)
        r, pdf = run_md("# T\n\n" + DS_HEAD + row.replace("| |\n", "| [NO CONDITION: crop checked] |\n"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_no_condition_marker_does_not_excuse_missing_name(self):
        row = DS_ROW.format(mn="1", ty="2").replace("Output current", "not found").replace(
            "| |\n", "| [NO CONDITION: crop checked] |\n")
        r, _ = run_md("# T\n\n" + DS_HEAD + row)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Parametre cell is 'not found'", r.stderr)

    def test_value_table_name_and_condition_rules_apply_too(self):
        r, _ = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v="40").replace("Input voltage", "not found"))
        self.assertIn("Parametre cell is 'not found'", r.stderr)
        r, _ = run_md("# T\n\n" + VAL_HEAD + VAL_ROW.format(v="40").replace("MAXIMUM RATINGS", "not found"))
        self.assertIn("Condition cell is 'not found'", r.stderr)

# ---- T-023: grouped header (path columns: 'Legacy chip / MIN', 'VALUE / Legacy Chip') ---------------------------------
G_HEAD = ("| Parametre | Symbol | Condition | Legacy chip / MIN | Legacy chip / TYP | Legacy chip / MAX | New chip / MIN |"
          " New chip / TYP | New chip / MAX | UNIT | D99 p. | Crop | Note |\n|" + "---|" * 13 + "\n")
G_ROW = "| Load reg | not found | {c} | {a} | 2 | 3 | {b} | 5 | 6 | {u} | PDF p.1 | D99_p1_many.png | {n} |\n"
GV_HEAD = ("| Parametre | Symbol | Condition | VALUE / Legacy Chip | VALUE / New Chip | UNIT | D99 p. | Crop | Note |\n|"
           + "---|" * 9 + "\n")
GV_ROW = "| ESD | V | {c} | {a} | {b} | {u} | PDF p.1 | D99_p1_many.png | |\n"


class GroupedHeader(unittest.TestCase):
    def ok(self, text):
        r, pdf = run_md("# T\n\n" + text)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def bad(self, text, *msgs):
        r, pdf = run_md("# T\n\n" + text)
        self.assertEqual(r.returncode, 2, r.stderr)
        for m in msgs:
            self.assertIn(m, r.stderr)
        self.assertFalse(pdf)
        return r.stderr

    def test_grouped_min_typ_max_with_one_unit_ok(self):
        self.ok(G_HEAD + G_ROW.format(c="c", a="1", b="4", u="mV", n=""))

    def test_grouped_value_columns_ok_and_not_found_is_a_value(self):
        self.ok(GV_HEAD + GV_ROW.format(c="HBM", a="±2500", b="±3000", u="V"))
        self.ok(GV_HEAD + GV_ROW.format(c="HBM", a="not found", b="NA", u="V"))

    def test_each_group_is_checked_on_its_own(self):
        err = self.bad(G_HEAD + G_ROW.format(c="c", a="1", b="", u="mV", n=""),
                       "CHECK FAIL: row 1: empty New chip / MIN cell (write 'not found')")
        self.assertNotIn("empty Legacy chip", err)
        self.bad(G_HEAD + G_ROW.format(c="c", a="-", b="4", u="mV", n=""), "empty Legacy chip / MIN cell")
        self.bad(GV_HEAD + GV_ROW.format(c="c", a="1", b="–", u="V"), "empty VALUE / New Chip cell")

    def test_group_lacking_a_role_fails(self):
        head = G_HEAD.replace(" New chip / MAX |", "", 1).replace("---|", "", 1)
        self.bad(head + "| a | b | c | 1 | 2 | 3 | 4 | 5 | mV | PDF p.1 | D99_p1_many.png | |\n",
                 "group 'New chip' lacks column(s): MAX")

    def test_unit_rules_hold_for_grouped_header(self):
        self.bad(GV_HEAD + GV_ROW.format(c="c", a="1", b="2", u="2 V"), "UNIT cell holds a value ('2 V')")
        head = GV_HEAD.replace(" UNIT |", " Legacy Chip / x |", 1)
        self.bad(head + GV_ROW.format(c="c", a="1", b="2", u="V"), "lacks column(s): UNIT")
        self.bad(G_HEAD + G_ROW.format(c="c", a="1", b="4", u="mV", n="[VALUE IN UNIT COLUMN: shifted?]"),
                 "Note still carries [VALUE IN UNIT COLUMN")

    def test_marker_and_split_row_and_condition_rules_hold_for_grouped_header(self):
        self.bad(G_HEAD + G_ROW.format(c="c", a="1", b="4", u="mV",
                                       n="[AMBIGUOUS: header 'INCHES' spans columns unclearly]"), "[AMBIGUOUS ...]")
        self.bad(GV_HEAD + GV_ROW.format(c="c", a="1", b="2", u="V") + GV_ROW.format(c="c", a="3", b="4", u="V"),
                 "rows 1 and 2 repeat parameter/symbol/condition")
        self.bad(GV_HEAD + GV_ROW.format(c="not found", a="1", b="2", u="V"), "Condition cell is 'not found'")

    def test_hint_shows_the_group_form(self):
        err = self.bad(G_HEAD + G_ROW.format(c="c", a="", b="4", u="mV", n=""))
        self.assertIn("Legacy chip / MIN | Legacy chip / TYP", err)
        self.assertIn("VALUE / Legacy Chip | VALUE / New Chip | UNIT", err)

    def test_flat_header_message_is_unchanged(self):
        r, _ = run_md("# T\n\n" + DS_HEAD + DS_ROW.format(mn="", ty="1.5"))
        self.assertIn("CHECK FAIL: row 1: empty MIN/TYP/MAX cell (write 'not found')", r.stderr)


class NonParameterTable(unittest.TestCase):
    FLAG = "[NON-PARAMETER TABLE: dimensions; not a datasheet value table]"

    def test_marker_in_table_paragraph_or_heading_fails(self):
        table = DS_HEAD + DS_ROW.format(mn="1", ty="2")
        for text in ("# T\n\n" + self.FLAG + "\n\n" + table,
                     "# T\n\n" + table.replace("| |\n", "| " + self.FLAG + " |\n"),
                     "# T " + self.FLAG + "\n\n" + table):
            r, pdf = run_md(text)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("non-parameter table", r.stderr)
            self.assertFalse(pdf)

    def test_md_without_the_marker_passes(self):
        r, pdf = run_md("# T\n\nTablo: 6.2 ESD Ratings\nTablo geneli koşul: not found\n\n"
                        + DS_HEAD + DS_ROW.format(mn="1", ty="2"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)


class DeviceScope(unittest.TestCase):
    """T-027: a table that cites a multi-device document (registry `parts` > 1) needs a `Cihaz:` line above it."""
    REG = {"D01_TPS630702.pdf": {"part": "TPS630702", "parts": ["TPS630702", "TPS630703"], "require": [], "forbid": []},
           "D02_LM317.pdf": {"part": "LM317", "require": [], "forbid": []}}
    TABLE = DS_HEAD + DS_ROW.format(mn="1", ty="1.5")
    DEV = "Cihaz: TPS630702 (belge ailesi: TPS630702/TPS630703)\n\n"

    def run_md(self, text, reg=None):
        with tempfile.TemporaryDirectory() as t:
            tmp = pathlib.Path(t)
            (tmp / "docs" / "figures").mkdir(parents=True)
            Image.new("RGB", (400, 300), "white").save(tmp / "docs" / "figures" / CROP_A)
            (tmp / "docs" / "ds.md").write_text(text, encoding="utf-8")
            (tmp / "reg.json").write_text(json.dumps(self.REG if reg is None else reg), encoding="utf-8")
            r = subprocess.run([sys.executable, str(TOOL), "docs/ds.md", "--crops", "docs/figures", "--registry", "reg.json"],
                               cwd=tmp, capture_output=True, text=True, encoding="utf-8")
            return r, (tmp / "docs" / "ds.pdf").exists()

    def test_multi_device_without_device_line_fails(self):
        r, pdf = self.run_md("# T\n\n" + self.TABLE)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("CHECK FAIL: table 1: multi-device document; add the device line", r.stderr)
        self.assertIn("TPS630702/TPS630703", r.stderr)
        self.assertFalse(pdf)

    def test_device_line_makes_it_pass(self):
        r, pdf = self.run_md("# T\n\n" + self.DEV + self.TABLE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(pdf)

    def test_device_must_be_one_of_the_parts(self):
        r, pdf = self.run_md("# T\n\nCihaz: LM317 (belge ailesi: A/B)\n\n" + self.TABLE)
        self.assertEqual(r.returncode, 2)
        self.assertIn("device line names 'LM317', not a device of D01", r.stderr)
        self.assertFalse(pdf)

    def test_device_line_counts_for_the_next_table_only(self):
        r, _ = self.run_md("# T\n\n" + self.DEV + self.TABLE + "\n## 2\n\n" + self.TABLE)
        self.assertEqual(r.returncode, 2)
        self.assertIn("table 2: multi-device document", r.stderr)
        self.assertNotIn("table 1:", r.stderr)

    def test_unknown_scope_marker_fails_in_any_cell(self):
        flag = "[DEVICE SCOPE UNKNOWN: table names no device in a multi-device document; verify]"
        r, pdf = self.run_md("# T\n\n" + self.DEV + self.TABLE.replace("| |\n", "| " + flag + " |\n"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("[DEVICE SCOPE UNKNOWN ...]", r.stderr)
        self.assertFalse(pdf)

    def test_single_device_and_unregistered_documents_are_unchanged(self):
        single = self.TABLE.replace("D01 p.", "D02 p.")
        for reg in (self.REG, {}):
            r, pdf = self.run_md("# T\n\n" + single, reg)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(pdf)
        r, _ = self.run_md("# T\n\n" + self.TABLE, {})                      # no registry entry at all
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_real_registry_old_records_need_no_device_line(self):
        r, _ = run_md("# T\n\n" + self.TABLE)                                # D01 in the real toolbox registry
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()

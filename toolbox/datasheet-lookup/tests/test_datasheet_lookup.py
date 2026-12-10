"""Offline tests for the datasheet-lookup scripts (00_coordination/T024). The variant gate is patched out (it needs the
registry); a generated PDF in a temp dir is the fixture. Run: python -m unittest discover tools\tests"""
import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import pymupdf

SKILL = pathlib.Path(__file__).resolve().parents[1]  # toolbox\datasheet-lookup (scripts); SKILL.md lives in the cloud skill, not here
sys.path.insert(0, str(SKILL))
import pdf_crop  # noqa: E402
import pdf_search  # noqa: E402
import pdf_tables  # noqa: E402

CHECK_PDF = SKILL.parent / "check-pdf" / "check_pdf.py"


def run(mod, argv):
    """Run mod.main() in-process with the gate disabled -> (exit code, stdout lines)."""
    buf, code = io.StringIO(), 0
    with mock.patch.object(mod, "gate", lambda *a: None), mock.patch.object(sys, "argv", ["x"] + argv), \
            contextlib.redirect_stdout(buf):
        try:
            mod.main()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
    return code, buf.getvalue().splitlines()


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        doc = pymupdf.open()
        p = doc.new_page()
        p.insert_text((72, 72), "Absolute Maximum Ratings\nsupply voltage 5 V\nESR 10 mOhm")
        p = doc.new_page()  # 100 matching lines -> truncation
        for i in range(100):
            p.insert_text((20, 10 + i * 7.5), f"bulk line {i}", fontsize=5)
        cls.pdf = str(cls.dir / "fixture.pdf")
        doc.save(cls.pdf)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


class Search(Fixture):
    def test_report_line_is_last_on_hit(self):
        code, out = run(pdf_search, [self.pdf, "esr"])
        self.assertEqual(code, 0)
        self.assertRegex(out[-1], r"^REPORT: lines_read=\d+ tables_used=0 images_used=0$")

    def test_report_line_is_last_on_no_match(self):
        code, out = run(pdf_search, [self.pdf, "zzzzz"])
        self.assertEqual(code, 0)
        self.assertTrue(out[0].startswith("no match"))
        self.assertTrue(out[-1].startswith("REPORT:"))

    def test_report_line_is_last_in_page_mode(self):
        code, out = run(pdf_search, [self.pdf, "--page", "1"])
        self.assertEqual(code, 0)
        self.assertTrue(out[-1].startswith("REPORT:"))

    def test_limit_is_60_result_lines_plus_one_note(self):
        code, out = run(pdf_search, [self.pdf, "bulk", "--context", "0"])
        self.assertEqual(code, 0)
        body = out[:-1]  # without REPORT
        self.assertEqual(len(body), 61)
        self.assertIn("more lines cut", body[-1])
        self.assertIn("lines_read=60", out[-1])

    def test_synonym_hit(self):
        _, out = run(pdf_search, [self.pdf, "vcc"])
        self.assertIn("synonym hit: 'supply voltage'", out[0])

    @unittest.skipUnless((SKILL / "SKILL.md").exists(), "SKILL.md is not in the toolbox (skill text lives in the cloud)")
    def test_skill_lists_every_code_synonym(self):
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for grp in pdf_search.SYNONYMS:
            for term in grp:
                self.assertIn(term, skill, term)


class Crop(Fixture):
    def crop(self, *args):
        return run(pdf_crop, [self.pdf, "1", *args, "--out", str(self.dir / "crops")])

    def test_full_page_rejected(self):
        code, _ = self.crop("0", "0", "1", "1")
        self.assertNotEqual(code, 0)

    def test_near_full_page_rejected(self):
        code, _ = self.crop("0", "0", "0.98", "0.98")
        self.assertNotEqual(code, 0)

    def test_partial_box_ok_and_report_last(self):
        code, out = self.crop("0", "0", "1", "0.3")
        self.assertEqual(code, 0)
        self.assertTrue(out[-1].startswith("REPORT:"))
        self.assertTrue(any((self.dir / "crops").glob("*.png")))

    def test_dpi_range(self):
        for dpi in ("99", "201"):
            code, _ = self.crop("0", "0", "1", "0.3", "--dpi", dpi)
            self.assertNotEqual(code, 0, dpi)
        for dpi in ("100", "200"):
            code, _ = self.crop("0", "0", "1", "0.3", "--dpi", dpi)
            self.assertEqual(code, 0, dpi)


HEAD_ROW = ["", "PARAMETER", "TEST CONDITIONS", "MIN", "TYP", "MAX", "UNIT"]
TABLE_ROWS = [["VIN", "Input voltage range", "once started", "2.0", "", "16", "V"],
              ["IOUT", "Output current", "VIN >= 4.5 V", "", "", "2", "A"],
              ["VREF", "Reference", "Tj = 25 C", "1.238 1.25 1.262", "", "", "V"]]


def make_table_pdf(path, rows):
    """One page: a line above the table (table-wide condition) and a ruled table with a TI-style header."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    t = Table([HEAD_ROW] + rows)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    SimpleDocTemplate(str(path), pagesize=A4).build(
        [Paragraph("over VIN = 2V to 16V; Tj = -40C to 125C", getSampleStyleSheet()["Normal"]), Spacer(1, 12), t])


class MdTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        cls.pdf = str(cls.dir / "D07_table.pdf")
        make_table_pdf(cls.pdf, TABLE_ROWS)
        cls.pipe_pdf = str(cls.dir / "D08_pipe.pdf")
        make_table_pdf(cls.pipe_pdf, [["IOUT", "Output | current", "x", "1", "2", "3", "A"]] + TABLE_ROWS[:2])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def md(self, *extra, pdf=None):
        code, out = run(pdf_tables, [pdf or self.pdf, "1", "--md", *extra])
        self.assertEqual(code, 0, out)
        return out

    def test_md_format(self):
        out = self.md()
        self.assertIn("Tablo geneli koşul: over VIN = 2V to 16V; Tj = -40C to 125C", out)
        self.assertIn("| Parametre | Symbol | Condition | MIN | TYP | MAX | UNIT | D07 p. | Crop | Note |", out)
        self.assertIn("|---|---|---|---|---|---|---|---|---|---|", out)
        self.assertTrue(any(x.startswith("| Input voltage range | VIN | once started | 2.0 | not found | 16 | V | PDF p.1 | - |")
                            for x in out), out)
        self.assertTrue(out[-1].startswith("REPORT:"))

    def test_unprinted_cells_are_not_found(self):
        row = next(x for x in self.md("--grep", "Output current") if x.startswith("| Output current"))
        self.assertTrue(row.startswith("| Output current | IOUT | VIN >= 4.5 V | not found | not found | 2 | A | PDF p.1 | - |"), row)

    def test_three_numbers_in_one_min_cell_are_not_split(self):
        # T-018: was "split into min/typ/max by count" (a guess); now three numbers inside ONE column band stay together
        # and are flagged, the reader never decides which one is typ/max.
        row = next(x for x in self.md("--grep", "Reference") if x.startswith("| Reference"))
        self.assertIn("| 1.238 1.25 1.262 | not found | not found | V |", row)
        self.assertIn("[AMBIGUOUS: '1.238 1.25 1.262' is 3 values in one MIN cell", row)

    def test_topic_names_crop(self):
        row = next(x for x in self.md("--grep", "Output current", "--topic", "iout") if x.startswith("| Output current"))
        self.assertIn("| PDF p.1 | D07_p1_iout.png |", row)

    def test_pipe_is_escaped(self):
        row = next(x for x in self.md(pdf=self.pipe_pdf) if "Output" in x and x.startswith("| "))
        self.assertIn("Output \\| current", row)

    def test_without_md_output_unchanged(self):
        code, out = run(pdf_tables, [self.pdf, "1"])
        self.assertEqual(code, 0)
        self.assertTrue(out[1].startswith("table 0 headers: "))
        self.assertIn("PARAMETER=Output current; SYMBOL=IOUT; TEST CONDITIONS=VIN >= 4.5 V; MAX=2; UNIT=A", out)
        self.assertFalse(any(x.startswith("| ") for x in out))

    def test_unit_column_value_is_flagged_not_moved(self):
        pdf = str(self.dir / "D09_shift.pdf")
        make_table_pdf(pdf, [["IOUT", "Output current", "VIN >= 4.5 V", "", "", "", "2 A"],
                             ["IQ", "Quiescent current", "x", "", "", "9", "µA"],
                             ["TC", "Drift", "y", "", "", "5", "mV/°C"],
                             ["EFF", "Efficiency", "z", "", "", "90", "%"]])
        flag = "[VALUE IN UNIT COLUMN: shifted? verify on crop]"
        code, plain = run(pdf_tables, [pdf, "1"])
        self.assertEqual(code, 0)
        shifted = [x for x in plain if "Output current" in x]
        self.assertEqual(len(shifted), 1)
        self.assertIn("UNIT=2 A", shifted[0])          # cell not moved
        self.assertIn(flag, shifted[0])
        self.assertEqual(sum(flag in x for x in plain), 1)  # bare units A/µA/%/mV/°C not flagged
        md = self.md(pdf=pdf)
        row = next(x for x in md if x.startswith("| Output current"))
        self.assertIn("| not found | not found | not found | 2 A | PDF p.1 | - | " + flag + " |", row)
        for name in ("Quiescent", "Drift", "Efficiency"):
            self.assertNotIn(flag, next(x for x in md if x.startswith("| " + name)))

    def test_md_output_passes_check_pdf(self):
        # the merged-cell row (Reference) is AMBIGUOUS and check_pdf rightly refuses it (T-015): leave that row out
        lines = [x for x in self.md() if not x.startswith(("===", "REPORT:")) and "[AMBIGUOUS" not in x]
        (self.dir / "docs").mkdir(exist_ok=True)
        (self.dir / "docs" / "t.md").write_text("# T\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(CHECK_PDF), "docs/t.md"], cwd=self.dir, capture_output=True,
                           text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 missing", r.stdout)


COLS = {"MIN": (250, 300), "TYP": (300, 350), "MAX": (350, 400)}   # header cell x ranges of the geometry fixture
D02 = SKILL.parents[1] / "docs" / "ref" / "D02_LM317.pdf"


def make_span_pdf(path):
    """Ruled table drawn with pymupdf: value cell merged across MIN..MAX (as in TI tables), one parameter with two printed
    lines (second line = continuation row with an empty name), one single-line merged cell, one number on the TYP|MAX edge."""
    doc = pymupdf.open()
    pg = doc.new_page()
    xs = [50, 130, 250, 300, 350, 400, 450]

    def line(x0, y0, x1, y1):
        pg.draw_line((x0, y0), (x1, y1), width=0.7)

    def put(text, x0, y):
        pg.insert_text((x0, y), text, fontsize=8)

    def centre(text, cx, y):
        pg.insert_text((cx - pymupdf.get_text_length(text, fontsize=8) / 2, y), text, fontsize=8)

    for y in (50, 70, 110, 130, 150):
        line(50, y, 450, y)
    line(130, 90, 250, 90)                       # condition column only: the 2nd printed line of the 1st parameter
    for x in (50, 130, 250, 400, 450):
        line(x, 50, x, 150)
    for x in (300, 350):                         # MIN|TYP|MAX separators exist in the header row only
        line(x, 50, x, 70)
    for t, x0 in (("PARAMETER", 55), ("TEST CONDITIONS", 135)):
        put(t, x0, 63)
    for k, (x0, x1) in COLS.items():
        centre(k, (x0 + x1) / 2, 63)
    put("UNIT", 410, 63)
    put("Reference", 55, 93); put("T = 25 C", 135, 83); put("3V <= V <= 40V", 135, 103); put("V", 420, 93)
    centre("1.25", 325, 83)                                                  # line 1: TYP only
    centre("1.2", 275, 103); centre("1.25", 325, 103); centre("1.3", 375, 103)   # line 2: MIN TYP MAX
    put("Adjust current", 55, 123); put("full range", 135, 123); put("uA", 420, 123)
    centre("50", 325, 123); centre("100", 375, 123)                          # TYP and MAX, MIN unprinted
    put("Edge", 55, 143); put("odd", 135, 143); put("mA", 420, 143)
    centre("3.0", 350, 143); centre("4", 375, 143)                           # 3.0 sits on the TYP|MAX edge
    doc.save(str(path))


class SplitByPosition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pdf = str(pathlib.Path(cls.tmp.name) / "D03_span.pdf")
        make_span_pdf(cls.pdf)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, *extra):
        code, out = run(pdf_tables, [self.pdf, "1", "--md", *extra])
        self.assertEqual(code, 0, out)
        return [x for x in out if x.startswith("| ") and "Parametre" not in x]

    def test_two_printed_lines_become_two_rows(self):
        r = self.rows("--grep", "Reference")
        self.assertEqual(len(r), 2, r)
        self.assertIn("| Reference | not found | T = 25 C | not found | 1.25 | not found | V |", r[0])
        self.assertIn("| Reference | not found | 3V <= V <= 40V | 1.2 | 1.25 | 1.3 | V |", r[1])
        self.assertNotIn("CONTINUATION", r[0])
        self.assertIn("[CONTINUATION ROW: name inherited from previous row; verify on crop]", r[1])

    def test_min_unprinted_stays_not_found(self):
        r = self.rows("--grep", "Adjust")
        self.assertEqual(len(r), 1, r)
        self.assertIn("| Adjust current | not found | full range | not found | 50 | 100 | uA |", r[0])

    def test_grep_without_name_still_gets_continuation(self):
        self.assertEqual(len(self.rows("--grep", "reference")), 2)

    def test_unclear_position_keeps_ambiguous(self):
        r = self.rows("--grep", "Edge")
        self.assertEqual(len(r), 1, r)
        self.assertIn("[AMBIGUOUS:", r[0])
        self.assertNotIn("SPLIT BY X", r[0])
        self.assertIn("| not found | not found | 4 | mA |", r[0])           # 3.0 is not put into any column
        self.assertIn("[AMBIGUOUS: '3.0' lies between TYP and MAX", r[0])

    def test_plain_output_lists_both_lines(self):
        code, out = run(pdf_tables, [self.pdf, "1", "--grep", "Reference"])
        self.assertEqual(code, 0)
        self.assertEqual(sum(x.startswith("PARAMETER=Reference") for x in out), 2, out)


@unittest.skipUnless(D02.exists(), "docs/ref/D02_LM317.pdf is not in this project (real-table check)")
class RealLm317(unittest.TestCase):
    def rows(self, grep):
        code, out = run(pdf_tables, [str(D02), "8", "--grep", grep, "--md"])
        self.assertEqual(code, 0, out)
        return [x for x in out if x.startswith("| ") and "Parametre" not in x]

    def test_vref(self):
        r = self.rows("Reference voltage")
        self.assertEqual(len(r), 2, r)
        self.assertIn("| not found | 1.25 | not found | V |", r[0])
        self.assertIn("| 1.2 | 1.25 | 1.3 | V |", r[1])

    def test_iadj(self):
        r = self.rows("Adjustment pin current")[0]
        self.assertIn("| Adjustment pin current | not found | Over full operating temperature range | not found | 50 | 100 | μA |", r)


# ---- T-018: coordinate reader ------------------------------------------------------------------------------------
D01 = SKILL.parents[1] / "docs" / "ref" / "D01_TPS630702.pdf"
D03 = SKILL.parents[1] / "docs" / "ref" / "D03_LM317.pdf"


def draw_table(pg, y0, cols, header, rows):
    """Ruled table drawn with pymupdf at known coordinates. cols = [(x0, x1)] per column, header = [text] per column,
    rows = [(height, [(col, dy, text)])]; text is placed at the column's left edge (+3) or, for numeric columns
    (index >= 1), centred. Full-width row rules and full-height column rules, as in a datasheet."""
    ys = [y0, y0 + 20]
    for h, _ in rows:
        ys.append(ys[-1] + h)
    for y in ys:
        pg.draw_line((cols[0][0], y), (cols[-1][1], y), width=0.7)
    for x in [c[0] for c in cols] + [cols[-1][1]]:
        pg.draw_line((x, y0), (x, ys[-1]), width=0.7)

    def put(ci, y, text):
        x0, x1 = cols[ci]
        w = pymupdf.get_text_length(text, fontsize=8)
        pg.insert_text((x0 + 3 if ci == 0 else (x0 + x1) / 2 - w / 2, y), text, fontsize=8)

    for ci, t in enumerate(header):
        put(ci, y0 + 13, t)
    for r, (h, cells) in enumerate(rows):
        for ci, dy, t in cells:
            put(ci, ys[r + 1] + dy, t)


def make_char_pdf(path):
    """Page with an onsemi-style table (no condition column: name, conditions and sub-lines in one 'Characteristics'
    column, dashes for unprinted cells) and a second 'Rating | Value | Unit' table under it."""
    doc = pymupdf.open()
    pg = doc.new_page()
    cols = [(50, 250), (250, 300), (300, 350), (350, 400), (400, 450)]
    draw_table(pg, 50, cols, ["Characteristics", "Min", "Typ", "Max", "Unit"], [
        (44, [(0, 12, "Load Regulation (Note 3), TA = 25 C"), (0, 24, "VO <= 5 V"), (0, 36, "VO >= 5 V"),
              (1, 24, "-"), (2, 24, "5.0"), (3, 24, "25"), (4, 24, "mV"),
              (1, 36, "-"), (2, 36, "0.1"), (3, 36, "0.5"), (4, 36, "% VO")]),
        (20, [(0, 13, "Temperature Stability"), (1, 13, "-"), (2, 13, "0.7"), (3, 13, "-"), (4, 13, "% VO")]),
        (20, [(0, 13, "Reference Voltage, VI-VO = 3 V"), (1, 13, "1.2"), (2, 13, "1.25"), (3, 13, "1.3"), (4, 13, "V")]),
    ])
    draw_table(pg, 250, [(50, 250), (250, 350), (350, 400)], ["Rating", "Value", "Unit"],
               [(20, [(0, 13, "Input Voltage"), (1, 13, "-0.3 to 40"), (2, 13, "Vdc")])])
    doc.save(str(path))


class CoordinateReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)
        cls.pdf = str(cls.dir / "D04_char.pdf")
        make_char_pdf(cls.pdf)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, table, *extra, pdf=None):
        code, out = run(pdf_tables, [pdf or self.pdf, "1", "--table", str(table), "--md", *extra])
        self.assertEqual(code, 0, out)
        return [x for x in out if x.startswith("| ") and "Parametre" not in x]

    def test_two_tables_on_one_page_are_listed(self):
        code, out = run(pdf_tables, [self.pdf, "1"])
        self.assertEqual(code, 0)
        self.assertEqual(sum(x.startswith("table ") for x in out), 2, out)
        self.assertIn("choose one with --table K", out)

    def test_sub_lines_go_to_their_value_line_and_name_is_split_from_condition(self):
        r = self.rows(0, "--grep", "Load Regulation")
        self.assertEqual(len(r), 2, r)
        self.assertIn("| Load Regulation (Note 3) | not found | TA = 25 C; VO <= 5 V | not found | 5.0 | 25 | mV |", r[0])
        self.assertIn("| Load Regulation (Note 3) | not found | TA = 25 C; VO >= 5 V | not found | 0.1 | 0.5 | % VO |", r[1])
        self.assertIn("[FOOTNOTE: Note 3]", r[0])
        self.assertIn("[CONTINUATION ROW: name inherited from previous row; verify on crop]", r[1])

    def test_dash_cell_is_not_found(self):
        r = self.rows(0, "--grep", "Temperature")[0]
        self.assertIn("| Temperature Stability | not found | not found | not found | 0.7 | not found | % VO |", r)
        self.assertNotIn("AMBIGUOUS", r)

    def test_all_three_printed(self):
        r = self.rows(0, "--grep", "Reference")[0]
        self.assertIn("| Reference Voltage | not found | VI-VO = 3 V | 1.2 | 1.25 | 1.3 | V |", r)

    def test_value_table_has_value_column_not_min_typ_max(self):
        code, out = run(pdf_tables, [self.pdf, "1", "--table", "1", "--md"])
        self.assertIn("| Parametre | Symbol | Condition | VALUE | UNIT | D04 p. | Crop | Note |", out)
        row = next(x for x in out if x.startswith("| Input Voltage"))
        self.assertIn("| not found | not found | -0.3 to 40 | Vdc |", row)

    def test_no_header_falls_back_to_find_tables(self):
        pdf = str(self.dir / "D05_nohead.pdf")
        doc = pymupdf.open()
        pg = doc.new_page()
        draw_table(pg, 50, [(50, 150), (150, 250), (250, 350)], ["A", "B", "C"],
                   [(20, [(0, 13, "x"), (1, 13, "1"), (2, 13, "2")]), (20, [(0, 13, "y"), (1, 13, "3"), (2, 13, "4")])])
        doc.save(pdf)
        code, out = run(pdf_tables, [pdf, "1", "--md"])
        self.assertEqual(code, 0, out)
        self.assertIn("[LEGACY TABLE PATH: no header found]", out)

    def test_bad_glyph_is_flagged_not_guessed(self):
        bands = [("NAME", "N", -1e9, 100), ("MIN", "MIN", 100, 150), ("TYP", "TYP", 150, 200), ("MAX", "MAX", 200, 250),
                 ("UNIT", "UNIT", 250, 1e9)]
        words = [[10, 0, 40, 9, "Drift"], [160, 0, 180, 9, "5"], [260, 0, 270, 9, "\x00ab" + "A"]]
        row = pdf_tables.parse_block(words, bands, False, "", [])[0]
        self.assertEqual(row["unit"], "?A")
        self.assertTrue(any(f.startswith("[BAD GLYPH: control code 0xab") for f in row["flags"]), row["flags"])

    def test_debug_grid_goes_to_a_file(self):
        out_file = self.dir / "dbg.txt"
        code, out = run(pdf_tables, [self.pdf, "1", "--table", "0", "--debug-grid", "--debug-out", str(out_file)])
        self.assertEqual(code, 0)
        txt = out_file.read_text(encoding="utf-8")
        self.assertIn("bands=", txt)
        self.assertIn("Load Regulation", txt)
        self.assertLess(len(out), 15)


@unittest.skipUnless(D03.exists(), "docs/ref/D03_LM317.pdf is not in this project (real-table check)")
class RealOnsemiD03(unittest.TestCase):
    """Expected values come from the page image (T-017 crops), not from the tool."""

    @classmethod
    def setUpClass(cls):
        code, out = run(pdf_tables, [str(D03), "2", "--table", "1", "--md"])
        assert code == 0, out
        cls.rows = [x for x in out if x.startswith("| ") and "Parametre" not in x and not x.startswith("|---")]
        code, out = run(pdf_tables, [str(D03), "2", "--table", "0", "--md"])
        cls.rating = [x for x in out if x.startswith("| ") and "Parametre" not in x]

    def pick(self, name, cond=None):
        return [r for r in self.rows if r.startswith(f"| {name}") and (cond is None or cond in r)]

    def test_load_regulation_four_rows(self):
        r = self.pick("Load Regulation")
        self.assertEqual(len(r), 4, r)
        for row, want in zip(r, ["VO ≤ 5.0 V | not found | 5.0 | 25 | mV", "VO ≥ 5.0 V | not found | 0.1 | 0.5 | % VO",
                                 "VO ≤5.0 V | not found | 20 | 70 | mV", "VO ≥ 5.0 V | not found | 0.3 | 1.5 | % VO"]):
            self.assertIn(want, row)
        self.assertIn("TA = +25 °C", r[0])
        self.assertNotIn("TA = +25 °C", r[2])

    def test_ripple_rejection_two_rows(self):
        r = self.pick("Ripple Rejection")
        self.assertEqual(len(r), 2, r)
        self.assertIn("Without CAdj | not found | 65 | not found | dB", r[0])
        self.assertIn("CAdj = 10 μF | 66 | 80 | not found | dB", r[1])

    def test_max_output_current_two_rows(self):
        r = self.pick("Maximum Output Current")
        self.assertEqual(len(r), 2, r)
        self.assertIn("| 1.5 | 2.2 | not found | A |", r[0])
        self.assertIn("| 0.15 | 0.4 | not found | A |", r[1])

    def test_glyphs_micro_and_delta(self):
        i = self.pick("Adjustment Pin Current |")
        self.assertIn("| IAdj |", i[0])
        self.assertIn("| not found | 50 | 100 | μA |", i[0])
        d = self.pick("Adjustment Pin Current Change")
        self.assertIn("| ΔIAdj |", d[0])
        self.assertIn("| not found | 0.2 | 5.0 | μA |", d[0])

    def test_dashes_are_not_found_and_vref(self):
        self.assertIn("| not found | 0.7 | not found | % VO |", self.pick("Temperature Stability")[0])
        self.assertIn("| 1.2 | 1.25 | 1.3 | V |", self.pick("Reference Voltage")[0])
        self.assertIn("| not found | 0.01 | 0.04 | %/V |", self.pick("Line Regulation", "25 °C")[0])

    def test_value_column_of_maximum_ratings(self):
        r = next(x for x in self.rating if x.startswith("| Input-Output Voltage Differential"))
        self.assertIn("| VI−VO | not found | −0.3 to 40 | Vdc |", r)

    def test_name_symbol_filled_in_every_row_and_no_silent_marker_loss(self):
        for r in self.rows:
            cells = [c.strip() for c in r.strip("|").split(" | ")]
            self.assertNotEqual(cells[0], "not found", r)
            self.assertNotIn("\x02", r)
            self.assertNotIn("\x04", r)
        for r in self.rows:
            if r.startswith("| Thermal Shutdown"):
                continue
            self.assertNotEqual(r.split(" | ")[1], "not found", r)


@unittest.skipUnless(D01.exists(), "docs/ref/D01_TPS630702.pdf is not in this project (real-table check)")
class RealTiD01(unittest.TestCase):
    def test_output_current_only_max_printed(self):
        code, out = run(pdf_tables, [str(D01), "6", "--grep", "Output current", "--md"])
        self.assertEqual(code, 0, out)
        row = next(x for x in out if x.startswith("| Output current"))
        self.assertIn("| IOUT |", row)
        self.assertIn("| not found | not found | 2 | A | PDF p.6 |", row)



# ---- T-021: tree reader (ruled cell tree, split header, indent tree) -----------------------------------------------
def txt(pg, x, y, text, size=8):
    pg.insert_text((x, y), text, fontsize=size)


def hline(pg, x0, x1, y):
    pg.draw_line((x0, y), (x1, y), width=0.7)


def vline(pg, x, y0, y1):
    pg.draw_line((x, y0), (x, y1), width=0.7)


def make_tree_pdf(path, cut_rule_y=145):
    """Condition tree of three levels (Legacy/New > Cond A/B > leaf conditions) with partial rules, a unit cell that
    spans three value lines, and a plain row under it. cut_rule_y: y of the rule between the last two leaves (move it
    onto the value line's text to make the coverage ambiguous)."""
    doc = pymupdf.open()
    pg = doc.new_page()
    for y in (50, 70, 170, 190):
        hline(pg, 50, 490, y)
    for x in (50, 130, 330, 370, 410, 450, 490):
        vline(pg, x, 50, 190)
    vline(pg, 190, 70, 170)
    vline(pg, 250, 70, 170)
    hline(pg, 130, 450, 120)
    hline(pg, 250, 490, 95)
    hline(pg, 250, 450, cut_rule_y)
    for x, t in ((55, "PARAMETER"), (135, "TEST CONDITIONS"), (340, "MIN"), (380, "TYP"), (420, "MAX"), (460, "UNIT")):
        txt(pg, x, 63, t)
    txt(pg, 55, 123, "Load reg")
    for x, y, t in ((135, 98, "Legacy"), (135, 148, "New"), (195, 98, "Cond A"), (195, 148, "Cond B"),
                    (255, 85, "VO<=5"), (255, 110, "VO>=5"), (255, 135, "T=25"), (255, 160, "T=hot")):
        txt(pg, x, y, t)
    for y, vals in ((85, ("", "1", "2")), (110, ("", "3", "4")), (135, ("", "5", "6")), (160, ("", "7", "8"))):
        for x, v in zip((345, 385, 425), vals):
            if v:
                txt(pg, x, y, v)
    txt(pg, 465, 85, "mV")
    txt(pg, 465, 135, "pct")
    txt(pg, 55, 183, "Vref")
    txt(pg, 135, 183, "T=25")
    txt(pg, 385, 183, "1.25")
    txt(pg, 465, 183, "V")
    doc.save(str(path))


def make_split_header_pdf(path):
    """TI ESD layout: VALUE over two sub-columns (Legacy Chip / New Chip), UNIT beside them, symbol | name | condition
    columns without a header, the name and symbol cells span both value rows, a condition wraps after a hyphen."""
    doc = pymupdf.open()
    pg = doc.new_page()
    for y in (50, 90, 150):
        hline(pg, 50, 470, y)
    hline(pg, 330, 430, 64)
    hline(pg, 180, 430, 120)
    for x in (50, 90, 180, 330, 380, 430, 470):
        vline(pg, x, 64 if x in (380,) else 50, 150)
    txt(pg, 360, 60, "VALUE")
    for x, y, t in ((340, 76, "Legacy"), (345, 85, "Chip"), (393, 76, "New"), (393, 85, "Chip"), (445, 80, "UNIT")):
        txt(pg, x, y, t)
    txt(pg, 55, 123, "V(ESD)")
    txt(pg, 95, 117, "Electrostatic")
    txt(pg, 95, 127, "discharge")
    txt(pg, 185, 108, "Human body model")
    txt(pg, 185, 133, "Charged device JESD22-")
    txt(pg, 185, 143, "C101(2)")
    for x, y, t in ((340, 108, "+2500"), (390, 108, "+3000"), (340, 133, "+1000"), (395, 133, "NA"), (445, 123, "V")):
        txt(pg, x, y, t)
    doc.save(str(path))


def make_indent_pdf(path):
    """No row rules inside the block: 'Power Dissipation' (indent 0) > 'Case A' / 'Case B' (indent 1) > value lines."""
    doc = pymupdf.open()
    pg = doc.new_page()
    for y in (50, 70, 170):
        hline(pg, 50, 470, y)
    for x in (50, 250, 300, 400, 470):
        vline(pg, x, 50, 170)
    for x, t in ((55, "Rating"), (255, "Symbol"), (305, "Value"), (405, "Unit")):
        txt(pg, x, 63, t)
    txt(pg, 54, 82, "Power Dissipation")
    txt(pg, 62, 94, "Case A")
    txt(pg, 62, 130, "Case B")
    for y, a, sym, val, unit in ((106, "TA = 25", "PD", "Limited", "W"), (118, "Rth Ambient", "RJA", "65", "C/W"),
                                 (142, "TA = 25", "PD", "Limited", "W"), (154, "Rth Ambient", "RJA", "70", "C/W")):
        txt(pg, 70, y, a)
        txt(pg, 262, y, sym)
        txt(pg, 320, y, val)
        txt(pg, 420, y, unit)
    doc.save(str(path))


class TreeReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pdf(self, name, maker, *a):
        path = str(self.dir / name)
        maker(path, *a)
        return path

    def rows(self, pdf, table=0, *extra):
        code, out = run(pdf_tables, [pdf, "1", "--table", str(table), "--md", *extra])
        self.assertEqual(code, 0, out)
        return [[c.strip() for c in x.strip("|").split(" | ")] for x in out if x.startswith("| ") and "Parametre" not in x]

    def test_three_level_condition_tree_and_unit_rowspan(self):
        r = self.rows(self.pdf("D06_tree.pdf", make_tree_pdf), 0, "--grep", "Load reg")
        self.assertEqual([x[:7] for x in r], [
            ["Load reg", "not found", "Legacy; Cond A; VO<=5", "not found", "1", "2", "mV"],
            ["Load reg", "not found", "Legacy; Cond A; VO>=5", "not found", "3", "4", "pct"],
            ["Load reg", "not found", "New; Cond B; T=25", "not found", "5", "6", "pct"],
            ["Load reg", "not found", "New; Cond B; T=hot", "not found", "7", "8", "pct"]])
        for x in r:
            self.assertNotIn("AMBIGUOUS", x[-1])
        self.assertIn("CONTINUATION ROW", r[1][-1])
        self.assertNotIn("CONTINUATION ROW", r[0][-1])

    def test_plain_row_under_the_tree_is_untouched(self):
        r = self.rows(self.pdf("D06_tree.pdf", make_tree_pdf), 0, "--grep", "Vref")
        self.assertEqual([x[:7] for x in r], [["Vref", "not found", "T=25", "not found", "1.25", "not found", "V"]])
        self.assertEqual(r[0][-1], "")

    def test_rule_cutting_a_value_line_marks_only_the_cells_leaves(self):
        r = self.rows(self.pdf("D06_cut.pdf", make_tree_pdf, 157), 0, "--grep", "Load reg")
        self.assertEqual(len(r), 4, r)
        for x in r[:3]:
            self.assertNotIn("AMBIGUOUS", x[-1], x)
        self.assertIn("[AMBIGUOUS: a rule of the cell", r[3][-1])
        self.assertEqual(r[3][3:7], ["not found", "7", "8", "pct"])      # values themselves are still read

    def test_debug_grid_writes_the_tree_indented(self):
        out_file = self.dir / "tree.txt"
        code, _ = run(pdf_tables, [self.pdf("D06_tree.pdf", make_tree_pdf), "1", "--table", "0", "--debug-grid",
                                   "--debug-out", str(out_file)])
        self.assertEqual(code, 0)
        lines = out_file.read_text(encoding="utf-8").splitlines()
        i = next(k for k, ln in enumerate(lines) if ln.strip() == "tree:")
        tree = [ln[6:] for ln in lines[i + 1:i + 12]]
        self.assertTrue(tree[0].startswith("Load reg"), tree)
        self.assertTrue(tree[1].startswith("  Legacy"), tree)
        self.assertTrue(tree[2].startswith("    Cond A"), tree)
        self.assertTrue(tree[3].startswith("      VO<=5"), tree)
        self.assertTrue(tree[4].startswith("        value line 1:"), tree)

    def test_tree_is_not_printed_to_stdout(self):
        code, out = run(pdf_tables, [self.pdf("D06_tree.pdf", make_tree_pdf), "1", "--table", "0", "--md"])
        self.assertFalse(any("value line" in x or x.strip() == "tree:" for x in out), out)

    def test_split_header_name_block_covers_both_leaves(self):
        r = self.rows(self.pdf("D07_split.pdf", make_split_header_pdf))
        self.assertEqual([x[:6] for x in r], [      # T-023: one column per leaf (was 'Legacy Chip: +2500; New Chip: +3000')
            ["Electrostatic discharge", "V(ESD)", "Human body model", "+2500", "+3000", "V"],
            ["Electrostatic discharge", "V(ESD)", "Charged device JESD22-C101(2)", "+1000", "NA", "V"]])
        self.assertNotIn("AMBIGUOUS", r[0][-1] + r[1][-1])

    def test_split_header_is_found_as_a_table(self):
        code, out = run(pdf_tables, [self.pdf("D07_split.pdf", make_split_header_pdf), "1"])
        self.assertIn("table 0 headers: ['Legacy Chip', 'New Chip', 'UNIT']", out)

    def test_value_word_inside_running_text_is_not_a_header(self):
        doc = pymupdf.open()
        pg = doc.new_page()
        txt(pg, 50, 60, "typical VALUE are given at 25 C")
        txt(pg, 400, 80, "UNIT")
        hline(pg, 40, 500, 90)
        ws = pdf_tables.page_words(pg)
        self.assertEqual(pdf_tables.find_headers(ws, pdf_tables.rule_segments(pg)[0]), [])

    def test_indent_headings_become_name_and_group_condition(self):
        r = self.rows(self.pdf("D09_indent.pdf", make_indent_pdf))
        self.assertEqual([x[:5] for x in r], [
            ["Power Dissipation", "PD", "Case A; TA = 25", "Limited", "W"],
            ["Power Dissipation", "RJA", "Case A; Rth Ambient", "65", "C/W"],
            ["Power Dissipation", "PD", "Case B; TA = 25", "Limited", "W"],
            ["Power Dissipation", "RJA", "Case B; Rth Ambient", "70", "C/W"]])
        for x in r:
            self.assertNotIn("AMBIGUOUS", x[-1])

    def test_indent_reading_gives_up_on_two_names(self):
        ln = lambda x, y, t: [[x, y, x + 40, y + 9, t]]
        vspan = [(30.0, 39.0), (42.0, 51.0)]
        two_roots = [ln(10, 5, "Name A"), ln(10, 18, "Name B"), ln(10, 30, "v1"), ln(10, 42, "v2")]
        self.assertIsNone(pdf_tables.indent_read(two_roots, vspan))
        self.assertIsNone(pdf_tables.indent_read([ln(10, 30, "v1"), ln(10, 42, "v2")], vspan))

    def test_unlabelled_left_columns_are_symbol_name_condition(self):
        words = [[60, 0, 70, 9, "VO"], [110, 0, 150, 9, "Output voltage"], [200, 0, 260, 9, "Human body model, per x"]]
        bands = pdf_tables.left_bands([50, 100, 190, 300], 300, words, [{"kind": "MIN"}, {"kind": "UNIT"}])
        self.assertEqual([b[0] for b in bands], ["SYMBOL", "NAME", "COND"])
        self.assertEqual(bands[1][1], "")                 # no printed label: its comma is not a name/condition separator

    def test_single_unlabelled_column_of_phrases_is_a_name_but_labelled_tables_keep_symbol(self):
        words = [[60, 0, 100, 9, "Input voltage"], [60, 12, 100, 21, "Storage temperature, Tstg"]]
        self.assertEqual(pdf_tables.left_bands([50, 300], 300, words, [{"kind": "MIN"}])[0][0], "NAME")
        self.assertEqual(pdf_tables.left_bands([50, 300], 300, words, [{"kind": "NAME"}, {"kind": "MIN"}])[0][0], "SYMBOL")

    def test_footnote_marker_line_joins_its_word_and_hyphen_wrap_joins_without_space(self):
        w = lambda x0, y0, t: [x0, y0, x0 + 20, y0 + 9, t]
        self.assertEqual(pdf_tables.join_words([w(10, 0, "10mA"), w(60, 14, "(5)"), w(10, 18, "IMAX")]), "10mA IMAX (5)")
        self.assertEqual(pdf_tables.join_words([w(10, 0, "per JESD22-"), w(10, 12, "C101(2)")]), "per JESD22-C101(2)")
        self.assertEqual(pdf_tables.join_words([w(10, 0, "a -"), w(10, 12, "b")]), "a - b")

    def test_footnote_marker_closes_a_condition_inside_a_cell(self):
        w = lambda x0, y0, t: [x0, y0, x0 + 20, y0 + 9, t]
        cell = [w(10, 0, "10mA"), w(40, 0, "(4)"), w(10, 12, "3V"), w(40, 12, "40V")]
        self.assertEqual(pdf_tables.cell_text(cell), "10mA (4); 3V 40V")

    def test_node_tree_nests_by_containment(self):
        cells = [{"x0": 0, "x1": 10, "y0": 0.0, "y1": 100.0, "text": "A", "words": []},
                 {"x0": 10, "x1": 20, "y0": 0.0, "y1": 50.0, "text": "B", "words": []},
                 {"x0": 10, "x1": 20, "y0": 50.0, "y1": 100.0, "text": "C", "words": []},
                 {"x0": 20, "x1": 30, "y0": 0.0, "y1": 100.0, "text": "D", "words": []}]
        vspan = [(10.0, 20.0), (60.0, 70.0)]
        cover = [[0, 1, 3], [0, 2, 3]]
        root, leaves, paths, flags = pdf_tables.build_cell_tree("N", 0.0, 100.0, cells, cover, vspan)
        self.assertEqual(paths, ["A; B; D", "A; C; D"])          # D spans both groups, printed left to right
        self.assertEqual(flags, [[], []])
        self.assertEqual(leaves[0].k, 0)
        self.assertEqual(pdf_tables.tree_lines(root)[0], "N  [y 0.0-100.0]")



# ---- T-023: header tree (horizontal branching) ----------------------------------------------------------------------
LEAF_X = (305, 345, 385, 425, 465, 505)          # x of the six MIN/TYP/MAX words (two groups of three)


def group_table(pg, ly, blocks, top=50):
    """Frame of a header-tree table: full-width rules on top, under the header line (ly + 8) and under every row block;
    column rules between all value columns; leaf header words MIN TYP MAX MIN TYP MAX at baseline ly. blocks = [(y_top,
    y_bottom, name, [(cond, [six values], unit)...])]: the value lines are spread evenly inside the block, a condition
    rule separates them. The group labels above the leaf line are drawn by the caller."""
    hb = ly + 8
    for y in (top, hb) + tuple(b[1] for b in blocks):
        hline(pg, 50, 590, y)
    bottom = blocks[-1][1]
    for x in (50, 130, 300, 540, 590):
        vline(pg, x, top, bottom)
    for x in (340, 380, 420, 460, 500):
        vline(pg, x, hb, bottom)
    txt(pg, 55, ly, "PARAMETER")
    txt(pg, 135, ly, "TEST CONDITIONS")
    for x, t in zip(LEAF_X, ("MIN", "TYP", "MAX") * 2):
        txt(pg, x, ly, t)
    txt(pg, 550, ly, "UNIT")
    for y0, y1, name, lines in blocks:
        n = len(lines)
        txt(pg, 55, (y0 + y1) / 2 + 3, name)
        for k, (cond, vals, unit) in enumerate(lines):
            y = y0 + (y1 - y0) * (k + 0.5) / n + 3
            txt(pg, 135, y, cond)
            for x, v in zip(LEAF_X, vals):
                if v:
                    txt(pg, x, y, v)
            if unit:
                txt(pg, 550, y, unit)
            if k:
                hline(pg, 130, 300, y0 + (y1 - y0) * k / n)


SIX = ["1", "2", "3", "4", "5", "6"]


def make_mtm_groups_pdf(path):
    """(b) MIN TYP MAX in two groups (Legacy chip / New chip, each with its own rule under the label), one UNIT."""
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 92, [(100, 120, "Load reg", [("TJ=25", SIX, "mV")]),
                         (120, 140, "Vref", [("T=25", ["", "1.25", "", "", "", "1.3"], "V")])])
    txt(pg, 331, 62, "Legacy chip")
    txt(pg, 455, 62, "New chip")
    hline(pg, 302, 418, 66)
    hline(pg, 422, 538, 66)
    doc.save(str(path))


def make_three_level_pdf(path):
    """(c) CHIP over everything > 'TA = 25 C' / 'FULL RANGE' over three columns each > MIN TYP MAX."""
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 104, [(112, 132, "Load reg", [("TJ=25", SIX, "mV")])])
    txt(pg, 400, 62, "CHIP")
    hline(pg, 302, 538, 66)
    txt(pg, 333, 90, "TA = 25 C")
    txt(pg, 450, 90, "FULL RANGE")
    hline(pg, 302, 418, 94)
    hline(pg, 422, 538, 94)
    doc.save(str(path))


def make_group_overlap_pdf(path):
    """(d) the rule under 'Legacy chip' runs into the first column of the New chip group (touches MIN of that group
    without covering its centre): the header is unclear, so its columns are flagged."""
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 92, [(100, 120, "Load reg", [("TJ=25", SIX, "mV")])])
    txt(pg, 331, 62, "Legacy chip")
    txt(pg, 455, 62, "New chip")
    hline(pg, 302, 428, 66)
    hline(pg, 432, 538, 66)
    doc.save(str(path))


def make_group_tree_pdf(path):
    """(f) header tree x row tree: one logical row 'Load reg' with two ruled conditions (two value lines), two groups;
    the unit cell spans both value lines and is printed once."""
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 92, [(100, 160, "Load reg", [("T=25", SIX, "mV"),
                                                 ("T=125", ["7", "", "9", "NA", "11", "12"], "")])])
    txt(pg, 331, 62, "Legacy chip")
    txt(pg, 455, 62, "New chip")
    hline(pg, 302, 418, 66)
    hline(pg, 422, 538, 66)
    doc.save(str(path))


def make_no_group_label_pdf(path):
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 92, [(100, 120, "Load reg", [("TJ=25", SIX, "mV")])])
    doc.save(str(path))


GROUP_HEAD = ("| Parametre | Symbol | Condition | Legacy chip / MIN | Legacy chip / TYP | Legacy chip / MAX | New chip / MIN |"
              " New chip / TYP | New chip / MAX | UNIT | D08 p. | Crop | Note |")
NFD = "not found"


class HeaderTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def md(self, name, maker, *extra):
        path = str(self.dir / name)
        maker(path)
        code, out = run(pdf_tables, [path, "1", "--table", "0", "--md", *extra])
        self.assertEqual(code, 0, out)
        rows = [[c.strip() for c in x.strip("|").split(" | ")] for x in out if x.startswith("| ") and "Parametre" not in x]
        head = next(x for x in out if "Parametre" in x)
        return head, rows, out

    def test_value_over_two_sub_labels_makes_two_columns(self):          # (a)
        head, rows, _ = self.md("D08_esd.pdf", make_split_header_pdf)
        self.assertEqual(head, "| Parametre | Symbol | Condition | VALUE / Legacy Chip | VALUE / New Chip | UNIT | D08 p. | Crop | Note |")
        self.assertEqual([r[:6] for r in rows], [
            ["Electrostatic discharge", "V(ESD)", "Human body model", "+2500", "+3000", "V"],
            ["Electrostatic discharge", "V(ESD)", "Charged device JESD22-C101(2)", "+1000", "NA", "V"]])
        self.assertNotIn("Legacy Chip:", " ".join(" ".join(r) for r in rows))   # the 'label: value; label: value' form is gone

    def test_plain_output_names_the_value_columns_by_path(self):
        path = str(self.dir / "D08_esd2.pdf")
        make_split_header_pdf(path)
        _, out = run(pdf_tables, [path, "1", "--table", "0"])
        self.assertTrue(any("VALUE / Legacy Chip=+2500; VALUE / New Chip=+3000; UNIT=V" in x for x in out), out)

    def test_min_typ_max_in_two_groups_with_one_unit(self):              # (b)
        head, rows, _ = self.md("D08_mtm.pdf", make_mtm_groups_pdf)
        self.assertEqual(head, GROUP_HEAD)
        self.assertEqual([r[:10] for r in rows], [
            ["Load reg", NFD, "TJ=25", "1", "2", "3", "4", "5", "6", "mV"],
            ["Vref", NFD, "T=25", NFD, "1.25", NFD, NFD, NFD, "1.3", "V"]])        # unprinted cell of a group = not found
        for r in rows:
            self.assertEqual(r[-1], "", r)

    def test_three_level_header_path_runs_outside_in(self):               # (c)
        head, rows, _ = self.md("D08_three.pdf", make_three_level_pdf)
        cols = [c.strip() for c in head.strip("|").split(" | ")][3:9]
        self.assertEqual(cols, ["CHIP / TA = 25 C / MIN", "CHIP / TA = 25 C / TYP", "CHIP / TA = 25 C / MAX",
                                "CHIP / FULL RANGE / MIN", "CHIP / FULL RANGE / TYP", "CHIP / FULL RANGE / MAX"])
        self.assertEqual(rows[0][:10], ["Load reg", NFD, "TJ=25", "1", "2", "3", "4", "5", "6", "mV"])
        self.assertEqual(rows[0][-1], "")

    def test_label_running_into_the_next_group_is_ambiguous(self):         # (d)
        _, rows, _ = self.md("D08_amb.pdf", make_group_overlap_pdf)
        self.assertIn("[AMBIGUOUS: header 'Legacy chip' spans columns unclearly]", rows[0][-1])
        self.assertEqual(rows[0][3:10], ["1", "2", "3", "4", "5", "6", "mV"])   # the values themselves are still read

    def test_flat_header_is_unchanged(self):                               # (e)
        path = str(self.dir / "D08_flat.pdf")
        make_tree_pdf(path)
        code, out = run(pdf_tables, [path, "1", "--table", "0", "--md", "--grep", "Vref"])
        self.assertEqual(code, 0)
        self.assertIn("| Parametre | Symbol | Condition | MIN | TYP | MAX | UNIT | D08 p. | Crop | Note |", out)
        self.assertIn("| Vref | not found | T=25 | not found | 1.25 | not found | V | PDF p.1 | - |  |", out)
        t = pdf_tables.parse_page(pymupdf.open(path)[0])[0]
        self.assertFalse(t["grouped"])
        self.assertTrue(all(len(lb["path"]) == 1 and lb["amb"] == [] for lb in t["labels"] if "path" in lb))

    def test_header_tree_times_row_tree(self):                             # (f)
        _, rows, _ = self.md("D08_both.pdf", make_group_tree_pdf)
        self.assertEqual([r[:10] for r in rows], [
            ["Load reg", NFD, "T=25", "1", "2", "3", "4", "5", "6", "mV"],
            ["Load reg", NFD, "T=125", "7", NFD, "9", "NA", "11", "12", "mV"]])
        self.assertNotIn("AMBIGUOUS", rows[0][-1] + rows[1][-1])
        self.assertIn("CONTINUATION ROW", rows[1][-1])

    def test_repeated_role_without_a_group_label_is_flagged_not_overwritten(self):
        _, rows, out = self.md("D08_dup.pdf", make_no_group_label_pdf)
        self.assertIn("[AMBIGUOUS: header 'MIN' repeated without a group label", rows[0][-1])
        self.assertIn(" MIN #2 ", next(x for x in out if "Parametre" in x))      # both columns kept apart: no value lost
        self.assertEqual(rows[0][3:10], ["1", "2", "3", "4", "5", "6", "mV"])

    def test_column_keys_roles_and_groups(self):
        lab = lambda kind, *path: {"kind": kind, "text": path[-1], "path": list(path), "amb": []}
        keys, cols, flags = pdf_tables.column_keys(
            [lab("MIN", "Legacy chip", "MIN"), lab("VALUE", "VALUE", "New Chip"), lab("UNIT", "UNIT")], 2)
        self.assertEqual(keys, {2: "MIN:Legacy chip", 3: "VALUE:New Chip"})
        self.assertEqual([c[1] for c in cols], ["Legacy chip / MIN", "VALUE / New Chip"])
        self.assertEqual(flags, [])
        keys, cols, flags = pdf_tables.column_keys([lab("MIN", "MIN"), lab("TYP", "TYP")], 0)
        self.assertEqual((keys, [c[1] for c in cols]), ({0: "MIN", 1: "TYP"}, ["MIN", "TYP"]))


# ---- T-021: expected rows of T-020 (read from the crops, not from the tool) -----------------------------------------
NF = "not found"
ESD_ROWS = [      # T-023: VALUE / Legacy Chip and VALUE / New Chip are two columns
    ["Electrostatic discharge", "V(ESD)", "Human body model (HBM), per ANSI/ESDA/JEDEC JS-001(1)", "±2500", "±3000", "V"],
    ["Electrostatic discharge", "V(ESD)", "Charged device model (CDM), per JEDEC specification JESD22-C101(2)",
     "±1000", "NA", "V"]]
REC_ROWS = [
    ["Output voltage", "VO", NF, "1.25", NF, "37", "V"],
    ["Input-to-output differential voltage", "VI – VO", NF, "3", NF, "40", "V"],
    ["Output current", "IO", NF, "0.01", NF, "1.5", "A"],
    ["Operating virtual junction temperature", "TJ", NF, "0", NF, "125", "°C"]]
ABS_ROWS = [
    ["Input-output voltage differential", NF, NF, "−0.3", NF, "40", "V"],
    ["Storage temperature, Tstg", NF, NF, "−65", NF, "150", "°C"],
    ["Operating virtual junction temperature, TJ (legacy chip)", NF, NF, "−65", NF, "150", "°C"]]
T = "3V ≤ (VIN − VOUT) ≤ 40V(4)"
LOAD_L = "Legacy chip; IO = 10mA to 1500mA, "
EC_ROWS = [      # D02 p8 6.6, after the two Reference voltage rows
    ["Line regulation(2)", NF, f"{T}; TJ = 25°C", NF, "0.01", "0.04", "%/V"],
    ["Line regulation(2)", NF, f"{T}; (over full operating temperature range)", NF, "0.02", "0.07", "%/V"],
    ["Load regulation", NF, LOAD_L + "CADJ = 10μF(3), TJ = 25°C; VO ≤ 5V", NF, NF, "25", "mV"],
    ["Load regulation", NF, LOAD_L + "CADJ = 10μF(3), TJ = 25°C; VO ≥ 5V", NF, "0.1", "0.5", "%VO"],
    ["Load regulation", NF, LOAD_L + "TJ = 0°C to 125°C; VO ≤ 5V", NF, "20", "70", "mV"],
    ["Load regulation", NF, LOAD_L + "TJ = 0°C to 125°C; VO ≥ 5V", NF, "0.3", "1.5", "%VO"],
    ["Load regulation", NF, "New chip; 10mA ≤ IOUT ≤ IMAX (5); TJ = 25°C", NF, "0.1", "0.5", "%VO"],
    ["Load regulation", NF, "New chip; 10mA ≤ IOUT ≤ IMAX (5); (over full operating temperature range)", NF, "0.3", "1.5", "%VO"],
    ["Thermal regulation", NF, "20ms pulse", NF, "0.04", "0.07", "%/W"],
    ["Adjustment pin current", NF, "Over full operating temperature range", NF, "50", "100", "μA"],
    ["Adjustment pin current change", NF,
     "10mA ≤ IOUT ≤ IMAX (4); 3V ≤ (VIN − VOUT) ≤ 40V; Over full operating temperature range", NF, "0.2", "5", "μA"],
    ["Temperature stability", NF, "Legacy chip; TMIN ≤ TJ ≤ TMAX; Over full operating temperature range", NF, "0.7", NF, "%VO"],
    ["Temperature stability", NF, "New chip; TMIN ≤ TJ ≤ TMAX; Over full operating temperature range", NF, "1%", NF, "%VO"],
    ["Minimum load current", NF, "(VIN − VOUT) = 40V; Over full operating temperature range", NF, "3.5", "10", "mA"],
    ["Current limit", NF, "(VIN − VOUT) ≤ 15V; PD < PMAX (3)", "1.5", "2.2", NF, "A"],
    ["Current limit", NF, "(VIN − VOUT) = 40V; PD < PMAX (3), TJ = 25°C", "0.15", "0.4", NF, "A"],
    ["RMS output noise, % of VOUT", NF, "10Hz ≤ f ≤ 10kHz", NF, "0.003", NF, "%"],
    ["Ripple rejection ratio", NF, "Legacy chip; VOUT = 10V, f = 120Hz, CADJ = 0μF(4)", NF, "57", NF, "dB"],
    ["Ripple rejection ratio", NF, "Legacy chip; VOUT = 10V, f = 120Hz, CADJ = 10μF(4)", "62", "64", NF, "dB"],
    ["Ripple rejection ratio", NF, "New chip; VOUT = 10V, f = 120Hz, CADJ = 0μF (over full operating temperature range)", NF, "65", NF, "dB"],
    ["Ripple rejection ratio", NF, "New chip; VOUT = 10V, f = 120Hz, CADJ = 10μF (over full operating temperature range)", "66", "80", NF, "dB"],
    ["Long-term stability", NF, "TJ = 25°C", NF, "0.3", "1", "%/1k hr"]]
POWER_ROWS = [      # D03 p2 Power Dissipation (group headings go to the condition, Thermal Resistance stays a condition)
    ["Power Dissipation", "PD", "Case 221A; TA = +25 °C", "Internally Limited", "W"],
    ["Power Dissipation", "θJA", "Case 221A; Thermal Resistance, Junction-to-Ambient", "65", "°C/W"],
    ["Power Dissipation", "θJC", "Case 221A; Thermal Resistance, Junction-to-Case", "5.0", "°C/W"],
    ["Power Dissipation", "PD", "Case 936 (D2PAK-3); TA = +25 °C", "Internally Limited", "W"],
    ["Power Dissipation", "θJA", "Case 936 (D2PAK-3); Thermal Resistance, Junction-to-Ambient", "70", "°C/W"],
    ["Power Dissipation", "θJC", "Case 936 (D2PAK-3); Thermal Resistance, Junction-to-Case", "5.0", "°C/W"]]
CONT = "[CONTINUATION ROW: name inherited from previous row; verify on crop]"


def real_rows(pdf, page, table, *extra):
    code, out = run(pdf_tables, [str(pdf), str(page), "--table", str(table), "--md", *extra])
    assert code == 0, out
    return [[c.strip() for c in x.strip("|").split(" | ")] for x in out if x.startswith("| ") and "Parametre" not in x]


@unittest.skipUnless(D02.exists(), "docs/ref/D02_LM317.pdf is not in this project (real-table check)")
class RealTreeD02(unittest.TestCase):
    def check(self, got, want, cells):
        """got = md rows (cells..., D02 p., Crop, Note); every row equals want exactly and carries no marker but CONTINUATION."""
        self.assertEqual(len(got), len(want), got)
        for g, w in zip(got, want):
            self.assertEqual(g[:cells], w, g)
            self.assertIn(g[-1], ("", CONT), g)

    def test_esd_name_and_symbol_cover_both_value_lines(self):
        self.check(real_rows(D02, 6, 1), ESD_ROWS, 6)

    def test_header_without_name_labels_splits_symbol_and_name(self):
        self.check(real_rows(D02, 6, 2), REC_ROWS, 7)

    def test_abs_max_names_are_parameters_and_power_dissipation_stays_ambiguous(self):
        got = real_rows(D02, 6, 0)
        self.assertEqual(got[0][:7], ["Power dissipation", NF, NF, NF, NF, "limited", NF])
        self.assertIn("[AMBIGUOUS: 'Internally' lies between MIN and MAX", got[0][-1])
        self.check(got[1:], ABS_ROWS, 7)

    def test_electrical_characteristics_all_rows_without_markers(self):
        got = real_rows(D02, 8, 0)
        self.assertEqual(got[0][:7], ["Reference voltage", NF, "TJ = 25°C", NF, "1.25", NF, "V"])
        self.assertEqual(got[1][:7], ["Reference voltage", NF, "3V ≤ (VIN − VOUT) ≤ 40V, 10mA ≤ IOUT ≤ 1500mA, PD ≤ 20W",
                                      "1.2", "1.25", "1.3", "V"])
        self.check(got[2:], EC_ROWS, 7)
        self.assertEqual(len(got), 2 + len(EC_ROWS))

    def test_page_lists_all_three_tables_on_p6(self):
        code, out = run(pdf_tables, [str(D02), "6"])
        self.assertEqual(sum(x.startswith("table ") for x in out), 3, out)


@unittest.skipUnless(D03.exists(), "docs/ref/D03_LM317.pdf is not in this project (real-table check)")
class RealTreeD03(unittest.TestCase):
    def test_power_dissipation_headings_reach_every_leaf(self):
        got = real_rows(D03, 2, 0, "--grep", "Power Dissipation")
        self.assertEqual([g[:5] for g in got], POWER_ROWS)
        for g in got:
            self.assertIn(g[-1], ("", CONT), g)

    def test_package_table_inches_and_millimeters_are_header_groups(self):
        """T-023: p12 prints INCHES / MILLIMETERS over two MIN MAX pairs; before, the second pair overwrote the first.
        T-024: it is a dimensions table: marked NON-PARAMETER in the plain output, no --md rows."""
        code, out = run(pdf_tables, [str(D03), "12", "--table", "0"])
        self.assertEqual(code, 0, out)
        self.assertIn(pdf_tables.DIM_FLAG, out)
        row = next(x for x in out if x.startswith("DIM=A;"))
        self.assertIn("INCHES / MIN=0.570; INCHES / MAX=0.620; MILLIMETERS / MIN=14.48; MILLIMETERS / MAX=15.75", row)

    def test_package_table_gives_no_md_rows(self):
        code, out = run(pdf_tables, [str(D03), "12", "--table", "0", "--md"])
        self.assertEqual(code, 0, out)
        self.assertIn(pdf_tables.DIM_FLAG, out)
        self.assertFalse(any(x.startswith("| ") for x in out), out)

    def test_other_rows_of_the_same_table_keep_their_reading(self):
        got = real_rows(D03, 2, 0)
        self.assertEqual(got[0][:5], ["Input-Output Voltage Differential", "VI−VO", NF, "−0.3 to 40", "Vdc"])
        self.assertEqual(got[-1][:5], ["Storage Temperature Range", "Tstg", NF, "−65 to +150", "°C"])
        self.assertEqual(len(got), 9)


# ---- T-024: wrapped cell, table name vs common condition, dimension tables -------------------------------------------
def make_wrap_pdf(path, first="VOUT -", second="0.3", ruled=True, rule_between=False, above=()):
    """One row: MIN cell printed on two lines (first / second), MAX '7' on the first line, name and unit once.
    ruled: full-width rules and column rules; rule_between: an extra rule across MIN between the two lines;
    above: text lines printed above the table (section title, common condition)."""
    doc = pymupdf.open()
    pg = doc.new_page()
    for k, t in enumerate(above):
        txt(pg, 50, 14 + 18 * k, t)
    if ruled:
        for y in (50, 70, 110):
            hline(pg, 50, 470, y)
        for x in (50, 130, 250, 300, 350, 400, 470):
            vline(pg, x, 50, 110)
        if rule_between:
            hline(pg, 250, 300, 87.9)
    else:
        hline(pg, 50, 470, 70)
    for x, t in ((55, "PARAMETER"), (135, "TEST CONDITIONS"), (255, "MIN"), (305, "TYP"), (355, "MAX"), (405, "UNIT")):
        txt(pg, x, 63, t)
    txt(pg, 55, 85, "Bias voltage")
    txt(pg, 135, 85, "VIN < VOUT")
    txt(pg, 255, 85, first)
    txt(pg, 255, 97, second)
    txt(pg, 355, 85, "7")
    txt(pg, 405, 85, "V")
    doc.save(str(path))


def make_dimension_pdf(path):
    """Package outline table: DIM column, INCHES / MILLIMETERS over MIN MAX pairs."""
    doc = pymupdf.open()
    pg = doc.new_page()
    group_table(pg, 92, [(100, 120, "A", [("", ["0.570", "", "0.620", "14.48", "", "15.75"], "")])])
    txt(pg, 331, 62, "INCHES")
    txt(pg, 455, 62, "MILLIMETERS")
    hline(pg, 302, 418, 66)
    hline(pg, 422, 538, 66)
    doc.save(str(path))


class WrapAndContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = pathlib.Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def md(self, name, maker, *a, **kw):
        path = str(self.dir / name)
        maker(path, *a, **kw)
        code, out = run(pdf_tables, [path, "1", "--table", "0", "--md"])
        self.assertEqual(code, 0, out)
        rows = [[c.strip() for c in x.strip("|").split(" | ")] for x in out if x.startswith("| ") and "Parametre" not in x]
        return rows, out

    def test_wrapped_min_cell_is_one_value_line_ruled(self):
        rows, _ = self.md("D10_w1.pdf", make_wrap_pdf)
        self.assertEqual([r[:8] for r in rows], [["Bias voltage", NFD, "VIN < VOUT", "VOUT - 0.3", NFD, "7", "V", "PDF p.1"]])
        self.assertEqual(rows[0][-1], "")

    def test_wrapped_min_cell_is_one_value_line_unruled(self):
        rows, _ = self.md("D10_w2.pdf", make_wrap_pdf, ruled=False)
        self.assertEqual([r[3:7] for r in rows], [["VOUT - 0.3", NFD, "7", "V"]])
        self.assertNotIn("AMBIGUOUS", rows[0][-1])

    def test_rule_between_the_lines_keeps_two_value_lines(self):
        rows, _ = self.md("D10_w3.pdf", make_wrap_pdf, rule_between=True)
        self.assertEqual(len(rows), 2, rows)
        self.assertEqual(rows[0][3], "VOUT -")        # not merged: a rule separates them (old reading and flags stay)

    def test_second_line_without_a_dash_before_it_is_not_merged(self):
        rows, _ = self.md("D10_w4.pdf", make_wrap_pdf, first="VOUT", second="0.3")
        self.assertEqual(len(rows), 2, rows)

    def test_name_dash_number_in_one_line_is_one_value(self):
        w = lambda x, t: [x, 0, x + 10, 8, t]
        self.assertTrue(pdf_tables.is_expression([w(0, "VIN"), w(20, "-"), w(40, "0.3")]))
        self.assertTrue(pdf_tables.is_expression([w(0, "VOUT"), w(20, "−"), w(40, "0.3")]))
        self.assertFalse(pdf_tables.is_expression([w(0, "1"), w(20, "2"), w(40, "3")]))
        self.assertFalse(pdf_tables.is_expression([w(0, "VIN"), w(20, "-")]))

    def test_section_title_is_the_table_name_not_a_condition(self):
        _, out = self.md("D10_c1.pdf", make_wrap_pdf, above=("6.2 ESD Ratings",))
        self.assertIn("Tablo: 6.2 ESD Ratings", out)
        self.assertIn("Tablo geneli koşul: not found", out)
        self.assertFalse(any("koşul: 6.2" in x for x in out))

    def test_real_common_condition_is_written_and_title_stays_separate(self):
        _, out = self.md("D10_c2.pdf", make_wrap_pdf,
                         above=("7.5 Electrical Characteristics", "unless otherwise specified, TJ = 25 C"))
        self.assertIn("Tablo: 7.5 Electrical Characteristics", out)
        self.assertIn("Tablo geneli koşul: unless otherwise specified, TJ = 25 C", out)

    def test_page_text_without_condition_words_is_dropped(self):
        _, out = self.md("D10_c3.pdf", make_wrap_pdf, above=("Electrical Characteristics (continued)",))
        self.assertIn("Tablo geneli koşul: not found", out)
        self.assertFalse(any(x.startswith("Tablo:") for x in out))

    def test_dimension_table_is_marked_and_gives_no_md_rows(self):
        rows, out = self.md("D10_dim.pdf", make_dimension_pdf)
        self.assertEqual(rows, [])
        self.assertIn(pdf_tables.DIM_FLAG, out)
        path = str(self.dir / "D10_dim.pdf")
        code, plain = run(pdf_tables, [path, "1", "--table", "0"])
        self.assertIn(pdf_tables.DIM_FLAG, plain)
        self.assertTrue(any("INCHES / MIN=0.570" in x for x in plain), plain)     # plain output stays free

    def test_parameter_tables_are_not_dimension_tables(self):
        path = str(self.dir / "D10_param.pdf")
        make_mtm_groups_pdf(path)
        self.assertFalse(pdf_tables.parse_page(pymupdf.open(path)[0])[0]["dimension"])
        make_wrap_pdf(path)
        self.assertFalse(pdf_tables.parse_page(pymupdf.open(path)[0])[0]["dimension"])


@unittest.skipUnless(D01.exists(), "docs/ref/D01_TPS630702.pdf is not in this project (real-table check)")
class RealT024D01(unittest.TestCase):
    def test_bias_voltage_wrapped_min_cell(self):
        got = real_rows(D01, 7, 0, "--grep", "Maximum bias voltage")
        self.assertEqual([g[:7] for g in got], [
            ["Maximum bias voltage", "VAUX", "VIN ≥VOUT; VIN < 6V", "VIN - 0.3", NF, "7", "V"],
            ["Maximum bias voltage", "VAUX", "VIN < VOUT", "VOUT - 0.3", NF, "7", "V"]])
        self.assertEqual(got[0][-1], "")
        self.assertEqual(got[1][-1], CONT)

    def test_esd_title_is_not_a_condition(self):
        code, out = run(pdf_tables, [str(D01), "4", "--table", "1", "--md"])
        self.assertIn("Tablo: 7.2 ESD Ratings", out)
        self.assertIn("Tablo geneli koşul: not found", out)

    def test_electrical_characteristics_condition_is_kept(self):
        code, out = run(pdf_tables, [str(D01), "7", "--table", "0", "--md", "--grep", "soft-start"])
        self.assertTrue(any(x.startswith("Tablo geneli koşul: over VIN = 2V to 16V") for x in out), out)


@unittest.skipUnless(D02.exists(), "docs/ref/D02_LM317.pdf is not in this project (real-table check)")
class RealT024D02(unittest.TestCase):
    def test_esd_title_is_not_a_condition(self):
        code, out = run(pdf_tables, [str(D02), "6", "--table", "1", "--md"])
        self.assertIn("Tablo: 6.2 ESD Ratings", out)
        self.assertIn("Tablo geneli koşul: not found", out)


if __name__ == "__main__":
    unittest.main()

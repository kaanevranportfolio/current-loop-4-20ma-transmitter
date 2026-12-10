"""T-027 intake tests: --family writes `parts` to the registry; no real registry, docs\\ref or network is touched (every
path is patched to a temp project). Run: python -m pytest toolbox\\datasheet-intake\\tests -q"""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import pymupdf

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import intake  # noqa: E402


def make_pdf(path, text="LM217, LM317 adjustable regulators\nDS0433 - Rev 22 - December 2021"):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text, fontsize=10)
    doc.save(str(path))


class Intake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "docs" / "ref").mkdir(parents=True)
        self.ref = self.root / "docs" / "ref"
        self.reg = self.root / "reg.json"
        self.patches = [mock.patch.object(intake, "ROOT", self.root), mock.patch.object(intake, "REF", self.ref),
                        mock.patch.object(intake, "INDEX", self.ref / "INDEX.md"),
                        mock.patch.object(intake, "REGISTRY", self.reg)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def run_intake(self, *argv):
        out, err, code = io.StringIO(), io.StringIO(), 0
        with mock.patch.object(sys, "argv", ["intake.py", *argv]), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            try:
                intake.main()
            except SystemExit as e:
                code = e.code or 0
        return code, out.getvalue(), err.getvalue()

    def registry(self):
        return json.loads(self.reg.read_text(encoding="utf-8"))

    def test_family_is_registered_as_parts(self):
        src = self.root / "st.pdf"
        make_pdf(src)
        code, out, _ = self.run_intake("--item", f"LM317={src}", "--family", "LM217,LM317")
        self.assertEqual(code, 0, out)
        e = self.registry()["D01_LM317.pdf"]
        self.assertEqual(e["parts"], ["LM217", "LM317"])
        self.assertEqual(e["part"], "LM317")
        self.assertIn("aile: LM217, LM317", out)
        self.assertTrue((self.ref / "D01_LM317.pdf").exists())

    def test_without_family_the_item_alone_is_the_device(self):
        src = self.root / "one.pdf"
        make_pdf(src)
        code, _, _ = self.run_intake("--item", f"LM317={src}")
        self.assertEqual(code, 0)
        self.assertEqual(self.registry()["D01_LM317.pdf"]["parts"], ["LM317"])

    def test_item_must_be_in_family(self):
        src = self.root / "st.pdf"
        make_pdf(src)
        code, _, err = self.run_intake("--item", f"LM317={src}", "--family", "LM217,LM337")
        self.assertEqual(code, 2)
        self.assertIn("not in --family", err)
        self.assertFalse(self.reg.exists())

    def test_family_with_duplicate_is_refused(self):
        code, _, err = self.run_intake("--item", "LM317=x.pdf", "--family", "LM317,lm317")
        self.assertEqual(code, 2)
        self.assertIn("twice", err)

    def test_loose_ds_file_in_ref_is_adopted_not_skipped(self):
        # T-026 finding: the sha256 scan matched `D*_*.pdf`, so DS_lm217.pdf (same bytes) made intake SKIP itself
        loose = self.ref / "DS_lm217.pdf"
        make_pdf(loose)
        code, out, _ = self.run_intake("--item", f"LM317={loose}", "--family", "LM217,LM317")
        self.assertEqual(code, 0, out)
        self.assertIn("OK     LM317 -> D01_LM317.pdf", out)
        self.assertTrue((self.ref / "D01_LM317.pdf").exists())
        self.assertFalse(loose.exists())                                   # adopted: the renamed copy replaces it

    def test_registered_duplicate_is_still_skipped(self):
        src = self.root / "a.pdf"
        make_pdf(src)
        self.run_intake("--item", f"LM317={src}")
        code, out, _ = self.run_intake("--item", f"LM317={src}")
        self.assertEqual(code, 0)
        self.assertIn("SKIP   LM317: already in the library as D01_LM317.pdf", out)

    def test_subdir_registers_in_place_without_rename_or_part_check(self):
        # T-038: reference documents in docs\ref\academic keep their names; nothing moved, renamed or deleted; D01-D04 untouched
        acad = self.ref / "academic"
        acad.mkdir()
        doc = acad / "my_tutorial.pdf"
        make_pdf(doc, "SPICE tutorial\nRevised May 2023")
        before = doc.read_bytes()
        code, out, _ = self.run_intake("--subdir", "academic", "--item", f"Spice-Tutorial={doc}")
        self.assertEqual(code, 0, out)
        self.assertIn("OK     Spice-Tutorial -> my_tutorial.pdf", out)
        self.assertEqual(doc.read_bytes(), before)
        self.assertEqual([p.name for p in acad.glob("*.pdf")], ["my_tutorial.pdf"])
        e = self.registry()["my_tutorial.pdf"]
        self.assertEqual((e["part"], e["require"], e["status"], "revision" in e), ("Spice-Tutorial", [], "UNVERIFIED", False))
        self.assertIn("| my_tutorial.pdf | Spice-Tutorial |", (acad / "INDEX.md").read_text(encoding="utf-8"))
        self.assertFalse((self.ref / "INDEX.md").exists())                  # the main library index is not touched
        code, out, _ = self.run_intake("--subdir", "academic", "--item", f"Spice-Tutorial={doc}")
        self.assertIn("SKIP   Spice-Tutorial", out)                          # second run: already registered

    def test_subdir_refuses_family_and_odd_folder_names(self):
        self.assertEqual(self.run_intake("--subdir", "..", "--item", "X=y.pdf")[0], 2)
        self.assertEqual(self.run_intake("--subdir", "a", "--family", "A,B", "--item", "A=y.pdf")[0], 2)


if __name__ == "__main__":
    unittest.main()

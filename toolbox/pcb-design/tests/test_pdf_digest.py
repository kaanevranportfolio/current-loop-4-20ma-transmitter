#!/usr/bin/env python3
"""Offline unit tests for pdf_digest.py."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pdf_digest  # noqa: E402


def _make_synthetic_pdf(path: Path) -> None:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "ESP32-S3 Hardware Design Guidelines\nRev 1.4\n1.1 PCB Layout Guidelines\nKeep USB D+ and D- impedance at 90 ohm.\n1")
    p2 = doc.new_page()
    long_lines = ["2.1 Ground Pour and Via Stitching", "Figure 1. USB Differential Pair Layout"] + [f"Line {i}: decoupling capacitor placement" for i in range(1, 68)]
    p2.insert_text((72, 40), "\n".join(long_lines), fontsize=8)
    p2.insert_text((72, 810), "2", fontsize=10)
    doc.set_toc([[1, "1.1 PCB Layout Guidelines", 1], [1, "2.1 Ground Pour and Via Stitching", 2]])
    doc.save(str(path))
    doc.close()


class TestPdfDigest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.src_pdf = self.root / "esp32_guide.pdf"
        _make_synthetic_pdf(self.src_pdf)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pdf_digest.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_intake_ref_and_duplicate_and_reject(self) -> None:
        ref_dir = self.root / "docs" / "ref"
        reg_path = self.root / "doc_registry.json"
        reg_path.write_text('{"documents": {}}', encoding="utf-8")

        rc, out, _ = self._run(["intake-ref", str(self.src_pdf), "--id", "ESP32_HW", "--out", str(ref_dir), "--registry", str(reg_path)])
        self.assertEqual(rc, 0)
        self.assertIn("D01", out)
        self.assertTrue((ref_dir / "D01_ESP32_HW.pdf").is_file())
        self.assertIn("ESP32-S3 Hardware Design Guidelines", (ref_dir / "INDEX.md").read_text(encoding="utf-8"))

        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        self.assertEqual(reg["documents"]["D01"]["require"], ["ESP32-S3 Hardware Design Guidelines"])

        # Duplicate SHA-256 -> SKIP
        rc2, out2, _ = self._run(["intake-ref", str(self.src_pdf), "--id", "ESP32_DUP", "--out", str(ref_dir)])
        self.assertEqual(rc2, 0)
        self.assertIn("SKIP:", out2)

        # Non-PDF -> REJECT (exit 3)
        bad_file = self.root / "not_a_pdf.pdf"
        bad_file.write_text("<html>not a pdf</html>", encoding="utf-8")
        rc3, _, err3 = self._run(["intake-ref", str(bad_file), "--out", str(ref_dir)])
        self.assertEqual(rc3, 3)
        self.assertIn("REJECT:", err3)

    def test_map_search_read_limits(self) -> None:
        rc_m, out_m, _ = self._run(["map", str(self.src_pdf)])
        self.assertEqual(rc_m, 0)
        self.assertIn("PCB Layout Guidelines", out_m)
        self.assertIn("Figure 1.", out_m)
        self.assertIn("REPORT: lines_read=", out_m)

        rc_s, out_s, _ = self._run(["search", str(self.src_pdf), "decoupling", "--context", "0"])
        self.assertEqual(rc_s, 0)
        self.assertIn("=== PDF p.2 (printed p.2) ===", out_s)
        self.assertIn("more lines cut", out_s)
        self.assertIn("REPORT: lines_read=60", out_s)

        rc_r, out_r, _ = self._run(["read", str(self.src_pdf), "--page", "2", "--from", "1", "--to", "100"])
        self.assertEqual(rc_r, 0)
        self.assertIn("REPORT: lines_read=60", out_r)

    def test_crop_bounds_and_full_page_guard(self) -> None:
        crops = self.root / "crops"
        rc_ok, out_ok, _ = self._run(["crop", str(self.src_pdf), "1", "0.1", "0.1", "0.5", "0.5", "--dpi", "150", "--topic", "layout", "--doc", "D01", "--out", str(crops)])
        self.assertEqual(rc_ok, 0)
        self.assertTrue((crops / "D01_p1_layout.png").is_file())
        self.assertIn("REPORT: lines_read=0 tables_used=0 images_used=1", out_ok)

        # Full page >= 95% must fail
        rc_full, _, err_full = self._run(["crop", str(self.src_pdf), "1", "0.0", "0.0", "1.0", "1.0", "--out", str(crops)])
        self.assertNotEqual(rc_full, 0)
        self.assertIn("95%", err_full)

        # Out-of-range DPI must fail
        rc_dpi, _, _ = self._run(["crop", str(self.src_pdf), "1", "0.1", "0.1", "0.5", "0.5", "--dpi", "300", "--out", str(crops)])
        self.assertNotEqual(rc_dpi, 0)


if __name__ == "__main__":
    unittest.main()

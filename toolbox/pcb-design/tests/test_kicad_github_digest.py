#!/usr/bin/env python3
"""Offline unit tests for kicad_github_digest.py."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import kicad_github_digest  # noqa: E402

SAMPLE_PCB = """(kicad_pcb (version 20240108) (generator "pcbnew")
  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
  )
  (setup
    (stackup
      (layer "F.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 1" (type "core") (thickness 1.53) (material "FR4") (epsilon_r 4.5))
      (layer "B.Cu" (type "copper") (thickness 0.035))
    )
  )
  (net 0 "")
  (net 1 "GND")
  (net 2 "+3V3")
  (net 3 "USB_DP")
  (footprint "Package_QFN:QFN-48" (layer "F.Cu") (at 10.0 10.0)
    (property "Reference" "U1")
    (property "Value" "ESP32-S3")
    (pad "1" smd rect (at -2.0 0.0) (size 0.5 0.3) (layers "F.Cu") (net 2 "+3V3"))
    (pad "49" smd rect (at 0.0 0.0) (size 3.0 3.0) (layers "F.Cu") (net 1 "GND"))
  )
  (footprint "Capacitor_SMD:C_0603" (layer "F.Cu") (at 6.5 10.0)
    (property "Reference" "C1")
    (property "Value" "100nF")
    (pad "1" smd rect (at 0.75 0.0) (size 0.8 0.8) (layers "F.Cu") (net 2 "+3V3"))
    (pad "2" smd rect (at -0.75 0.0) (size 0.8 0.8) (layers "F.Cu") (net 1 "GND"))
  )
  (segment (start 8.0 10.0) (end 7.25 10.0) (width 0.30) (layer "F.Cu") (net 2))
  (via (at 9.5 10.0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (via (at 10.5 10.0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (zone (net 1) (net_name "GND") (layer "B.Cu")
    (connect_pads (clearance 0.25))
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.35))
    (polygon (pts (xy 0 0) (xy 20 0) (xy 20 20) (xy 0 20)))
  )
)
"""


class TestKicadGithubDigest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pcb = self.root / "board.kicad_pcb"
        self.pro = self.root / "board.kicad_pro"
        self.pcb.write_text(SAMPLE_PCB, encoding="utf-8")
        self.pro.write_text(
            json.dumps({"net_settings": {"classes": [{"name": "Default", "track_width": 0.25, "clearance": 0.2, "via_diameter": 0.6, "via_drill": 0.3}]}}),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = kicad_github_digest.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_overview(self) -> None:
        rc, out, _ = self._run(["overview", str(self.pcb)])
        self.assertEqual(rc, 0)
        self.assertIn("Stackup defined: YES", out)
        self.assertIn("1.530 mm", out)
        self.assertIn("Default: w=0.25", out)
        self.assertLessEqual(len(out.splitlines()), 60)

    def test_around(self) -> None:
        rc, out, _ = self._run(["around", str(self.pcb), "--target", "U1", "--radius-mm", "10"])
        self.assertEqual(rc, 0)
        self.assertIn("AROUND U1 (ESP32-S3)", out)
        self.assertIn("*C1 (100nF)", out)
        self.assertIn("2 via(s)", out)
        self.assertIn("thermal_gap=0.3 mm", out)
        self.assertLessEqual(len(out.splitlines()), 80)


if __name__ == "__main__":
    unittest.main()

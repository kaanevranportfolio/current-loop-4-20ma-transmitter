#!/usr/bin/env python3
"""Offline unit tests for kicad_layout_audit.py (PASS & FAIL scenarios)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import kicad_layout_audit  # noqa: E402

PASS_PCB = """(kicad_pcb (version 20240108) (generator "pcbnew")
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
  (net 4 "USB_DN")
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
  (segment (start 10.0 2.0) (end 30.0 2.0) (width 0.38) (layer "F.Cu") (net 3))
  (segment (start 10.0 2.53) (end 30.0 2.53) (width 0.38) (layer "F.Cu") (net 4))
  (via (at 9.5 10.0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (via (at 10.5 10.0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (via (at 10.0 9.5) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (via (at 10.0 10.5) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (via (at 5.5 10.0) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (via (at 12.0 1.2) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
  (zone (net 1) (net_name "GND") (layer "B.Cu")
    (filled_polygon (layer "B.Cu") (pts (xy 0 0) (xy 40 0) (xy 40 20) (xy 0 20)))
  )
  (zone (net 1) (net_name "GND") (layer "F.Cu")
    (filled_polygon (layer "F.Cu") (pts (xy 8 0) (xy 32 0) (xy 32 1.61) (xy 8 1.61)))
  )
)
"""

FAIL_PCB = """(kicad_pcb (version 20240108) (generator "pcbnew")
  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
  )
  (net 0 "")
  (net 1 "GND")
  (net 2 "+3V3")
  (net 3 "USB_DP")
  (net 4 "USB_DN")
  (footprint "Package_QFN:QFN-48" (layer "F.Cu") (at 10.0 10.0)
    (property "Reference" "U1")
    (property "Value" "ESP32-S3")
    (pad "49" smd rect (at 0.0 0.0) (size 3.0 3.0) (layers "F.Cu") (net 1 "GND"))
  )
  (footprint "Capacitor_SMD:C_0603" (layer "B.Cu") (at 25.0 10.0)
    (property "Reference" "C1")
    (property "Value" "100nF")
    (pad "1" smd rect (at 0.0 0.0) (size 0.8 0.8) (layers "B.Cu") (net 2 "+3V3"))
  )
  (segment (start 10.0 2.0) (end 30.0 2.0) (width 0.20) (layer "F.Cu") (net 3))
  (segment (start 10.0 4.0) (end 20.0 4.0) (width 0.20) (layer "F.Cu") (net 4))
  (zone (net 1) (net_name "GND") (layer "B.Cu")
    (filled_polygon (layer "B.Cu") (pts (xy 0 5) (xy 15 5) (xy 15 20) (xy 0 20)))
  )
  (zone (net 1) (net_name "GND") (layer "F.Cu")
    (filled_polygon (layer "F.Cu") (pts (xy 8 1.0) (xy 32 1.0) (xy 32 1.85) (xy 8 1.85)))
  )
)
"""

CONSTRAINTS = {
    "rules": [
        {"id": "STK-01", "type": "stackup_defined", "source": "[G]"},
        {"id": "PAD-01", "type": "pad_to_pad_distance", "ref_a": "U1", "ref_b": "C1", "max_mm": 3.0, "same_layer": True, "source": "[K]"},
        {"id": "THM-01", "type": "thermal_pad_vias", "ref": "U1", "pad": "49", "min_count": 4, "source": "[K]"},
        {"id": "USB-01", "type": "diff_pair_geometry", "net_p": "USB_DP", "net_n": "USB_DN", "min_width_mm": 0.35, "max_width_mm": 0.45, "min_gap_mm": 0.14, "max_gap_mm": 0.22, "max_skew_mm": 1.27, "source": "[K: TI SPRAAR7J]"},
        {"id": "RET-01", "type": "return_path_and_pour_scan", "net": "USB_DP", "coplanar_threshold_mm": 0.6, "max_ref_missing_mm": 0.0, "check_floating_islands": True, "source": "[S: T-021]"},
        {"id": "ZCL-01", "type": "zone_clearance_to_net", "net": "USB_DP", "min_gap_mm": 0.15, "source": "[S: T-020]"},
    ]
}


class TestKicadLayoutAudit(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = self.root / "layout_constraints.json"
        self.cfg.write_text(json.dumps(CONSTRAINTS), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_pass_board(self) -> None:
        pcb = self.root / "pass.kicad_pcb"
        out_md = self.root / "pass_audit.md"
        pcb.write_text(PASS_PCB, encoding="utf-8")

        rc = kicad_layout_audit.main([str(pcb), "--constraints", str(self.cfg), "--out", str(out_md)])
        self.assertEqual(rc, 0, msg=out_md.read_text(encoding="utf-8"))
        report = out_md.read_text(encoding="utf-8")
        self.assertIn("0 FAIL", report)
        self.assertIn("| Kural ID | Kaynak | Hedef Limit | KiCad Ölçümü | Koordinat | Crop | PASS/FAIL |", report)

    def test_fail_board_catches_all_traps(self) -> None:
        pcb = self.root / "fail.kicad_pcb"
        out_md = self.root / "fail_audit.md"
        pcb.write_text(FAIL_PCB, encoding="utf-8")

        rc = kicad_layout_audit.main([str(pcb), "--constraints", str(self.cfg), "--out", str(out_md)])
        self.assertEqual(rc, 1)
        report = out_md.read_text(encoding="utf-8")
        by_id = {}
        for ln in report.splitlines():
            if ln.startswith("| ") and not ln.startswith("| Kural ID"):
                parts = [p.strip() for p in ln.strip("|").split("|")]
                if len(parts) >= 7:
                    by_id[parts[0]] = parts[6]

        for expected_fail in ("STK-01", "PAD-01", "THM-01", "USB-01", "RET-01", "RET-01-FLOAT", "ZCL-01"):
            self.assertEqual(by_id.get(expected_fail), "FAIL", msg=f"{expected_fail} should FAIL:\n{report}")


if __name__ == "__main__":
    unittest.main()

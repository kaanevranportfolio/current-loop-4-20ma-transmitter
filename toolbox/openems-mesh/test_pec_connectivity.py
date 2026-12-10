#!/usr/bin/env python3
"""Unit tests for toolbox/openems-mesh/pec_connectivity.py."""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import json
import sys
import tempfile
import unittest
from pathlib import Path

import vtk

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pec_connectivity


def _rect_pts(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _write_synth_json(path: Path) -> Path:
    data = {
        "units": "mm",
        "copper_layers": {
            "B.Cu": {"z": 0.0, "t": 0.035, "side": "bottom"},
            "F.Cu": {"z": 1.53, "t": 0.035, "side": "top"},
        },
        "polygons": [
            # SIG1 pad1 (0..1, 0..1), trace (1..4, 0.2..0.8), pad2 (4..5, 0..1)
            {"net": "/SIG1", "kind": "pad", "layer": "F.Cu", "src": "J1.1", "pts": _rect_pts(0, 0, 1, 1)},
            {"net": "/SIG1", "kind": "segment", "layer": "F.Cu", "src": "seg1", "pts": _rect_pts(1, 0.2, 4, 0.8)},
            {"net": "/SIG1", "kind": "pad", "layer": "F.Cu", "src": "U1.1", "pts": _rect_pts(4, 0, 5, 1)},
            # SIG2 pad1 (0..1, 2..3), trace (1..4, 2.2..2.8), pad2 (4..5, 2..3)
            {"net": "/SIG2", "kind": "pad", "layer": "F.Cu", "src": "J1.2", "pts": _rect_pts(0, 2, 1, 3)},
            {"net": "/SIG2", "kind": "segment", "layer": "F.Cu", "src": "seg2", "pts": _rect_pts(1, 2.2, 4, 2.8)},
            {"net": "/SIG2", "kind": "pad", "layer": "F.Cu", "src": "U1.2", "pts": _rect_pts(4, 2, 5, 3)},
            # F.Cu GND zone at y = 3.3..5.0 (0.3 mm gap from SIG2 y=3.0)
            {"net": "GND", "kind": "zone", "layer": "F.Cu", "src": "gnd_f", "pts": _rect_pts(0, 3.3, 5, 5.0)},
            # B.Cu GND plane
            {"net": "GND", "kind": "zone", "layer": "B.Cu", "src": "gnd_b", "pts": _rect_pts(0, 0, 5, 5.0)},
        ],
        "vias": [
            {"x": 2.5, "y": 4.0, "r_drill": 0.15, "r_pad": 0.30, "z0": 0.0, "z1": 1.53, "layers": ["F.Cu", "B.Cu"], "net": "GND", "src": "via_gnd"},
        ],
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def _write_vtp(path: Path, edges_mm: list[tuple[tuple[float, float, float], tuple[float, float, float]]]) -> Path:
    pts = vtk.vtkPoints()
    lines = vtk.vtkCellArray()
    for p1, p2 in edges_mm:
        i1 = pts.InsertNextPoint(p1[0] / 1000.0, p1[1] / 1000.0, p1[2] / 1000.0)
        i2 = pts.InsertNextPoint(p2[0] / 1000.0, p2[1] / 1000.0, p2[2] / 1000.0)
        line = vtk.vtkLine()
        line.GetPointIds().SetId(0, i1)
        line.GetPointIds().SetId(1, i2)
        lines.InsertNextCell(line)
    pd = vtk.vtkPolyData()
    pd.SetPoints(pts)
    pd.SetLines(lines)
    w = vtk.vtkXMLPolyDataWriter()
    w.SetFileName(str(path))
    w.SetInputData(pd)
    w.Write()
    return path


def _base_edges() -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    return [
        # SIG1 continuous along y=0.5, z=1.53
        ((0.5, 0.5, 1.53), (2.5, 0.5, 1.53)),
        ((2.5, 0.5, 1.53), (4.5, 0.5, 1.53)),
        # SIG2 continuous along y=2.5, z=1.53 (with vertex at (4.5, 3.0, 1.53) on pad edge)
        ((0.5, 2.5, 1.53), (2.5, 2.5, 1.53)),
        ((2.5, 2.5, 1.53), (4.5, 2.5, 1.53)),
        ((4.5, 2.5, 1.53), (4.5, 3.0, 1.53)),
        # GND F.Cu + B.Cu + via
        ((2.5, 3.3, 1.53), (4.5, 3.3, 1.53)),
        ((4.5, 3.3, 1.53), (2.5, 4.0, 1.53)),
        ((2.5, 4.0, 1.53), (2.5, 4.0, 0.0)),
        ((2.5, 4.0, 0.0), (0.5, 0.5, 0.0)),
    ]


class PecConnectivityTests(unittest.TestCase):
    def test_clean_board_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            jp = _write_synth_json(tdir / "board.json")
            vp = _write_vtp(tdir / "clean.vtp", _base_edges())
            rc = pec_connectivity.main([str(vp), str(jp)])
            self.assertEqual(rc, 0)

    def test_single_bridge_short_with_coords(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            jp = _write_synth_json(tdir / "board.json")
            edges = _base_edges() + [
                # Bridge edge across 0.30 mm gap (y=3.0 -> y=3.3) at x=4.5
                ((4.5, 3.0, 1.53), (4.5, 3.3, 1.53)),
            ]
            vp = _write_vtp(tdir / "short.vtp", edges)
            rc = pec_connectivity.main([str(vp), str(jp)])
            self.assertEqual(rc, 1)
            rep = pec_connectivity.analyze_connectivity(vp, jp)
            self.assertEqual(len(rep["shorts"]), 1)
            self.assertEqual(rep["shorts"][0]["nets"], ["/SIG2", "GND"])
            self.assertGreaterEqual(rep["shorts"][0]["bridge_edges_count"], 1)
            br = rep["shorts"][0]["bridge_edges_sample"][0]
            self.assertEqual(br["layer"], "F.Cu")
            self.assertAlmostEqual(br["p1"][0], 4.5, places=3)

    def test_open_trace_missing_edge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            jp = _write_synth_json(tdir / "board.json")
            # Drop middle connection of SIG1 so J1.1 and U1.1 are disconnected
            edges = [
                ((0.5, 0.5, 1.53), (1.0, 0.5, 1.53)),
                ((4.0, 0.5, 1.53), (4.5, 0.5, 1.53)),
                ((0.5, 2.5, 1.53), (4.5, 2.5, 1.53)),
                ((2.5, 4.0, 1.53), (2.5, 4.0, 0.0)),
            ]
            vp = _write_vtp(tdir / "open.vtp", edges)
            rc = pec_connectivity.main([str(vp), str(jp)])
            self.assertEqual(rc, 1)
            rep = pec_connectivity.analyze_connectivity(vp, jp)
            sig1 = [n for n in rep["nets"] if n["net"] == "/SIG1"][0]
            self.assertEqual(sig1["status"], "FAIL")
            self.assertEqual(sig1["kind"], "OPEN")


if __name__ == "__main__":
    unittest.main(verbosity=2)

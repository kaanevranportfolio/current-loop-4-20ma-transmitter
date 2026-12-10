#!/usr/bin/env python3
"""Unit tests for toolbox/openems-mesh/mesh_budget.py and mesh_convergence.py."""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mesh_budget
import mesh_convergence


def _write_csx_xml(
    path: Path,
    xlines: list[float],
    ylines: list[float],
    zlines: list[float],
    boxes: list[tuple[str, str, tuple[float, float, float], tuple[float, float, float], dict[str, str] | None]] | None = None,
) -> Path:
    boxes = boxes or []
    prop_xml: list[str] = []
    for tag, name, p1, p2, attrs in boxes:
        attr_str = " ".join(f'{k}="{v}"' for k, v in (attrs or {}).items())
        attr_part = f" {attr_str}" if attr_str else ""
        prop_xml.append(
            f'      <{tag} Name="{name}"{attr_part}>\n'
            f'        <Primitives>\n'
            f'          <Box Priority="999">\n'
            f'            <P1 X="{p1[0]}" Y="{p1[1]}" Z="{p1[2]}"/>\n'
            f'            <P2 X="{p2[0]}" Y="{p2[1]}" Z="{p2[2]}"/>\n'
            f'          </Box>\n'
            f'        </Primitives>\n'
            f'      </{tag}>'
        )
    xml_text = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<openEMS>\n'
        '  <FDTD NumberOfTimesteps="50000" f_max="2000000000"/>\n'
        '  <ContinuousStructure CoordSystem="0">\n'
        '    <Properties>\n'
        + "\n".join(prop_xml)
        + '\n    </Properties>\n'
        '    <RectilinearGrid DeltaUnit="0.001" CoordSystem="0">\n'
        f'      <XLines>{",".join(f"{v:g}" for v in xlines)}</XLines>\n'
        f'      <YLines>{",".join(f"{v:g}" for v in ylines)}</YLines>\n'
        f'      <ZLines>{",".join(f"{v:g}" for v in zlines)}</ZLines>\n'
        '    </RectilinearGrid>\n'
        '  </ContinuousStructure>\n'
        '</openEMS>\n'
    )
    path.write_text(xml_text, encoding="utf-8")
    return path


def _check_by_name(rep: dict, name: str) -> dict:
    for c in rep["checks"]:
        if c["name"] == name:
            return c
    raise KeyError(name)


class MeshBudgetTests(unittest.TestCase):
    def test_clean_xml_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            # fmax=2e9, epsr=4.4 -> lambda_min=71.46 mm -> ppw>=15 needs max_d<=4.76 mm
            xs = [0.0, 2.0, 4.0, 6.0, 8.0]
            ys = [-2.0, -1.0, 0.0, 1.0, 2.0]
            zs = [0.0, 0.5, 1.0, 1.5, 2.5, 3.8]
            xml_p = _write_csx_xml(
                tdir / "clean.xml",
                xs,
                ys,
                zs,
                boxes=[
                    ("ConductingSheet", "trace", (0.0, -1.0, 1.5), (8.0, 1.0, 1.5), None),
                    ("Excitation", "port1", (2.0, -1.0, 0.0), (2.0, 1.0, 1.5), {"Type": "0"}),
                    # ProbeBox Type="1" sits on H-field half-cell and must be skipped
                    ("ProbeBox", "port_i1", (3.0, -1.0, 0.25), (3.0, 1.0, 1.75), {"Type": "1"}),
                ],
            )
            rc = mesh_budget.main([str(xml_p), "--fmax", "2e9", "--epsr", "4.4"])
            self.assertEqual(rc, 0)
            rep = mesh_budget.analyze_csx_xml(xml_p, fmax=2e9, epsr=4.4)
            self.assertEqual(rep["counts"]["FAIL"], 0)
            self.assertEqual(_check_by_name(rep, "zero_thickness_locks")["detail"]["checked_planes"], 2)

    def test_grading_ratio_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # ratio = 3.0 / 1.0 = 3.0 > 2.0 -> FAIL
            xml_p = _write_csx_xml(
                Path(tmp) / "ratio.xml",
                [0.0, 1.0, 4.0],
                [0.0, 1.0, 2.0],
                [0.0, 1.0, 2.0],
            )
            rc = mesh_budget.main([str(xml_p), "--fmax", "2e9", "--epsr", "4.4"])
            self.assertEqual(rc, 1)
            rep = mesh_budget.analyze_csx_xml(xml_p, fmax=2e9, epsr=4.4)
            self.assertEqual(_check_by_name(rep, "grading_ratio")["status"], "FAIL")

    def test_off_grid_zero_thickness_box_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xml_p = _write_csx_xml(
                Path(tmp) / "offgrid.xml",
                [0.0, 2.0, 4.0],
                [-1.0, 0.0, 1.0],
                [0.0, 1.0, 2.0],
                boxes=[
                    ("LumpedElement", "port_r", (1.25, -1.0, 0.0), (1.25, 1.0, 1.0), None),
                ],
            )
            rc = mesh_budget.main([str(xml_p), "--fmax", "2e9", "--epsr", "4.4"])
            self.assertEqual(rc, 1)
            rep = mesh_budget.analyze_csx_xml(xml_p, fmax=2e9, epsr=4.4)
            chk = _check_by_name(rep, "zero_thickness_locks")
            self.assertEqual(chk["status"], "FAIL")
            self.assertEqual(chk["detail"]["off_grid"][0]["axis"], "X")
            self.assertAlmostEqual(chk["detail"]["off_grid"][0]["coord"], 1.25)

    def test_low_dispersion_ppw_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # max_cell=10 mm, lambda_min@2GHz,epsr=4.4 = 71.46 mm -> ppw=7.15 < 10 -> FAIL
            xml_p = _write_csx_xml(
                Path(tmp) / "coarse_ppw.xml",
                [0.0, 10.0, 20.0],
                [0.0, 10.0, 20.0],
                [0.0, 10.0, 20.0],
            )
            rc = mesh_budget.main([str(xml_p), "--fmax", "2e9", "--epsr", "4.4"])
            self.assertEqual(rc, 1)
            rep = mesh_budget.analyze_csx_xml(xml_p, fmax=2e9, epsr=4.4)
            self.assertEqual(_check_by_name(rep, "dispersion_ppw")["status"], "FAIL")


class MeshConvergenceTests(unittest.TestCase):
    def _write_csv(self, path: Path, rows: list[tuple[float, float, float]]) -> Path:
        lines = ["f_Hz,S11_dB,S21_dB"] + [f"{f},{s11},{s21}" for f, s11, s21 in rows]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_converged_three_meshes_exit_0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            freqs = [0.5e9, 1.0e9, 1.5e9, 2.0e9]
            coarse = self._write_csv(tdir / "coarse.csv", [(f, -15.0, -0.80) for f in freqs])
            med = self._write_csv(tdir / "med.csv", [(f, -16.5, -0.35) for f in freqs])
            fine = self._write_csv(tdir / "fine.csv", [(f, -16.55, -0.32) for f in freqs])

            rc = mesh_convergence.main(
                [
                    "--cases",
                    f"coarse:{coarse},med:{med},fine:{fine}",
                    "--rms-limit",
                    "0.20",
                    "--max-limit",
                    "0.50",
                ]
            )
            self.assertEqual(rc, 0)

    def test_not_converged_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            freqs = [0.5e9, 1.0e9, 1.5e9, 2.0e9]
            coarse = self._write_csv(tdir / "coarse.csv", [(f, -15.0, -0.90) for f in freqs])
            med = self._write_csv(tdir / "med.csv", [(f, -16.0, -0.50) for f in freqs])
            fine = self._write_csv(tdir / "fine.csv", [(f, -17.2, -0.10) for f in freqs])

            rc = mesh_convergence.main(
                [
                    "--cases",
                    f"coarse:{coarse},med:{med},fine:{fine}",
                    "--rms-limit",
                    "0.20",
                    "--max-limit",
                    "0.50",
                ]
            )
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

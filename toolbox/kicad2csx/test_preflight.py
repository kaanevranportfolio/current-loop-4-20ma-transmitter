"""test_preflight.py -- preflight_csx.py icin sentetik 8 test vakasi."""
from __future__ import annotations

SKILL_VERSION = "3.0.0"

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight_csx as pf  # noqa: E402


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _make_clean_cpwg() -> dict:
    """X in [-10, 10], Y in [-5, 5], h=1.53 mm, er=4.5, temiz kesit-flush CPWG + via citi."""
    polygons = [
        # Alt tam GND (B.Cu)
        {"layer": "B.Cu", "net": "GND", "kind": "zone", "src": "bot_gnd", "pts": _rect(-10.0, -5.0, 10.0, 5.0)},
        # Ust sinyal izi (F.Cu, w=0.4 mm, Y in [-0.2, 0.2])
        {"layer": "F.Cu", "net": "SIG", "kind": "segment", "src": "sig", "pts": _rect(-10.0, -0.2, 10.0, 0.2)},
        # Ust iki yanda GND dokumleri (gap = 0.25 mm -> Y in [0.45, 5] ve [-5, -0.45])
        {"layer": "F.Cu", "net": "GND", "kind": "zone", "src": "top_gnd_p", "pts": _rect(-10.0, 0.45, 10.0, 5.0)},
        {"layer": "F.Cu", "net": "GND", "kind": "zone", "src": "top_gnd_n", "pts": _rect(-10.0, -5.0, 10.0, -0.45)},
    ]
    vias = []
    # 2.5 mm aralikli via citi (lambda_g/10 @ 5 GHz, er=4.5 -> ~2.83 mm)
    for xv in [-8.0, -5.5, -3.0, -0.5, 2.0, 4.5, 7.0, 9.0]:
        for yv in [-1.0, 1.0]:
            vias.append(
                {
                    "x": xv,
                    "y": yv,
                    "r_drill": 0.15,
                    "r_pad": 0.30,
                    "z0": 0.0,
                    "z1": 1.53,
                    "layers": ["F.Cu", "B.Cu"],
                    "net": "GND",
                    "kind": "via",
                    "src": f"via {xv},{yv}",
                }
            )
    return {
        "source": "synthetic_cpwg.kicad_pcb",
        "stackup": [
            {"name": "F.Cu", "kind": "copper", "t": 0.035, "z": 1.53, "side": "top"},
            {"name": "dielectric 1", "kind": "dielectric", "t": 1.53, "z0": 0.0, "z1": 1.53, "er": 4.5, "tand": 0.02},
            {"name": "B.Cu", "kind": "copper", "t": 0.035, "z": 0.0, "side": "bottom"},
        ],
        "copper_layers": {
            "B.Cu": {"z": 0.0, "t": 0.035, "side": "bottom"},
            "F.Cu": {"z": 1.53, "t": 0.035, "side": "top"},
        },
        "outline": [_rect(-10.0, -5.0, 10.0, 5.0)],
        "bbox": [-10.0, 10.0, -5.0, 5.0],
        "polygons": polygons,
        "vias": vias,
        "unsupported": {},
        "warnings": [],
        "counts": {},
    }


def _find(report: dict, check: str, severity: str | None = None) -> list[dict]:
    out = [f for f in report["findings"] if f["check"] == check]
    if severity is not None:
        out = [f for f in out if f["severity"] == severity]
    return out


class TestPreflight(unittest.TestCase):
    def test_1_clean_cpwg_passes(self):
        d = _make_clean_cpwg()
        rep = pf.run_preflight(d, {"port_edges": ["xmin", "xmax"], "pml_edges": ["ymin", "ymax"], "fmax": 5e9})
        self.assertEqual(rep["counts"]["FAIL"], 0, rep["findings"])
        self.assertEqual(rep["counts"]["WARN"], 0, rep["findings"])
        self.assertEqual(len(_find(rep, "section_pml", "PASS")), 4)

    def test_2_signal_gnd_short_fails(self):
        d = _make_clean_cpwg()
        d["polygons"].append({"layer": "F.Cu", "net": "SIG", "kind": "segment", "src": "short", "pts": _rect(0.0, 0.0, 0.5, 1.0)})
        rep = pf.run_preflight(d, {"port_edges": ["xmin", "xmax"]})
        self.assertGreaterEqual(len(_find(rep, "short_clearance", "FAIL")), 1)

    def test_3_signal_via_pierces_gnd_without_antipad_fails(self):
        d = _make_clean_cpwg()
        d["vias"].append(
            {
                "x": 0.0,
                "y": 0.0,
                "r_drill": 0.15,
                "r_pad": 0.30,
                "z0": 0.0,
                "z1": 1.53,
                "layers": ["F.Cu", "B.Cu"],
                "net": "SIG",
                "kind": "via",
                "src": "sig_via_short",
            }
        )
        rep = pf.run_preflight(d, {"port_edges": ["xmin", "xmax"]})
        fails = _find(rep, "short_clearance", "FAIL")
        self.assertTrue(any("VIA DELIK KISA DEVRESI" in f["message"] for f in fails), fails)

    def test_4_tight_clearance_warns(self):
        d = _make_clean_cpwg()
        # SIG kenari y=0.20, komsu y=0.22 -> 0.02 mm < 0.05 mm
        d["polygons"].append({"layer": "F.Cu", "net": "SIG2", "kind": "segment", "src": "tight", "pts": _rect(-2.0, 0.22, 2.0, 0.35)})
        rep = pf.run_preflight(d, {"min_clearance": 0.05})
        warns = _find(rep, "short_clearance", "WARN")
        self.assertGreaterEqual(len(warns), 1, rep["findings"])

    def test_5_floating_gnd_island_fails_connectivity_and_via_fence(self):
        d = _make_clean_cpwg()
        # Ust GND +y adasinin via'larini kaldir -> >= 0.5 mm^2 dikissiz ve yuzer GND adasi
        d["vias"] = [v for v in d["vias"] if v["y"] < 0]
        rep = pf.run_preflight(d, {"floating_fail_area": 0.5})
        self.assertGreaterEqual(len(_find(rep, "connectivity_islands", "FAIL")), 1, rep["findings"])
        self.assertGreaterEqual(len(_find(rep, "via_fence", "FAIL")), 1, rep["findings"])

    def test_6_disconnected_signal_and_dangling_via_warn(self):
        d = _make_clean_cpwg()
        # Sinyali ikiye bol (sag parca ayrik) + B.Cu'da bagisiz/askida bir SIG via ekle
        d["polygons"] = [p for p in d["polygons"] if p["net"] != "SIG"]
        d["polygons"].append({"layer": "F.Cu", "net": "SIG", "kind": "segment", "src": "s1", "pts": _rect(-10.0, -0.2, -1.0, 0.2)})
        d["polygons"].append({"layer": "F.Cu", "net": "SIG", "kind": "segment", "src": "s2", "pts": _rect(1.0, -0.2, 10.0, 0.2)})
        d["polygons"].append({"layer": "F.Cu", "net": "SIG", "kind": "via_pad", "src": "vp", "pts": _rect(2.8, -0.2, 3.2, 0.2)})
        d["vias"].append(
            {
                "x": 3.0,
                "y": 0.0,
                "r_drill": 0.15,
                "r_pad": 0.30,
                "z0": 0.0,
                "z1": 1.53,
                "layers": ["F.Cu", "B.Cu"],
                "net": "SIG",
                "kind": "via",
                "src": "dangling_sig_via",
            }
        )
        rep = pf.run_preflight(d, {})
        warns = _find(rep, "connectivity_islands", "WARN")
        msgs = "\n".join(w["message"] for w in warns)
        self.assertIn("SINYAL KOPUKLUGU", msgs)
        self.assertIn("via <2 katmanda", msgs)

    def test_7_section_pml_gap_fails(self):
        d = _make_clean_cpwg()
        # xmin'de sinyal izi -9.80'de duruyor (0.20 mm bosluk)
        for p in d["polygons"]:
            if p["net"] == "SIG":
                p["pts"] = _rect(-9.8, -0.2, 10.0, 0.2)
        rep = pf.run_preflight(d, {"port_edges": ["xmin", "xmax"]})
        fails = _find(rep, "section_pml", "FAIL")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("xmin", fails[0]["message"])

        # Ayrica alt GND ymin'de 0.2 mm iceride kalirsa --pml-edges ymin FAIL vermeli
        d2 = _make_clean_cpwg()
        for p in d2["polygons"]:
            if p["src"] == "bot_gnd":
                p["pts"] = _rect(-10.0, -4.8, 10.0, 5.0)
        rep2 = pf.run_preflight(d2, {"pml_edges": ["ymin", "ymax"]})
        fails2 = _find(rep2, "section_pml", "FAIL")
        self.assertEqual(len(fails2), 1, fails2)
        self.assertIn("ymin", fails2[0]["message"])

    def test_8_missing_return_via_and_wide_fence_pitch_warn(self):
        d = _make_clean_cpwg()
        # Alt GND'de aciklik (anti-pad) ac ki sinyal via kisa devre yapmasin, ama yakin GND via olmasin
        d["polygons"] = [p for p in d["polygons"] if p["src"] != "bot_gnd"]
        # B.Cu GND'yi y=-3..+3 disinda bırakıp via'yi (0, 0) etrafinda bosluga koy (ornek: y=[-5, -3.5] ve [3.5, 5])
        d["polygons"].append({"layer": "B.Cu", "net": "GND", "kind": "zone", "src": "bot_gnd_split", "pts": _rect(-10.0, -5.0, 10.0, -3.5)})
        d["polygons"].append({"layer": "B.Cu", "net": "GND", "kind": "zone", "src": "bot_gnd_split2", "pts": _rect(-10.0, 3.5, 10.0, 5.0)})
        # Yalnızca y=±4.0'da seyrek GND via (sinyal via (0,0)'dan 4.0 mm uzak, ve X boyunca 10 mm aralik -> > lambda_g/10)
        d["vias"] = [
            {"x": -5.0, "y": 4.0, "r_drill": 0.15, "r_pad": 0.3, "z0": 0.0, "z1": 1.53, "layers": ["F.Cu", "B.Cu"], "net": "GND", "kind": "via", "src": "gv1"},
            {"x": 5.0, "y": 4.0, "r_drill": 0.15, "r_pad": 0.3, "z0": 0.0, "z1": 1.53, "layers": ["F.Cu", "B.Cu"], "net": "GND", "kind": "via", "src": "gv2"},
            {"x": -5.0, "y": -4.0, "r_drill": 0.15, "r_pad": 0.3, "z0": 0.0, "z1": 1.53, "layers": ["F.Cu", "B.Cu"], "net": "GND", "kind": "via", "src": "gv3"},
            {"x": 5.0, "y": -4.0, "r_drill": 0.15, "r_pad": 0.3, "z0": 0.0, "z1": 1.53, "layers": ["F.Cu", "B.Cu"], "net": "GND", "kind": "via", "src": "gv4"},
            {"x": 0.0, "y": 0.0, "r_drill": 0.15, "r_pad": 0.3, "z0": 0.0, "z1": 1.53, "layers": ["F.Cu", "B.Cu"], "net": "SIG", "kind": "via", "src": "sv1"},
        ]
        rep = pf.run_preflight(d, {"fmax": 5e9, "max_return_via": 2.5})
        warns = _find(rep, "via_fence", "WARN")
        msgs = "\n".join(w["message"] for w in warns)
        self.assertIn("GENIS VIA CITI ARALIGI", msgs)
        self.assertIn("UZAK DONUS GND VIA", msgs)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPreflight)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)

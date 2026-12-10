#!/usr/bin/env python3
r"""
pec_connectivity.py - openEMS --debug-PEC (PEC_dump.vtp) baglanti ve kisa devre denetcisi.

Kullanim:
    uv run --offline --no-project --with vtk --with numpy --with shapely ^
        python toolbox\openems-mesh\pec_connectivity.py <sim>\PEC_dump.vtp <kart.json> ^
        [--vtp-scale 1000.0] [--nets /USB_DP,/USB_DN,GND] [--json-out rapor.json]
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import json
import math
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import numpy as np
import vtk
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))
        self.size = [1] * n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]


def _load_vtp_graph(vtp_path: Path, scale: float) -> tuple[np.ndarray, list[tuple[int, int]], _UnionFind]:
    reader = vtk.vtkXMLPolyDataReader()
    reader.SetFileName(str(vtp_path))
    reader.Update()
    pd = reader.GetOutput()
    n_raw = pd.GetNumberOfPoints()
    if n_raw == 0:
        raise ValueError(f"Bos veya okunamayan VTP dosyasi: {vtp_path}")

    raw_pts = np.array([pd.GetPoint(i) for i in range(n_raw)], dtype=float) * scale

    coord_to_id: dict[tuple[float, float, float], int] = {}
    canon_pts: list[tuple[float, float, float]] = []
    raw_to_canon = [0] * n_raw

    for idx, p in enumerate(raw_pts):
        key = (round(float(p[0]), 5), round(float(p[1]), 5), round(float(p[2]), 5))
        cid = coord_to_id.get(key)
        if cid is None:
            cid = len(canon_pts)
            coord_to_id[key] = cid
            canon_pts.append((float(p[0]), float(p[1]), float(p[2])))
        raw_to_canon[idx] = cid

    uf = _UnionFind(len(canon_pts))
    edges: list[tuple[int, int]] = []
    seen_edges: set[tuple[int, int]] = set()

    for c in range(pd.GetNumberOfCells()):
        cell = pd.GetCell(c)
        m = cell.GetNumberOfPoints()
        if m < 2:
            continue
        ids = [raw_to_canon[cell.GetPointId(k)] for k in range(m)]
        for k in range(m - 1):
            u, v = ids[k], ids[k + 1]
            if u == v:
                continue
            ek = (u, v) if u < v else (v, u)
            if ek not in seen_edges:
                seen_edges.add(ek)
                edges.append(ek)
            uf.union(u, v)

    return np.array(canon_pts, dtype=float), edges, uf


def _layer_z_map(data: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for lname, info in data.get("copper_layers", {}).items():
        if "z" in info:
            out[lname] = float(info["z"])
    if not out:
        for s in data.get("stackup", []):
            if s.get("kind") == "copper" and "name" in s and "z" in s:
                out[s["name"]] = float(s["z"])
    return out


def _collect_anchors(
    data: dict[str, Any],
    layer_z: dict[str, float],
    nets_filter: set[str] | None,
) -> dict[str, list[dict[str, Any]]]:
    anchors: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for poly in data.get("polygons", []):
        if poly.get("kind") != "pad":
            continue
        net = poly.get("net") or ""
        if not net or (nets_filter is not None and net not in nets_filter):
            continue
        layer = poly.get("layer", "")
        if layer not in layer_z:
            continue
        pts = poly.get("pts") or []
        if len(pts) < 3:
            continue
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
        anchors[net].append(
            {
                "kind": "pad",
                "src": poly.get("src", "pad"),
                "layer": layer,
                "x": 0.5 * (min(xs) + max(xs)),
                "y": 0.5 * (min(ys) + max(ys)),
                "z": layer_z[layer],
                "bbox": (min(xs), min(ys), max(xs), max(ys)),
            }
        )

    sorted_layers = sorted(layer_z.items(), key=lambda kv: kv[1])
    for i, via in enumerate(data.get("vias", [])):
        net = via.get("net") or ""
        if not net or (nets_filter is not None and net not in nets_filter):
            continue
        vx = float(via["x"])
        vy = float(via["y"])
        r_pad = float(via.get("r_pad", via.get("r_drill", 0.30)))
        z0 = float(via.get("z0", sorted_layers[0][1] if sorted_layers else 0.0))
        z1 = float(via.get("z1", sorted_layers[-1][1] if sorted_layers else 0.0))
        via_layers = via.get("layers") or [l for l, _ in sorted_layers]
        for target_z in (z0, z1):
            # En yakin bakir katman adini bul
            best_layer = min(layer_z.items(), key=lambda kv: abs(kv[1] - target_z))[0] if layer_z else ""
            if via_layers and best_layer not in via_layers and len(sorted_layers) > 0:
                pass
            anchors[net].append(
                {
                    "kind": "via",
                    "src": via.get("src", f"via#{i}"),
                    "layer": best_layer,
                    "x": vx,
                    "y": vy,
                    "z": target_z,
                    "r_pad": r_pad,
                }
            )

    return anchors


def _build_copper_unions(data: dict[str, Any], layer_z: dict[str, float]) -> dict[str, Any]:
    by_layer: dict[str, list[Any]] = defaultdict(list)
    for poly in data.get("polygons", []):
        layer = poly.get("layer", "")
        pts = poly.get("pts") or []
        if layer in layer_z and len(pts) >= 3:
            p = Polygon(pts)
            if not p.is_valid:
                p = p.buffer(0)
            if not p.is_empty:
                by_layer[layer].append(p)

    for via in data.get("vias", []):
        r_pad = float(via.get("r_pad", via.get("r_drill", 0.30)))
        pt = Point(float(via["x"]), float(via["y"])).buffer(r_pad)
        for lname in via.get("layers", []):
            if lname in layer_z:
                by_layer[lname].append(pt)

    unions: dict[str, Any] = {}
    for lname, geoms in by_layer.items():
        if geoms:
            unions[lname] = unary_union(geoms).buffer(1e-3)
    return unions


def analyze_connectivity(
    vtp_path: Path,
    json_path: Path,
    vtp_scale: float = 1000.0,
    nets_filter: set[str] | None = None,
    z_tol: float = 0.05,
    pad_tol: float = 0.15,
) -> dict[str, Any]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    layer_z = _layer_z_map(data)
    pts, edges, uf = _load_vtp_graph(vtp_path, vtp_scale)
    anchors_by_net = _collect_anchors(data, layer_z, nets_filter)

    if not anchors_by_net:
        raise ValueError(f"JSON icinde pad/via capasi bulunamadi: {json_path}")

    comp_sizes: dict[int, int] = defaultdict(int)
    for idx in range(len(pts)):
        comp_sizes[uf.find(idx)] += 1

    # Katman basina PEC dugum indekslerini onbellekle
    z_buckets: dict[float, np.ndarray] = {}
    for z_val in {round(a["z"], 4) for lst in anchors_by_net.values() for a in lst}:
        z_buckets[z_val] = np.where(np.abs(pts[:, 2] - z_val) <= z_tol)[0]

    net_results: list[dict[str, Any]] = []
    pad_lost: list[dict[str, Any]] = []
    comp_to_nets: dict[int, set[str]] = defaultdict(set)
    comp_net_nodes: dict[tuple[int, str], list[int]] = defaultdict(list)

    for net, anc_list in sorted(anchors_by_net.items()):
        snapped_comps: set[int] = set()
        lost_here: list[dict[str, Any]] = []

        for anc in anc_list:
            cand = z_buckets[round(anc["z"], 4)]
            if len(cand) == 0:
                lost_here.append({"src": anc["src"], "layer": anc["layer"], "x": anc["x"], "y": anc["y"], "z": anc["z"]})
                continue

            sub = pts[cand]
            if anc["kind"] == "pad":
                x0, y0, x1, y1 = anc["bbox"]
                inside = cand[
                    (sub[:, 0] >= x0 - pad_tol)
                    & (sub[:, 0] <= x1 + pad_tol)
                    & (sub[:, 1] >= y0 - pad_tol)
                    & (sub[:, 1] <= y1 + pad_tol)
                ]
            else:
                d_xy = np.hypot(sub[:, 0] - anc["x"], sub[:, 1] - anc["y"])
                inside = cand[d_xy <= anc["r_pad"] + pad_tol]

            if len(inside) == 0:
                lost_here.append({"src": anc["src"], "layer": anc["layer"], "x": anc["x"], "y": anc["y"], "z": anc["z"]})
                continue

            sub_in = pts[inside]
            d3 = np.linalg.norm(sub_in - np.array([anc["x"], anc["y"], anc["z"]]), axis=1)
            best_node = int(inside[int(np.argmin(d3))])
            root = uf.find(best_node)
            snapped_comps.add(root)
            comp_to_nets[root].add(net)
            comp_net_nodes[(root, net)].append(best_node)

        pad_lost.extend({"net": net, **x} for x in lost_here)
        n_comp = len(snapped_comps)
        if lost_here:
            status = "FAIL"
            kind = "PAD_LOST"
        elif n_comp > 1:
            status = "WARN" if net == "GND" else "FAIL"
            kind = "ISLANDS" if net == "GND" else "OPEN"
        elif n_comp == 1:
            status = "PASS"
            kind = "OK"
        else:
            status = "FAIL"
            kind = "EMPTY"

        net_results.append(
            {
                "net": net,
                "status": status,
                "kind": kind,
                "anchors_total": len(anc_list),
                "anchors_lost": len(lost_here),
                "components": sorted(snapped_comps),
            }
        )

    # Kisa devre bilesenleri ve en kisa yol uzerindeki kopru kenarlari
    shorts: list[dict[str, Any]] = []
    short_roots = [r for r, nset in sorted(comp_to_nets.items()) if len(nset) > 1]
    copper_unions = _build_copper_unions(data, layer_z) if short_roots else {}
    bbox = data.get("bbox")
    adj_all: dict[int, list[int]] = defaultdict(list)
    if short_roots:
        for u, v in edges:
            adj_all[u].append(v)
            adj_all[v].append(u)

    for root in short_roots:
        nets_involved = sorted(comp_to_nets[root])
        sig_nets = [n for n in nets_involved if n != "GND"] or nets_involved
        src_net = sig_nets[0]
        dst_net = "GND" if "GND" in nets_involved and src_net != "GND" else nets_involved[-1]
        starts = comp_net_nodes[(root, src_net)]
        goals = set(comp_net_nodes[(root, dst_net)])
        path_edges: list[tuple[int, int]] = []
        if starts and goals:
            parent: dict[int, int | None] = {starts[0]: None}
            q = deque([starts[0]])
            hit = None
            while q:
                cur = q.popleft()
                if cur in goals:
                    hit = cur
                    break
                for nb in adj_all[cur]:
                    if nb not in parent:
                        parent[nb] = cur
                        q.append(nb)
            if hit is not None:
                c = hit
                while parent[c] is not None:
                    p = parent[c]
                    assert p is not None
                    path_edges.append((p, c))
                    c = p
                path_edges.reverse()

        cand_edges = path_edges if path_edges else [e for e in edges if uf.find(e[0]) == root]
        bridges: list[dict[str, Any]] = []
        for u, v in cand_edges:
            pu, pv = pts[u], pts[v]
            for lname, lz in layer_z.items():
                if abs(pu[2] - lz) <= z_tol and abs(pv[2] - lz) <= z_tol:
                    cu = copper_unions.get(lname)
                    if cu is None:
                        continue
                    mx = 0.5 * (float(pu[0]) + float(pv[0]))
                    my = 0.5 * (float(pu[1]) + float(pv[1]))
                    if bbox and not (bbox[0] <= mx <= bbox[1] and bbox[2] <= my <= bbox[3]):
                        continue
                    seg = LineString([(float(pu[0]), float(pu[1])), (float(pv[0]), float(pv[1]))])
                    if seg.difference(cu).length > 0.01:
                        bridges.append(
                            {
                                "layer": lname,
                                "p1": [round(float(pu[0]), 4), round(float(pu[1]), 4), round(float(pu[2]), 4)],
                                "p2": [round(float(pv[0]), 4), round(float(pv[1]), 4), round(float(pv[2]), 4)],
                            }
                        )
                    break

        shorts.append(
            {
                "component": root,
                "component_points": comp_sizes[root],
                "nets": nets_involved,
                "bridge_edges_count": len(bridges),
                "bridge_edges_sample": bridges[:10],
            }
        )

    fail_count = sum(1 for nr in net_results if nr["status"] == "FAIL") + len(shorts)
    warn_count = sum(1 for nr in net_results if nr["status"] == "WARN")
    pass_count = sum(1 for nr in net_results if nr["status"] == "PASS")

    return {
        "vtp_path": str(vtp_path),
        "json_path": str(json_path),
        "vtp_points": int(len(pts)),
        "vtp_edges": int(len(edges)),
        "counts": {"FAIL": fail_count, "WARN": warn_count, "PASS": pass_count},
        "nets": net_results,
        "pad_lost": pad_lost,
        "shorts": shorts,
    }


def _print_report(rep: dict[str, Any]) -> None:
    print(f"=== pec_connectivity: {rep['vtp_path']} ({rep['vtp_points']} nokta, {rep['vtp_edges']} kenar) ===")
    for nr in rep["nets"]:
        msg = f"{nr['anchors_total'] - nr['anchors_lost']}/{nr['anchors_total']} capa, {len(nr['components'])} bilesen"
        if nr["kind"] != "OK":
            msg = f"{nr['kind']} | {msg}"
        print(f"[{nr['status']:4s}] {nr['net']:14s}: {msg}")
    for pl in rep["pad_lost"][:10]:
        print(f"       -> kayip capa: {pl['net']} {pl['src']} ({pl['layer']} {pl['x']:.3f}, {pl['y']:.3f}, z={pl['z']:.2f})")
    for sh in rep["shorts"]:
        print(
            f"[FAIL] SHORT {' <-> '.join(sh['nets'])} : bilesen #{sh['component']} "
            f"({sh['component_points']} nokta, {sh['bridge_edges_count']} kopru kenari)"
        )
        for br in sh["bridge_edges_sample"]:
            p1, p2 = br["p1"], br["p2"]
            print(f"       -> kopru {br['layer']}: ({p1[0]:.3f},{p1[1]:.3f})->({p2[0]:.3f},{p2[1]:.3f})")
    c = rep["counts"]
    print(f"OZET: FAIL={c['FAIL']} | WARN={c['WARN']} | PASS={c['PASS']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="PEC_dump.vtp ag baglantisi ve mesh kisa devre denetcisi")
    ap.add_argument("vtp", type=Path, help="--debug-PEC ile uretilen PEC_dump.vtp dosyasi")
    ap.add_argument("kicad_json", type=Path, help="kicad2csx JSON dosyasi")
    ap.add_argument("--vtp-scale", type=float, default=1000.0, help="VTP birim carpani -> mm (varsayilan 1000.0)")
    ap.add_argument("--nets", type=str, default=None, help="Virgulle ayrilmis kontrol edilecek net adlari")
    ap.add_argument("--json-out", type=Path, default=None, help="Opsiyonel JSON rapor dosyasi")
    args = ap.parse_args(argv)

    if not args.vtp.exists():
        print(f"HATA: VTP dosyasi bulunamadi: {args.vtp}", file=sys.stderr)
        return 2
    if not args.kicad_json.exists():
        print(f"HATA: JSON dosyasi bulunamadi: {args.kicad_json}", file=sys.stderr)
        return 2

    nets_filter = {n.strip() for n in args.nets.split(",") if n.strip()} if args.nets else None
    rep = analyze_connectivity(args.vtp, args.kicad_json, vtp_scale=args.vtp_scale, nets_filter=nets_filter)
    _print_report(rep)

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(rep, indent=2), encoding="utf-8")

    return 1 if rep["counts"]["FAIL"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())

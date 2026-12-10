"""preflight_csx.py -- kicad2csx JSON geometrisi icin FDTD/FEM on-kontrol (preflight) araci.

Kullanim (uv):
    uv run --offline --no-project --with shapely python toolbox/kicad2csx/preflight_csx.py KART.json
        [--gnd GND] [--signal-nets NET1,NET2] [--fmax 5e9] [--min-clearance 0.05]
        [--connect-tol 1e-3] [--port-edges xmin,xmax] [--pml-edges ymin,ymax] [--edge-tol 0.01]
        [--floating-fail-area 0.5] [--max-return-via 2.5] [--strict] [--json-out rapor.json]
"""
from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Any

from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import nearest_points, unary_union
from shapely.strtree import STRtree

C0_MM_S = 299_792_458_000.0
VALID_EDGES = ("xmin", "xmax", "ymin", "ymax")


@dataclass
class Finding:
    check: str
    severity: str  # PASS | INFO | WARN | FAIL
    message: str
    details: dict[str, Any]


def _extract_polygons(geom) -> list[Polygon]:
    """Geometri icindeki gecerli ve anlami olan (>= 1e-9 mm^2) Polygon parcalarini cikarir."""
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area >= 1e-9 else []
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for g in geom.geoms:
            out.extend(_extract_polygons(g))
        return out
    return []


def make_poly(pts: list[list[float]] | list[tuple[float, float]]) -> list[Polygon]:
    """KiCad kirik (fractured) veya kendisini kesen cokgenleri buffer(0) ile onarir."""
    if not pts or len(pts) < 3:
        return []
    poly = Polygon(pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    return _extract_polygons(poly)


def _union_polys(polys: list[Polygon]):
    if not polys:
        return None
    u = unary_union(polys)
    if not u.is_valid:
        u = u.buffer(0)
    return None if u.is_empty else u


def _bbox_disjoint(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float], tol: float = 0.0) -> bool:
    return (
        b1[2] + tol < b2[0]
        or b2[2] + tol < b1[0]
        or b1[3] + tol < b2[1]
        or b2[3] + tol < b1[1]
    )


def _mst_stats(points: list[tuple[float, float]]) -> tuple[float, float, tuple[int, int] | None]:
    """2B noktalar uzerinde Prim algoritmasiyla MST max/medyan kenar uzunlugunu hesaplar."""
    n = len(points)
    if n < 2:
        return 0.0, 0.0, None
    in_tree = [False] * n
    min_dist = [float("inf")] * n
    parent = [-1] * n
    min_dist[0] = 0.0
    edges: list[tuple[float, int, int]] = []

    for _ in range(n):
        u = -1
        best = float("inf")
        for i in range(n):
            if not in_tree[i] and min_dist[i] < best:
                best = min_dist[i]
                u = i
        if u == -1:
            break
        in_tree[u] = True
        if parent[u] != -1:
            edges.append((best, parent[u], u))
        ux, uy = points[u]
        for v in range(n):
            if not in_tree[v]:
                d = math.hypot(ux - points[v][0], uy - points[v][1])
                if d < min_dist[v]:
                    min_dist[v] = d
                    parent[v] = u

    if not edges:
        return 0.0, 0.0, None
    lengths = [e[0] for e in edges]
    max_edge = max(edges, key=lambda e: e[0])
    return max_edge[0], float(statistics.median(lengths)), (max_edge[1], max_edge[2])


class UnionFind:
    def __init__(self, n: int):
        self.p = list(range(n))
        self.r = [0] * n

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.r[ra] < self.r[rb]:
            ra, rb = rb, ra
        self.p[rb] = ra
        if self.r[ra] == self.r[rb]:
            self.r[ra] += 1


def _via_covers_layer(via: dict[str, Any], layer: str, cu_info: dict[str, dict[str, Any]]) -> bool:
    layers = via.get("layers") or []
    if layer in layers:
        return True
    if layer not in cu_info:
        return False
    z = float(cu_info[layer]["z"])
    z0 = float(via.get("z0", 0.0))
    z1 = float(via.get("z1", 0.0))
    return (min(z0, z1) - 1e-6) <= z <= (max(z0, z1) + 1e-6)


def _check_stackup_geometry(data: dict[str, Any], micro_edge_count: int) -> list[Finding]:
    findings: list[Finding] = []
    warnings = data.get("warnings") or []
    unsupported = data.get("unsupported") or {}
    outline = data.get("outline") or []
    cu_info = data.get("copper_layers") or {}
    vias = data.get("vias") or []
    polygons = data.get("polygons") or []

    for w in warnings:
        findings.append(Finding("stackup_geometry", "WARN", f"JSON uyarisi: {w}", {"warning": w}))

    for k, info in unsupported.items():
        cnt = info.get("count", 0) if isinstance(info, dict) else info
        ex = info.get("example", "") if isinstance(info, dict) else ""
        sev = "WARN" if "zone" in k.lower() else "INFO"
        findings.append(
            Finding(
                "stackup_geometry",
                sev,
                f"Desteklenmeyen/atlanmis oge: {k} (adet={cnt}, ornek={ex})",
                {"key": k, "count": cnt, "example": ex},
            )
        )

    if len(outline) > 1:
        findings.append(
            Finding(
                "stackup_geometry",
                "WARN",
                f"{len(outline)} adet Edge.Cuts dongusu var; ImportKicadJson yalniz en buyuk dis siniri kullanir.",
                {"outline_loops": len(outline)},
            )
        )

    bad_vias = [v for v in vias if float(v.get("r_drill", 0.0)) <= 0 or float(v.get("z1", 0.0)) <= float(v.get("z0", 0.0))]
    if bad_vias:
        findings.append(
            Finding(
                "stackup_geometry",
                "WARN",
                f"{len(bad_vias)} adet dejenere via/PTH (r_drill<=0 veya z1<=z0).",
                {"count": len(bad_vias), "examples": [v.get("src", "") for v in bad_vias[:5]]},
            )
        )

    degen_polys = sum(1 for p in polygons if len(p.get("pts") or []) < 3)
    if degen_polys:
        findings.append(
            Finding(
                "stackup_geometry",
                "WARN",
                f"{degen_polys} adet <3 noktalik dejenere cokgen var.",
                {"count": degen_polys},
            )
        )

    z_vals = [round(float(v["z"]), 6) for v in cu_info.values()]
    if len(z_vals) != len(set(z_vals)):
        findings.append(
            Finding(
                "stackup_geometry",
                "FAIL",
                "Bakir katmanlar arasinda ayni z kotuna sahip cakisik katman var.",
                {"copper_layers": cu_info},
            )
        )

    if not any(f.severity in ("WARN", "FAIL") for f in findings):
        findings.append(
            Finding(
                "stackup_geometry",
                "PASS",
                f"Stackup ve geometri temiz ({len(cu_info)} bakir katman, {len(polygons)} cokgen, {len(vias)} via, mikro-kenar={micro_edge_count}).",
                {"copper_layers": len(cu_info), "polygons": len(polygons), "vias": len(vias), "micro_edges": micro_edge_count},
            )
        )
    return findings


def _check_short_clearance(
    layer_net_unions: dict[str, dict[str, Any]],
    vias: list[dict[str, Any]],
    cu_info: dict[str, dict[str, Any]],
    min_clearance: float,
) -> tuple[list[Finding], float | None]:
    findings: list[Finding] = []
    min_gap: float | None = None
    n_fail = 0
    n_warn = 0

    for layer, net_map in sorted(layer_net_unions.items()):
        named_nets = sorted(n for n in net_map if n != "")
        bounds_map = {n: net_map[n].bounds for n in net_map}

        for i in range(len(named_nets)):
            n1 = named_nets[i]
            g1 = net_map[n1]
            b1 = bounds_map[n1]
            for j in range(i + 1, len(named_nets)):
                n2 = named_nets[j]
                g2 = net_map[n2]
                b2 = bounds_map[n2]
                if _bbox_disjoint(b1, b2, tol=min_clearance):
                    continue
                dist = g1.distance(g2)
                if min_gap is None or dist < min_gap:
                    min_gap = dist
                if dist == 0.0:
                    inter = g1.intersection(g2)
                    area = inter.area
                    pt = inter.representative_point()
                    if area > 1e-7:
                        n_fail += 1
                        findings.append(
                            Finding(
                                "short_clearance",
                                "FAIL",
                                f"[{layer}] KISA DEVRE: '{n1}' ile '{n2}' ortusuyor (alan={area:.5f} mm^2, konum=({pt.x:.3f}, {pt.y:.3f})).",
                                {"layer": layer, "nets": [n1, n2], "overlap_area_mm2": round(area, 6), "x": round(pt.x, 4), "y": round(pt.y, 4)},
                            )
                        )
                    else:
                        n_fail += 1
                        findings.append(
                            Finding(
                                "short_clearance",
                                "FAIL",
                                f"[{layer}] TEMAS / SIFIR BOSLUK: '{n1}' ile '{n2}' sinirlari degiyor (konum=({pt.x:.3f}, {pt.y:.3f})).",
                                {"layer": layer, "nets": [n1, n2], "overlap_area_mm2": 0.0, "x": round(pt.x, 4), "y": round(pt.y, 4)},
                            )
                        )
                elif dist < min_clearance:
                    p1, p2 = nearest_points(g1, g2)
                    n_warn += 1
                    findings.append(
                        Finding(
                            "short_clearance",
                            "WARN",
                            f"[{layer}] DUSUK ACIKLIK: '{n1}' - '{n2}' arasi {dist:.4f} mm < {min_clearance:.4f} mm (({p1.x:.3f},{p1.y:.3f}) <-> ({p2.x:.3f},{p2.y:.3f})).",
                            {"layer": layer, "nets": [n1, n2], "distance_mm": round(dist, 5), "p1": [round(p1.x, 4), round(p1.y, 4)], "p2": [round(p2.x, 4), round(p2.y, 4)]},
                        )
                    )

        # Adsiz ("") bakirin adli netlerle temasi/ortusmesi
        if "" in net_map:
            g_anon = net_map[""]
            b_anon = bounds_map[""]
            for n1 in named_nets:
                if _bbox_disjoint(b_anon, bounds_map[n1], tol=1e-6):
                    continue
                if g_anon.distance(net_map[n1]) <= 1e-6:
                    inter = g_anon.intersection(net_map[n1])
                    pt = (inter if not inter.is_empty else g_anon).representative_point()
                    n_warn += 1
                    findings.append(
                        Finding(
                            "short_clearance",
                            "WARN",
                            f"[{layer}] Adsiz ('') bakir '{n1}' netine degiyor/ortusuyor (ImportKicadJson ayni katmanda birlestirir; ({pt.x:.3f},{pt.y:.3f})).",
                            {"layer": layer, "net": n1, "x": round(pt.x, 4), "y": round(pt.y, 4)},
                        )
                    )

        # Via delik silindirlerinin farkli net bakirini delmesi (anti-pad eksikligi)
        for v in vias:
            r_drill = float(v.get("r_drill", 0.0))
            if r_drill <= 0 or not _via_covers_layer(v, layer, cu_info):
                continue
            vnet = v.get("net", "")
            hole = Point(float(v["x"]), float(v["y"])).buffer(r_drill)
            hb = hole.bounds
            for n1 in named_nets:
                if n1 == vnet:
                    continue
                if _bbox_disjoint(hb, bounds_map[n1], tol=0.0):
                    continue
                inter = hole.intersection(net_map[n1])
                if inter.area > 1e-7:
                    n_fail += 1
                    findings.append(
                        Finding(
                            "short_clearance",
                            "FAIL",
                            f"[{layer}] VIA DELIK KISA DEVRESI: '{vnet}' via'si ({v['x']:.3f}, {v['y']:.3f}, r={r_drill:.3f}) '{n1}' bakirini deliyor (alan={inter.area:.5f} mm^2).",
                            {"layer": layer, "via_net": vnet, "hit_net": n1, "x": v["x"], "y": v["y"], "r_drill": r_drill, "area_mm2": round(inter.area, 6)},
                        )
                    )

    if n_fail == 0 and n_warn == 0:
        gap_txt = f"{min_gap:.4f} mm" if min_gap is not None else "yok"
        findings.append(
            Finding(
                "short_clearance",
                "PASS",
                f"Kisa devre veya dusuk aciklik yok (min olculen net arasi bosluk: {gap_txt}).",
                {"min_gap_mm": round(min_gap, 5) if min_gap is not None else None},
            )
        )
    return findings, min_gap


def _build_net_components(
    net: str,
    layer_net_unions: dict[str, dict[str, Any]],
    vias: list[dict[str, Any]],
    cu_info: dict[str, dict[str, Any]],
    connect_tol: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Bir netin katman adalarini Union-Find ile 3B bagli bilesenlere ayirir."""
    islands: list[dict[str, Any]] = []
    for layer, net_map in sorted(layer_net_unions.items()):
        geom = net_map.get(net)
        if geom is None:
            continue
        for poly in _extract_polygons(geom):
            islands.append({"id": len(islands), "layer": layer, "poly": poly, "area": poly.area, "bounds": poly.bounds})

    if not islands:
        return [], []

    uf = UnionFind(len(islands))
    by_layer: dict[str, list[int]] = defaultdict(list)
    for isl in islands:
        by_layer[isl["layer"]].append(isl["id"])

    for layer, ids in by_layer.items():
        if len(ids) < 2:
            continue
        geoms = [islands[i]["poly"] for i in ids]
        tree = STRtree(geoms)
        for pos, idx_a in enumerate(ids):
            ga = islands[idx_a]["poly"]
            for cand_pos in tree.query(ga.buffer(connect_tol)):
                idx_b = ids[int(cand_pos)]
                if idx_b <= idx_a:
                    continue
                if ga.distance(islands[idx_b]["poly"]) <= connect_tol:
                    uf.union(idx_a, idx_b)

    net_vias = [v for v in vias if v.get("net", "") == net]
    via_attached_comps: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for v in net_vias:
        r = max(float(v.get("r_pad", 0.0)), float(v.get("r_drill", 0.0))) + connect_tol
        if r <= 0:
            continue
        disc = Point(float(v["x"]), float(v["y"])).buffer(r)
        hit_ids: list[int] = []
        for layer, ids in by_layer.items():
            if not _via_covers_layer(v, layer, cu_info):
                continue
            for idx in ids:
                if not _bbox_disjoint(disc.bounds, islands[idx]["bounds"], tol=0.0) and disc.intersects(islands[idx]["poly"]):
                    hit_ids.append(idx)
        for k in range(1, len(hit_ids)):
            uf.union(hit_ids[0], hit_ids[k])
        if hit_ids:
            via_attached_comps[hit_ids[0]].append(v)

    comp_map: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for isl in islands:
        comp_map[uf.find(isl["id"])].append(isl)

    comp_vias: dict[int, int] = defaultdict(int)
    for seed_id, vlist in via_attached_comps.items():
        comp_vias[uf.find(seed_id)] += len(vlist)

    components: list[dict[str, Any]] = []
    for root_id, members in comp_map.items():
        tot_area = sum(m["area"] for m in members)
        layers = sorted({m["layer"] for m in members})
        xs0 = [m["bounds"][0] for m in members]
        ys0 = [m["bounds"][1] for m in members]
        xs1 = [m["bounds"][2] for m in members]
        ys1 = [m["bounds"][3] for m in members]
        has_bottom = any(cu_info.get(L, {}).get("side") == "bottom" for L in layers)
        components.append(
            {
                "root": root_id,
                "area": tot_area,
                "layers": layers,
                "has_bottom": has_bottom,
                "island_count": len(members),
                "via_count": comp_vias.get(root_id, 0),
                "bbox": [round(min(xs0), 3), round(max(xs1), 3), round(min(ys0), 3), round(max(ys1), 3)],
                "islands": members,
            }
        )
    components.sort(key=lambda c: (c["has_bottom"], c["area"]), reverse=True)
    return components, islands


def _check_connectivity_islands(
    data: dict[str, Any],
    layer_net_unions: dict[str, dict[str, Any]],
    non_via_polys_by_layer: dict[str, dict[str, list[Polygon]]],
    cu_info: dict[str, dict[str, Any]],
    gnd_net: str,
    signal_nets: list[str],
    connect_tol: float,
    floating_fail_area: float,
) -> tuple[list[Finding], list[dict[str, Any]]]:
    findings: list[Finding] = []
    vias = data.get("vias") or []
    is_clipped = bool(data.get("clip"))
    gnd_components: list[dict[str, Any]] = []

    # 1) GND bilesenleri ve yuzer adalar
    gnd_components, _ = _build_net_components(gnd_net, layer_net_unions, vias, cu_info, connect_tol)
    if len(gnd_components) > 1:
        ref = gnd_components[0]
        for comp in gnd_components[1:]:
            sev = "FAIL" if comp["area"] >= floating_fail_area else "WARN"
            findings.append(
                Finding(
                    "connectivity_islands",
                    sev,
                    f"YUZER GND ADASI: '{gnd_net}' ana referansa bagli degil (katman={','.join(comp['layers'])}, alan={comp['area']:.4f} mm^2, via={comp['via_count']}, bbox={comp['bbox']}). Ana ref alan={ref['area']:.2f} mm^2.",
                    {
                        "net": gnd_net,
                        "layers": comp["layers"],
                        "area_mm2": round(comp["area"], 5),
                        "via_count": comp["via_count"],
                        "bbox": comp["bbox"],
                    },
                )
            )
    elif len(gnd_components) == 1:
        c0 = gnd_components[0]
        findings.append(
            Finding(
                "connectivity_islands",
                "PASS",
                f"'{gnd_net}' tek 3B bagli bilesen (katman={','.join(c0['layers'])}, alan={c0['area']:.2f} mm^2, via={c0['via_count']}).",
                {"net": gnd_net, "area_mm2": round(c0["area"], 3), "via_count": c0["via_count"]},
            )
        )

    # 2) Adsiz yuzer bakir
    for layer, net_map in sorted(layer_net_unions.items()):
        if "" in net_map:
            for poly in _extract_polygons(net_map[""]):
                b = [round(v, 3) for v in (poly.bounds[0], poly.bounds[2], poly.bounds[1], poly.bounds[3])]
                findings.append(
                    Finding(
                        "connectivity_islands",
                        "WARN",
                        f"[{layer}] Adsiz ('') yuzer bakir adasi (alan={poly.area:.4f} mm^2, bbox={b}).",
                        {"layer": layer, "area_mm2": round(poly.area, 5), "bbox": b},
                    )
                )

    # 3) Sinyal neti kopuklugu
    for snet in signal_nets:
        comps, _ = _build_net_components(snet, layer_net_unions, vias, cu_info, connect_tol)
        if len(comps) > 1:
            clip_note = " (--clip aktif)" if is_clipped else ""
            findings.append(
                Finding(
                    "connectivity_islands",
                    "WARN",
                    f"SINYAL KOPUKLUGU{clip_note}: '{snet}' {len(comps)} ayrik 3B bilesene bolunmus (en buyuk={comps[0]['area']:.3f} mm^2, digerleri={[round(c['area'], 3) for c in comps[1:]]}).",
                    {
                        "net": snet,
                        "component_count": len(comps),
                        "clipped": is_clipped,
                        "components": [{"layers": c["layers"], "area_mm2": round(c["area"], 4), "bbox": c["bbox"]} for c in comps],
                    },
                )
            )

    # 4) Askida / bagisiz via kontrolu (via_pad harici bakira < 2 katmanda temas)
    dangling = []
    for v in vias:
        vnet = v.get("net", "")
        r = max(float(v.get("r_pad", 0.0)), float(v.get("r_drill", 0.0))) + connect_tol
        disc = Point(float(v["x"]), float(v["y"])).buffer(max(r, 1e-3))
        hit_layers = 0
        for layer, net_polys in non_via_polys_by_layer.items():
            if not _via_covers_layer(v, layer, cu_info):
                continue
            plist = net_polys.get(vnet, [])
            if any((not _bbox_disjoint(disc.bounds, p.bounds)) and disc.intersects(p) for p in plist):
                hit_layers += 1
        if hit_layers < 2:
            dangling.append({"src": v.get("src", ""), "net": vnet, "x": v["x"], "y": v["y"], "hit_layers": hit_layers})
    if dangling:
        findings.append(
            Finding(
                "connectivity_islands",
                "WARN",
                f"{len(dangling)} adet via <2 katmanda bakira (via_pad harici) baglaniyor (ornek: {dangling[0]['src']} net='{dangling[0]['net']}').",
                {"count": len(dangling), "examples": dangling[:8]},
            )
        )

    return findings, gnd_components


def _check_section_pml(
    data: dict[str, Any],
    layer_net_unions: dict[str, dict[str, Any]],
    cu_info: dict[str, dict[str, Any]],
    gnd_net: str,
    signal_nets: list[str],
    port_edges: list[str],
    pml_edges: list[str],
    edge_tol: float,
) -> list[Finding]:
    findings: list[Finding] = []
    bbox = data.get("bbox")
    if not bbox or len(bbox) != 4:
        return [Finding("section_pml", "WARN", "Bbox bulunamadi; kesit-PML kontrolu atlandi.", {})]

    xmin, xmax, ymin, ymax = [float(v) for v in bbox]
    edge_lines = {
        "xmin": LineString([(xmin, ymin), (xmin, ymax)]),
        "xmax": LineString([(xmax, ymin), (xmax, ymax)]),
        "ymin": LineString([(xmin, ymin), (xmax, ymin)]),
        "ymax": LineString([(xmin, ymax), (xmax, ymax)]),
    }

    outline = data.get("outline") or []
    diel_geom = _union_polys(make_poly(outline[0])) if outline else None

    bottom_layers = [L for L, info in cu_info.items() if info.get("side") == "bottom"]
    gnd_bottom_geoms = [layer_net_unions[L][gnd_net] for L in bottom_layers if L in layer_net_unions and gnd_net in layer_net_unions[L]]
    if not gnd_bottom_geoms:
        gnd_bottom_geoms = [nm[gnd_net] for nm in layer_net_unions.values() if gnd_net in nm]
    gnd_geom = _union_polys([p for g in gnd_bottom_geoms for p in _extract_polygons(g)])

    sig_geoms_by_net: dict[str, Any] = {}
    for snet in signal_nets:
        plist = [p for nm in layer_net_unions.values() if snet in nm for p in _extract_polygons(nm[snet])]
        u = _union_polys(plist)
        if u is not None:
            sig_geoms_by_net[snet] = u
    all_sig_geom = _union_polys([p for u in sig_geoms_by_net.values() for p in _extract_polygons(u)])

    if not port_edges and not pml_edges:
        touched = []
        for ename, eline in edge_lines.items():
            dg = gnd_geom.distance(eline) if gnd_geom is not None else None
            ds = all_sig_geom.distance(eline) if all_sig_geom is not None else None
            if (dg is not None and dg <= edge_tol) or (ds is not None and ds <= edge_tol):
                touched.append(f"{ename}(gnd={dg:.3f},sig={ds:.3f})" if dg is not None and ds is not None else ename)
        findings.append(
            Finding(
                "section_pml",
                "INFO",
                f"--port-edges/--pml-edges verilmedi; kenar temasi ozeti: {', '.join(touched) if touched else 'hicbiri kenara <= tol degmiyor'}",
                {"touched_edges": touched},
            )
        )
        return findings

    for ename in port_edges:
        eline = edge_lines[ename]
        d_diel = diel_geom.distance(eline) if diel_geom is not None else 0.0
        d_gnd = gnd_geom.distance(eline) if gnd_geom is not None else float("inf")
        d_sig = all_sig_geom.distance(eline) if all_sig_geom is not None else float("inf")

        near_misses = []
        if diel_geom is not None and edge_tol < d_diel <= 1.0:
            near_misses.append(f"dielektrik_bosluk={d_diel:.4f}mm")
        if edge_tol < d_gnd <= 1.0:
            near_misses.append(f"GND_bosluk={d_gnd:.4f}mm")
        for snet, sg in sig_geoms_by_net.items():
            ds = sg.distance(eline)
            if edge_tol < ds <= 1.0:
                near_misses.append(f"{snet}_bosluk={ds:.4f}mm")

        if near_misses:
            findings.append(
                Finding(
                    "section_pml",
                    "FAIL",
                    f"[{ename}] KESIT-PORT BOSLUGU: kenara yaklasip degmeden duran oge var ({', '.join(near_misses)}).",
                    {"edge": ename, "mode": "port", "near_misses": near_misses, "d_diel": d_diel, "d_gnd": d_gnd, "d_sig": d_sig},
                )
            )
            continue

        missing = []
        if diel_geom is not None and d_diel > edge_tol:
            missing.append(f"dielektrik(d={d_diel:.3f}mm)")
        if d_gnd > edge_tol:
            missing.append(f"GND(d={d_gnd:.3f}mm)")
        if sig_geoms_by_net and d_sig > edge_tol:
            missing.append(f"sinyal(d={d_sig:.3f}mm)")

        if missing:
            findings.append(
                Finding(
                    "section_pml",
                    "FAIL",
                    f"[{ename}] KESIT-PORT EKSIK: port kenarina ulasmayan katman/net ({', '.join(missing)}).",
                    {"edge": ename, "mode": "port", "missing": missing},
                )
            )
        else:
            inter_sig = all_sig_geom.intersection(eline.buffer(edge_tol)) if all_sig_geom is not None else None
            span_txt = ""
            if inter_sig is not None and not inter_sig.is_empty:
                b = inter_sig.bounds
                span_txt = f" | sinyal span X=[{b[0]:.3f},{b[2]:.3f}], Y=[{b[1]:.3f},{b[3]:.3f}]"
            findings.append(
                Finding(
                    "section_pml",
                    "PASS",
                    f"[{ename}] Kesit-port surekli (d_diel={d_diel:.4f}, d_gnd={d_gnd:.4f}, d_sig={d_sig:.4f} mm){span_txt}.",
                    {"edge": ename, "mode": "port", "d_diel": round(d_diel, 5), "d_gnd": round(d_gnd, 5), "d_sig": round(d_sig, 5)},
                )
            )

    for ename in pml_edges:
        if ename in port_edges:
            continue
        eline = edge_lines[ename]
        d_diel = diel_geom.distance(eline) if diel_geom is not None else 0.0
        d_gnd = gnd_geom.distance(eline) if gnd_geom is not None else float("inf")

        issues = []
        if diel_geom is not None and d_diel > edge_tol:
            issues.append(f"dielektrik(d={d_diel:.4f}mm)")
        if d_gnd > edge_tol:
            issues.append(f"GND(d={d_gnd:.4f}mm)")

        if issues:
            findings.append(
                Finding(
                    "section_pml",
                    "FAIL",
                    f"[{ename}] KESIT-PML BOSLUGU: dielektrik/GND kenara kesit-flush degil ({', '.join(issues)}).",
                    {"edge": ename, "mode": "pml", "issues": issues, "d_diel": d_diel, "d_gnd": d_gnd},
                )
            )
        else:
            findings.append(
                Finding(
                    "section_pml",
                    "PASS",
                    f"[{ename}] Kesit-PML duvar surekli (d_diel={d_diel:.4f}, d_gnd={d_gnd:.4f} mm).",
                    {"edge": ename, "mode": "pml", "d_diel": round(d_diel, 5), "d_gnd": round(d_gnd, 5)},
                )
            )
    return findings


def _get_effective_er(data: dict[str, Any]) -> tuple[float, float]:
    """En kalin dielektrik katmanin er degerini ve toplam dielektrik kalinligini dondurur."""
    diels = [s for s in (data.get("stackup") or []) if s.get("kind") == "dielectric"]
    if not diels:
        return 4.5, 1.53
    thickest = max(diels, key=lambda s: float(s.get("t", 0.0)))
    total_h = sum(float(s.get("t", 0.0)) for s in diels)
    return float(thickest.get("er", 4.5)), total_h


def _check_via_fence(
    data: dict[str, Any],
    gnd_components: list[dict[str, Any]],
    cu_info: dict[str, dict[str, Any]],
    gnd_net: str,
    fmax: float,
    connect_tol: float,
    floating_fail_area: float,
    max_return_via: float,
) -> tuple[list[Finding], float]:
    findings: list[Finding] = []
    er, _ = _get_effective_er(data)
    lambda_g = C0_MM_S / (max(fmax, 1.0) * math.sqrt(max(er, 1.0)))
    pitch_limit = lambda_g / 10.0

    vias = data.get("vias") or []
    gnd_vias = [v for v in vias if v.get("net", "") == gnd_net]
    sig_vias = [v for v in vias if v.get("net", "") not in (gnd_net, "") and (len(v.get("layers") or []) >= 2 or float(v.get("z1", 0.0)) > float(v.get("z0", 0.0)) + 1e-6)]

    # 1) Ust / ic katman GND adalarinda dikis ve via citi araligi
    top_islands = [
        isl
        for comp in gnd_components
        for isl in comp["islands"]
        if cu_info.get(isl["layer"], {}).get("side") != "bottom" and isl["area"] >= floating_fail_area
    ]

    n_issue = 0
    for isl in top_islands:
        layer = isl["layer"]
        poly_buf = isl["poly"].buffer(connect_tol)
        pts: list[tuple[float, float]] = []
        for v in gnd_vias:
            if not _via_covers_layer(v, layer, cu_info):
                continue
            r = max(float(v.get("r_pad", 0.0)), float(v.get("r_drill", 0.0))) + connect_tol
            if Point(float(v["x"]), float(v["y"])).buffer(max(r, 1e-3)).intersects(poly_buf):
                pts.append((float(v["x"]), float(v["y"])))

        b = [round(v, 3) for v in (isl["bounds"][0], isl["bounds"][2], isl["bounds"][1], isl["bounds"][3])]
        if not pts:
            n_issue += 1
            findings.append(
                Finding(
                    "via_fence",
                    "FAIL",
                    f"[{layer}] DIKISSIZ GND DOKUMU: alan={isl['area']:.3f} mm^2 (bbox={b}) icinde hic '{gnd_net}' via yok.",
                    {"layer": layer, "area_mm2": round(isl["area"], 4), "bbox": b, "via_count": 0},
                )
            )
        elif len(pts) >= 2:
            max_p, med_p, pair = _mst_stats(pts)
            if max_p > pitch_limit:
                n_issue += 1
                p1, p2 = pts[pair[0]], pts[pair[1]]
                findings.append(
                    Finding(
                        "via_fence",
                        "WARN",
                        f"[{layer}] GENIS VIA CITI ARALIGI: MST max_pitch={max_p:.2f} mm > lambda_g/10={pitch_limit:.2f} mm (medyan={med_p:.2f} mm, en buyuk bosluk=({p1[0]:.2f},{p1[1]:.2f})->({p2[0]:.2f},{p2[1]:.2f})).",
                        {"layer": layer, "max_pitch_mm": round(max_p, 3), "median_pitch_mm": round(med_p, 3), "limit_mm": round(pitch_limit, 3), "via_count": len(pts)},
                    )
                )

    # 2) Sinyal katman gecis via'lari icin donus GND via yakinligi
    for sv in sig_vias:
        sx, sy = float(sv["x"]), float(sv["y"])
        if not gnd_vias:
            n_issue += 1
            findings.append(
                Finding(
                    "via_fence",
                    "WARN",
                    f"DONUS VIA EKSIK: '{sv.get('net','')}' sinyal via ({sx:.2f}, {sy:.2f}) icin kartta hic GND via yok.",
                    {"net": sv.get("net", ""), "x": sx, "y": sy},
                )
            )
        else:
            d_min = min(math.hypot(sx - float(gv["x"]), sy - float(gv["y"])) for gv in gnd_vias)
            if d_min > max_return_via:
                n_issue += 1
                findings.append(
                    Finding(
                        "via_fence",
                        "WARN",
                        f"UZAK DONUS GND VIA: '{sv.get('net','')}' sinyal via ({sx:.2f}, {sy:.2f}) -> en yakin GND via {d_min:.2f} mm > {max_return_via:.2f} mm.",
                        {"net": sv.get("net", ""), "x": sx, "y": sy, "d_return_via_mm": round(d_min, 3), "limit_mm": max_return_via},
                    )
                )

    if n_issue == 0:
        findings.append(
            Finding(
                "via_fence",
                "PASS",
                f"GND dikisleri ve sinyal donus via mesafeleri uygun (lambda_g={lambda_g:.2f} mm @ {fmax/1e9:.2f} GHz, lambda_g/10={pitch_limit:.2f} mm).",
                {"lambda_g_mm": round(lambda_g, 3), "pitch_limit_mm": round(pitch_limit, 3)},
            )
        )
    return findings, lambda_g


def _check_fdtd_readiness(
    data: dict[str, Any],
    lambda_g: float,
    min_gap: float | None,
    micro_edge_count: int,
    fmax: float,
) -> list[Finding]:
    er, total_h = _get_effective_er(data)
    h_ratio = total_h / lambda_g if lambda_g > 0 else 0.0
    cell_max = lambda_g / 20.0
    fine_hint = (min_gap / 3.0) if (min_gap is not None and min_gap > 1e-4) else None
    hint_txt = f", onerilen en ince yatay hucre <= {fine_hint:.4f} mm (min_gap/3)" if fine_hint is not None else ""
    msg = (
        f"FDTD hazirlik @ fmax={fmax/1e9:.2f} GHz: er={er:.2f}, h={total_h:.3f} mm, "
        f"lambda_g={lambda_g:.2f} mm, h/lambda_g={h_ratio:.4f}, lambda_g/20={cell_max:.3f} mm"
        f"{hint_txt}, mikro-kenar(<1e-4 mm)={micro_edge_count}."
    )
    return [
        Finding(
            "fdtd_readiness",
            "INFO",
            msg,
            {
                "fmax_hz": fmax,
                "er_eff": er,
                "h_mm": round(total_h, 4),
                "lambda_g_mm": round(lambda_g, 3),
                "h_over_lambda_g": round(h_ratio, 5),
                "lambda_g_over_20_mm": round(cell_max, 4),
                "min_gap_mm": round(min_gap, 5) if min_gap is not None else None,
                "recommended_fine_cell_mm": round(fine_hint, 5) if fine_hint is not None else None,
                "micro_edges": micro_edge_count,
            },
        )
    ]


def run_preflight(data: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """kicad2csx JSON verisi uzerinde 6 adimli preflight denetimini calistirir."""
    cfg = cfg or {}
    gnd_net = str(cfg.get("gnd", "GND"))
    fmax = float(cfg.get("fmax", 5e9))
    min_clearance = float(cfg.get("min_clearance", 0.05))
    connect_tol = float(cfg.get("connect_tol", 1e-3))
    port_edges = [e for e in cfg.get("port_edges", []) if e in VALID_EDGES]
    pml_edges = [e for e in cfg.get("pml_edges", []) if e in VALID_EDGES]
    edge_tol = float(cfg.get("edge_tol", 0.01))
    floating_fail_area = float(cfg.get("floating_fail_area", 0.5))
    max_return_via = float(cfg.get("max_return_via", 2.5))

    cu_info = data.get("copper_layers") or {}
    polygons = data.get("polygons") or []
    vias = data.get("vias") or []

    # Cokgenleri katman ve net bazinda grupla, mikro-kenar say
    polys_by_layer_net: dict[str, dict[str, list[Polygon]]] = defaultdict(lambda: defaultdict(list))
    non_via_polys_by_layer: dict[str, dict[str, list[Polygon]]] = defaultdict(lambda: defaultdict(list))
    micro_edge_count = 0
    all_named_nets: set[str] = set()

    for pg in polygons:
        pts = pg.get("pts") or []
        for k in range(len(pts)):
            a, b = pts[k - 1], pts[k]
            if 0.0 < math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-4:
                micro_edge_count += 1
        net = pg.get("net", "")
        layer = pg.get("layer", "")
        if net:
            all_named_nets.add(net)
        built = make_poly(pts)
        if not built:
            continue
        polys_by_layer_net[layer][net].extend(built)
        if pg.get("kind") != "via_pad":
            non_via_polys_by_layer[layer][net].extend(built)

    for v in vias:
        vnet = v.get("net", "")
        if vnet:
            all_named_nets.add(vnet)

    req_signals = cfg.get("signal_nets")
    if req_signals:
        signal_nets = [s for s in req_signals if s and s != gnd_net]
    else:
        signal_nets = sorted(n for n in all_named_nets if n != gnd_net)

    layer_net_unions: dict[str, dict[str, Any]] = {}
    for layer, net_map in polys_by_layer_net.items():
        layer_net_unions[layer] = {}
        for net, plist in net_map.items():
            u = _union_polys(plist)
            if u is not None:
                layer_net_unions[layer][net] = u

    findings: list[Finding] = []
    findings.extend(_check_stackup_geometry(data, micro_edge_count))
    sc_findings, min_gap = _check_short_clearance(layer_net_unions, vias, cu_info, min_clearance)
    findings.extend(sc_findings)
    ci_findings, gnd_components = _check_connectivity_islands(
        data, layer_net_unions, non_via_polys_by_layer, cu_info, gnd_net, signal_nets, connect_tol, floating_fail_area
    )
    findings.extend(ci_findings)
    findings.extend(_check_section_pml(data, layer_net_unions, cu_info, gnd_net, signal_nets, port_edges, pml_edges, edge_tol))
    vf_findings, lambda_g = _check_via_fence(
        data, gnd_components, cu_info, gnd_net, fmax, connect_tol, floating_fail_area, max_return_via
    )
    findings.extend(vf_findings)
    findings.extend(_check_fdtd_readiness(data, lambda_g, min_gap, micro_edge_count, fmax))

    counts = {"PASS": 0, "INFO": 0, "WARN": 0, "FAIL": 0}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1

    return {
        "source": data.get("source", ""),
        "gnd_net": gnd_net,
        "signal_nets": signal_nets,
        "counts": counts,
        "findings": [asdict(f) for f in findings],
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_path", help="kicad2csx.py JSON cikti dosyasi")
    ap.add_argument("--gnd", default="GND", help="Referans toprak net adi (varsayilan: GND)")
    ap.add_argument("--signal-nets", default="", help="Virgulle ayrilmis sinyal net adlari")
    ap.add_argument("--fmax", type=float, default=5e9, help="En yuksek frekans [Hz] (varsayilan: 5e9)")
    ap.add_argument("--min-clearance", type=float, default=0.05, help="Minimum netler-arasi aciklik uyarisi [mm]")
    ap.add_argument("--connect-tol", type=float, default=1e-3, help="3B baglanti toleransi [mm]")
    ap.add_argument("--port-edges", default="", help="Kesit-port kenarlari (diel+GND+sinyal flush; xmin,xmax,ymin,ymax alt kumesi)")
    ap.add_argument("--pml-edges", default="", help="Kesit-PML duvar kenarlari (diel+GND flush; xmin,xmax,ymin,ymax alt kumesi)")
    ap.add_argument("--edge-tol", type=float, default=0.01, help="Kenar temas toleransi [mm]")
    ap.add_argument("--floating-fail-area", type=float, default=0.5, help="Yuzer GND adasi FAIL esigi [mm^2]")
    ap.add_argument("--max-return-via", type=float, default=2.5, help="Sinyal via -> GND via max uzaklik [mm]")
    ap.add_argument("--strict", action="store_true", help="WARN bulgularinda da cikis kodu 1 dondur")
    ap.add_argument("--json-out", default="", help="Makine-okunur JSON rapor yolu")
    a = ap.parse_args()

    port_edges = [e.strip() for e in a.port_edges.split(",") if e.strip()]
    pml_edges = [e.strip() for e in a.pml_edges.split(",") if e.strip()]
    bad_edges = [e for e in (port_edges + pml_edges) if e not in VALID_EDGES]
    if bad_edges:
        sys.exit(f"Gecersiz --port-edges/--pml-edges degeri: {bad_edges} (gecerli: {VALID_EDGES})")

    with open(a.json_path, encoding="utf-8") as f:
        data = json.load(f)

    cfg = {
        "gnd": a.gnd,
        "signal_nets": [s.strip() for s in a.signal_nets.split(",") if s.strip()] if a.signal_nets else None,
        "fmax": a.fmax,
        "min_clearance": a.min_clearance,
        "connect_tol": a.connect_tol,
        "port_edges": port_edges,
        "pml_edges": pml_edges,
        "edge_tol": a.edge_tol,
        "floating_fail_area": a.floating_fail_area,
        "max_return_via": a.max_return_via,
    }
    report = run_preflight(data, cfg)

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"=== kicad2csx Preflight: {a.json_path} ===")
    print(f"GND='{report['gnd_net']}' | Sinyal netleri ({len(report['signal_nets'])}): {', '.join(report['signal_nets'][:12])}")
    for fd in report["findings"]:
        print(f"[{fd['severity']:4s}] ({fd['check']}) {fd['message']}")
    c = report["counts"]
    print(f"OZET: FAIL={c['FAIL']} | WARN={c['WARN']} | PASS={c['PASS']} | INFO={c['INFO']}")

    if c["FAIL"] > 0 or (a.strict and c["WARN"] > 0):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

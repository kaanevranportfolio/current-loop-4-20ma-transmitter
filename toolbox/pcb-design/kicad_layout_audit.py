#!/usr/bin/env python3
"""Kapali dongu gercek KiCad (.kicad_pcb) yerlesim denetcisi (Shapely tabanli).

docs/layout_constraints.json icindeki 7 kural sinifini gercek kart geometrisi
uzerinde olcer ve check-pdf uyumlu docs/review/layout_audit.md raporu uretir.
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from _kicad_sexpr import BoardData, Footprint, Pad, Segment, parse_pcb


@dataclass
class AuditFinding:
    rule_id: str
    source: str
    target_limit: str
    measured: str
    coord: str
    status: str  # PASS | FAIL
    crop: str = "-"


def _is_gnd_name(name: str) -> bool:
    u = name.strip().upper()
    return u == "GND" or u.startswith("GND") or u in ("AGND", "DGND", "PGND", "VSS")


def _build_gnd_polygons(board: BoardData) -> dict[str, list[Polygon]]:
    """Katman bazinda GND dolgu poligonlarini olusturur."""
    by_layer: dict[str, list[Polygon]] = {}
    for z in board.zones:
        if not _is_gnd_name(z.net_name):
            continue
        if z.filled_polygons:
            for layer, pts in z.filled_polygons:
                if len(pts) >= 3:
                    poly = Polygon(pts)
                    if not poly.is_valid:
                        poly = poly.buffer(0)
                    if not poly.is_empty:
                        by_layer.setdefault(layer, []).append(poly)
        else:
            for pts in z.outline_polygons:
                if len(pts) >= 3:
                    poly = Polygon(pts)
                    if not poly.is_valid:
                        poly = poly.buffer(0)
                    if not poly.is_empty:
                        for layer in z.layers:
                            by_layer.setdefault(layer, []).append(poly)
    return by_layer


def _opposite_layer(board: BoardData, layer: str) -> str | None:
    if len(board.copper_layers) >= 2:
        if layer == board.copper_layers[0]:
            return board.copper_layers[-1]
        if layer == board.copper_layers[-1]:
            return board.copper_layers[0]
    if layer == "F.Cu":
        return "B.Cu"
    if layer == "B.Cu":
        return "F.Cu"
    return None


def _check_stackup(board: BoardData, rule: dict[str, Any]) -> AuditFinding:
    rid = rule.get("id", "STACKUP-01")
    src = rule.get("source", "[G: KiCad]")
    has_h = any(sl.thickness_mm is not None and sl.thickness_mm > 0 for sl in board.stackup if "dielectric" in sl.layer_type.lower() or "core" in sl.layer_type.lower() or "prepreg" in sl.layer_type.lower())
    has_er = any(sl.epsilon_r is not None and sl.epsilon_r > 0 for sl in board.stackup)
    ok = board.has_stackup and has_h and has_er
    measured = f"stackup={'YES' if board.has_stackup else 'NO'}, h={'YES' if has_h else 'NO'}, er={'YES' if has_er else 'NO'}"
    return AuditFinding(
        rule_id=rid,
        source=src,
        target_limit="stackup + h + er tanimli",
        measured=measured,
        coord="board setup",
        status="PASS" if ok else "FAIL",
        crop=rule.get("crop", "-"),
    )


def _find_fps(board: BoardData, pattern: str) -> list[Footprint]:
    p = pattern.strip().lower()
    if p.endswith("*"):
        prefix = p[:-1]
        return [fp for fp in board.footprints if fp.ref.lower().startswith(prefix) or fp.value.lower().startswith(prefix)]
    return [fp for fp in board.footprints if fp.ref.lower() == p or fp.value.lower() == p]


def _check_pad_to_pad(board: BoardData, rule: dict[str, Any]) -> AuditFinding:
    rid = rule.get("id", "PAD-DIST")
    src = rule.get("source", "[R]")
    ref_a = rule.get("ref_a", "")
    ref_b = rule.get("ref_b", "")
    max_mm = float(rule.get("max_mm", 5.0))
    same_layer = bool(rule.get("same_layer", True))

    fps_a = _find_fps(board, ref_a)
    fps_b = _find_fps(board, ref_b)
    if not fps_a or not fps_b:
        return AuditFinding(rid, src, f"<= {max_mm:.2f} mm", "footprint bulunamadi", "-", "FAIL", rule.get("crop", "-"))

    best_d = float("inf")
    best_coord = "-"
    best_layer_ok = False
    for fa in fps_a:
        for fb in fps_b:
            if fa.ref == fb.ref:
                continue
            for pa in fa.pads:
                for pb in fb.pads:
                    d = math.hypot(pa.x - pb.x, pa.y - pb.y)
                    if d < best_d:
                        best_d = d
                        best_coord = f"({pa.x:.2f},{pa.y:.2f})->({pb.x:.2f},{pb.y:.2f})"
                        best_layer_ok = (fa.layer == fb.layer)

    if best_d == float("inf"):
        return AuditFinding(rid, src, f"<= {max_mm:.2f} mm", "pad cifti yok", "-", "FAIL", rule.get("crop", "-"))

    ok = best_d <= max_mm and (not same_layer or best_layer_ok)
    layer_note = "" if best_layer_ok else " (farkli katman!)"
    return AuditFinding(
        rid,
        src,
        f"<= {max_mm:.2f} mm" + (" (ayni katman)" if same_layer else ""),
        f"{best_d:.2f} mm{layer_note}",
        best_coord,
        "PASS" if ok else "FAIL",
        rule.get("crop", "-"),
    )


def _check_pin_to_via(board: BoardData, rule: dict[str, Any]) -> AuditFinding:
    rid = rule.get("id", "PIN-VIA")
    src = rule.get("source", "[R]")
    ref = rule.get("ref", "")
    net_filter = rule.get("net", "")
    max_mm = float(rule.get("max_mm", 2.0))

    fps = _find_fps(board, ref)
    if not fps:
        return AuditFinding(rid, src, f"<= {max_mm:.2f} mm", f"{ref} yok", "-", "FAIL", rule.get("crop", "-"))

    target_pads: list[Pad] = []
    for fp in fps:
        for p in fp.pads:
            if not net_filter or p.net_name.lower() == net_filter.lower():
                target_pads.append(p)
    if not target_pads:
        return AuditFinding(rid, src, f"<= {max_mm:.2f} mm", "uygun pad yok", "-", "FAIL", rule.get("crop", "-"))

    worst_d = 0.0
    worst_coord = "-"
    missing = 0
    for p in target_pads:
        same_vias = [math.hypot(v.x - p.x, v.y - p.y) for v in board.vias if v.net_name == p.net_name]
        if not same_vias:
            missing += 1
            worst_coord = f"({p.x:.2f},{p.y:.2f})"
        else:
            d_min = min(same_vias)
            if d_min > worst_d:
                worst_d = d_min
                worst_coord = f"({p.x:.2f},{p.y:.2f})"

    ok = missing == 0 and worst_d <= max_mm
    meas = f"via eksik ({missing} pad)" if missing else f"max {worst_d:.2f} mm"
    return AuditFinding(rid, src, f"<= {max_mm:.2f} mm", meas, worst_coord, "PASS" if ok else "FAIL", rule.get("crop", "-"))


def _check_thermal_pad_vias(board: BoardData, rule: dict[str, Any]) -> AuditFinding:
    rid = rule.get("id", "THERM-VIA")
    src = rule.get("source", "[R]")
    ref = rule.get("ref", "")
    min_count = int(rule.get("min_count", 4))
    pad_num = str(rule.get("pad", ""))

    fps = _find_fps(board, ref)
    if not fps:
        return AuditFinding(rid, src, f">= {min_count} via", f"{ref} yok", "-", "FAIL", rule.get("crop", "-"))

    fp = fps[0]
    candidates = [p for p in fp.pads if (pad_num and p.number == pad_num) or (not pad_num and _is_gnd_name(p.net_name))]
    if not candidates:
        return AuditFinding(rid, src, f">= {min_count} via", "termal/GND pad yok", f"({fp.x:.2f},{fp.y:.2f})", "FAIL", rule.get("crop", "-"))

    pad = max(candidates, key=lambda p: p.w * p.h)
    half_w = max(pad.w, 0.5) / 2.0 + 0.3
    half_h = max(pad.h, 0.5) / 2.0 + 0.3
    count = sum(
        1
        for v in board.vias
        if v.net_name == pad.net_name and abs(v.x - pad.x) <= half_w and abs(v.y - pad.y) <= half_h
    )
    return AuditFinding(
        rid,
        src,
        f">= {min_count} via",
        f"{count} via",
        f"({pad.x:.2f},{pad.y:.2f})",
        "PASS" if count >= min_count else "FAIL",
        rule.get("crop", "-"),
    )


def _check_net_trace_geometry(board: BoardData, rule: dict[str, Any]) -> AuditFinding:
    rid = rule.get("id", "TRACE-GEO")
    src = rule.get("source", "[R]")
    net_name = rule.get("net", "")
    segs = [s for s in board.segments if s.net_name.lower() == net_name.lower()]
    vias = [v for v in board.vias if v.net_name.lower() == net_name.lower()]
    if not segs:
        return AuditFinding(rid, src, "iz mevcut", f"{net_name} izi yok", "-", "FAIL", rule.get("crop", "-"))

    widths = [s.width for s in segs]
    total_len = sum(s.length for s in segs)
    min_w = min(widths)
    max_w = max(widths)

    issues: list[str] = []
    limits: list[str] = []
    if "min_width_mm" in rule:
        lim = float(rule["min_width_mm"])
        limits.append(f"w>={lim}")
        if min_w < lim - 1e-6:
            issues.append(f"min_w={min_w:.3f}")
    if "max_width_mm" in rule:
        lim = float(rule["max_width_mm"])
        limits.append(f"w<={lim}")
        if max_w > lim + 1e-6:
            issues.append(f"max_w={max_w:.3f}")
    if "max_length_mm" in rule:
        lim = float(rule["max_length_mm"])
        limits.append(f"L<={lim}")
        if total_len > lim:
            issues.append(f"L={total_len:.2f}")
    if "max_vias" in rule:
        lim = int(rule["max_vias"])
        limits.append(f"via<={lim}")
        if len(vias) > lim:
            issues.append(f"vias={len(vias)}")

    gnd_vias = [v for v in board.vias if _is_gnd_name(v.net_name)]
    max_stitch = 0.0
    if "max_stitch_mm" in rule and vias:
        lim = float(rule["max_stitch_mm"])
        limits.append(f"stitch<={lim}")
        if not gnd_vias:
            issues.append("GND stitch via yok")
        else:
            max_stitch = max(min(math.hypot(v.x - gv.x, v.y - gv.y) for gv in gnd_vias) for v in vias)
            if max_stitch > lim:
                issues.append(f"stitch={max_stitch:.2f}")

    meas = f"w={min_w:.3f}..{max_w:.3f}, L={total_len:.2f} mm, vias={len(vias)}"
    if issues:
        meas += f" [FAIL: {', '.join(issues)}]"
    coord = f"({segs[0].x1:.2f},{segs[0].y1:.2f})"
    return AuditFinding(rid, src, ", ".join(limits) or "geometri", meas, coord, "FAIL" if issues else "PASS", rule.get("crop", "-"))


def _check_diff_pair(board: BoardData, rule: dict[str, Any]) -> tuple[AuditFinding, str]:
    rid = rule.get("id", "DIFF-01")
    src = rule.get("source", "[R]")
    net_p = rule.get("net_p", "")
    net_n = rule.get("net_n", "")
    segs_p = [s for s in board.segments if s.net_name.lower() == net_p.lower()]
    segs_n = [s for s in board.segments if s.net_name.lower() == net_n.lower()]

    if not segs_p or not segs_n:
        f = AuditFinding(rid, src, "diferansiyel cift", f"{net_p}/{net_n} izi eksik", "-", "FAIL", rule.get("crop", "-"))
        return f, ""

    len_p = sum(s.length for s in segs_p)
    len_n = sum(s.length for s in segs_n)
    skew = abs(len_p - len_n)
    all_w = [s.width for s in segs_p + segs_n]
    avg_w = sum(all_w) / len(all_w)

    # Edge-to-edge gap estimation between parallel/nearby segments on same layer
    gaps: list[float] = []
    for sp in segs_p:
        lp = LineString([(sp.x1, sp.y1), (sp.x2, sp.y2)])
        for sn in segs_n:
            if sn.layer != sp.layer:
                continue
            ln = LineString([(sn.x1, sn.y1), (sn.x2, sn.y2)])
            c2c = lp.distance(ln)
            edge_gap = c2c - (sp.width + sn.width) / 2.0
            if edge_gap >= 0 and edge_gap <= 2.0:
                gaps.append(edge_gap)

    min_gap = min(gaps) if gaps else float("inf")
    med_gap = sorted(gaps)[len(gaps) // 2] if gaps else float("inf")

    issues: list[str] = []
    limits: list[str] = []
    if "min_width_mm" in rule and "max_width_mm" in rule:
        w0, w1 = float(rule["min_width_mm"]), float(rule["max_width_mm"])
        limits.append(f"w={w0}..{w1}")
        if min(all_w) < w0 - 1e-6 or max(all_w) > w1 + 1e-6:
            issues.append(f"w={min(all_w):.3f}..{max(all_w):.3f}")
    if "min_gap_mm" in rule and "max_gap_mm" in rule:
        g0, g1 = float(rule["min_gap_mm"]), float(rule["max_gap_mm"])
        limits.append(f"s={g0}..{g1}")
        if not gaps or med_gap < g0 - 1e-6 or med_gap > g1 + 1e-6:
            issues.append(f"s={'yok' if not gaps else f'{med_gap:.3f}'}")
    if "max_skew_mm" in rule:
        sk = float(rule["max_skew_mm"])
        limits.append(f"skew<={sk}")
        if skew > sk:
            issues.append(f"skew={skew:.2f}")

    gap_str = f"{med_gap:.3f}" if gaps else "kuplaj yok"
    meas = f"w={avg_w:.3f}, s={gap_str}, L=({len_p:.2f}/{len_n:.2f}), skew={skew:.2f}"
    if issues:
        meas += f" [FAIL: {', '.join(issues)}]"
    coord = f"({segs_p[0].x1:.2f},{segs_p[0].y1:.2f})"
    xs2d_note = f"{net_p}/{net_n}: w={avg_w:.3f} mm, s={gap_str} mm (xs2d/openEMS ile Zdiff dogrula)"
    return AuditFinding(rid, src, ", ".join(limits) or "diff pair", meas, coord, "FAIL" if issues else "PASS", rule.get("crop", "-")), xs2d_note


def _check_return_path_and_pour(
    board: BoardData,
    gnd_polys: dict[str, list[Polygon]],
    rule: dict[str, Any],
) -> tuple[list[AuditFinding], list[str]]:
    rid = rule.get("id", "RET-01")
    src = rule.get("source", "[K/S: T-013/T-021]")
    net_name = rule.get("net", "")
    thresh = float(rule.get("coplanar_threshold_mm", 0.6))
    max_ref_missing = float(rule.get("max_ref_missing_mm", 0.0))

    segs = [s for s in board.segments if not net_name or s.net_name.lower() == net_name.lower()]
    if not segs:
        return [AuditFinding(rid, src, f"ref_missing <= {max_ref_missing} mm", f"{net_name} izi yok", "-", "FAIL", rule.get("crop", "-"))], []

    layer_union: dict[str, Any] = {ly: unary_union(ps) for ly, ps in gnd_polys.items() if ps}
    two_side = 0.0
    one_side = 0.0
    no_side = 0.0
    ref_missing = 0.0
    missing_coord = "-"

    for s in segs:
        L = s.length
        if L < 1e-6:
            continue
        dx, dy = (s.x2 - s.x1) / L, (s.y2 - s.y1) / L
        nx, ny = -dy, dx  # normal vector
        mid_x, mid_y = (s.x1 + s.x2) / 2.0, (s.y1 + s.y2) / 2.0
        offset = s.width / 2.0 + thresh / 2.0

        same_u = layer_union.get(s.layer)
        opp = _opposite_layer(board, s.layer)
        opp_u = layer_union.get(opp) if opp else None

        if opp_u is None or not opp_u.contains(Point(mid_x, mid_y)):
            ref_missing += L
            if missing_coord == "-":
                missing_coord = f"({mid_x:.2f},{mid_y:.2f}) [{s.layer}]"

        left_ok = bool(same_u and same_u.distance(Point(mid_x + nx * offset, mid_y + ny * offset)) <= thresh / 2.0)
        right_ok = bool(same_u and same_u.distance(Point(mid_x - nx * offset, mid_y - ny * offset)) <= thresh / 2.0)
        if left_ok and right_ok:
            two_side += L
        elif left_ok or right_ok:
            one_side += L
        else:
            no_side += L

    ok = ref_missing <= max_ref_missing + 1e-6
    meas = f"2-yan={two_side:.1f}, 1-yan={one_side:.1f}, yok={no_side:.1f}, ref_kesik={ref_missing:.1f} mm"
    findings = [
        AuditFinding(
            rid,
            src,
            f"ref_kesik <= {max_ref_missing:.2f} mm",
            meas,
            missing_coord,
            "PASS" if ok else "FAIL",
            rule.get("crop", "-"),
        )
    ]

    # Floating copper island detection
    if rule.get("check_floating_islands", True):
        gnd_vias = [Point(v.x, v.y) for v in board.vias if _is_gnd_name(v.net_name)]
        gnd_tht_pads = [
            Point(p.x, p.y)
            for fp in board.footprints
            for p in fp.pads
            if p.pad_type == "thru_hole" and _is_gnd_name(p.net_name)
        ]
        anchors = gnd_vias + gnd_tht_pads
        floating: list[str] = []
        for ly, polys in gnd_polys.items():
            for poly in polys:
                if not any(poly.contains(pt) or poly.distance(pt) < 0.05 for pt in anchors):
                    c = poly.centroid
                    floating.append(f"{ly}@({c.x:.1f},{c.y:.1f})")
        findings.append(
            AuditFinding(
                f"{rid}-FLOAT",
                "[S: T-019/T-021]",
                "0 yuzer GND adacigi",
                f"{len(floating)} yuzer adacik" + (f": {', '.join(floating[:3])}" if floating else ""),
                floating[0] if floating else "-",
                "FAIL" if floating else "PASS",
                rule.get("crop", "-"),
            )
        )

    xs2d_notes: list[str] = []
    if one_side > 0.5:
        xs2d_notes.append(f"{net_name or 'ALL'}: {one_side:.1f} mm tek yanli asimetrik CPW kesiti saptandi (xs2d ile Z0 dogrula)")
    return findings, xs2d_notes


def _check_zone_clearance(board: BoardData, gnd_polys: dict[str, list[Polygon]], rule: dict[str, Any]) -> AuditFinding:
    rid = rule.get("id", "ZONE-CLR")
    src = rule.get("source", "[K/S]")
    net_name = rule.get("net", "")
    min_gap = float(rule.get("min_gap_mm", 0.15))

    segs = [s for s in board.segments if s.net_name.lower() == net_name.lower()]
    if not segs:
        return AuditFinding(rid, src, f">= {min_gap:.3f} mm", f"{net_name} izi yok", "-", "FAIL", rule.get("crop", "-"))

    layer_union: dict[str, Any] = {ly: unary_union(ps) for ly, ps in gnd_polys.items() if ps}
    min_obs = float("inf")
    min_coord = "-"
    for s in segs:
        u = layer_union.get(s.layer)
        if u is None:
            continue
        line = LineString([(s.x1, s.y1), (s.x2, s.y2)])
        edge_d = max(0.0, line.distance(u) - s.width / 2.0)
        if edge_d < min_obs:
            min_obs = edge_d
            min_coord = f"({s.x1:.2f},{s.y1:.2f}) [{s.layer}]"

    if min_obs == float("inf"):
        return AuditFinding(rid, src, f">= {min_gap:.3f} mm", "ayni katmanda GND zone yok", "-", "PASS", rule.get("crop", "-"))

    return AuditFinding(
        rid,
        src,
        f">= {min_gap:.3f} mm",
        f"{min_obs:.3f} mm",
        min_coord,
        "PASS" if min_obs >= min_gap - 1e-6 else "FAIL",
        rule.get("crop", "-"),
    )


def run_audit(pcb_path: Path, constraints_path: Path) -> tuple[list[AuditFinding], list[str]]:
    board = parse_pcb(pcb_path)
    gnd_polys = _build_gnd_polygons(board)
    cfg = json.loads(constraints_path.read_text(encoding="utf-8"))
    rules = cfg.get("rules", cfg if isinstance(cfg, list) else [])

    findings: list[AuditFinding] = []
    xs2d_notes: list[str] = []

    for rule in rules:
        rtype = rule.get("type", "")
        if rtype == "stackup_defined":
            findings.append(_check_stackup(board, rule))
        elif rtype == "pad_to_pad_distance":
            findings.append(_check_pad_to_pad(board, rule))
        elif rtype == "pin_to_via_distance":
            findings.append(_check_pin_to_via(board, rule))
        elif rtype == "thermal_pad_vias":
            findings.append(_check_thermal_pad_vias(board, rule))
        elif rtype == "net_trace_geometry":
            findings.append(_check_net_trace_geometry(board, rule))
        elif rtype == "diff_pair_geometry":
            f, note = _check_diff_pair(board, rule)
            findings.append(f)
            if note:
                xs2d_notes.append(note)
        elif rtype == "return_path_and_pour_scan":
            fs, notes = _check_return_path_and_pour(board, gnd_polys, rule)
            findings.extend(fs)
            xs2d_notes.extend(notes)
        elif rtype == "zone_clearance_to_net":
            findings.append(_check_zone_clearance(board, gnd_polys, rule))
        else:
            findings.append(
                AuditFinding(
                    rule.get("id", "UNKNOWN"),
                    rule.get("source", "-"),
                    "-",
                    f"bilinmeyen kural tipi: {rtype}",
                    "-",
                    "FAIL",
                    rule.get("crop", "-"),
                )
            )
    return findings, xs2d_notes


def write_report(out_path: Path, pcb_path: Path, findings: list[AuditFinding], xs2d_notes: list[str]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pass_cnt = sum(1 for f in findings if f.status == "PASS")
    fail_cnt = sum(1 for f in findings if f.status == "FAIL")

    lines = [
        f"# Yerleşim Denetim Raporu · `{pcb_path.name}`",
        "",
        f"Özet: **{pass_cnt} PASS**, **{fail_cnt} FAIL** (toplam {len(findings)} kontrol).",
        "",
        "| Kural ID | Kaynak | Hedef Limit | KiCad Ölçümü | Koordinat | Crop | PASS/FAIL |",
        "|----------|--------|-------------|--------------|-----------|------|-----------|",
    ]
    for f in findings:
        lines.append(f"| {f.rule_id} | {f.source} | {f.target_limit} | {f.measured} | {f.coord} | {f.crop} | {f.status} |")

    lines.extend(["", "## xs2d / openEMS Doğrulaması Gerektiren Kesitler"])
    if xs2d_notes:
        for n in xs2d_notes:
            lines.append(f"- {n}")
    else:
        lines.append("- Ek kesit doğrulaması işaretlenmedi.")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gercek .kicad_pcb yerlesim denetcisi.")
    p.add_argument("--version", action="version", version=f"%(prog)s {SKILL_VERSION}")
    p.add_argument("pcb", help=".kicad_pcb dosya yolu")
    p.add_argument("--constraints", default="docs/layout_constraints.json", help="Kisit JSON dosyasi")
    p.add_argument("--out", default="docs/review/layout_audit.md", help="Cikti markdown raporu")
    p.add_argument("--no-fail-exit", action="store_true", help="FAIL olsa da cikis kodu 0 dondur")
    args = p.parse_args(argv)

    pcb_path = Path(args.pcb)
    constraints_path = Path(args.constraints)
    if not pcb_path.is_file():
        print(f"ERROR: PCB not found: {pcb_path}", file=sys.stderr)
        return 2
    if not constraints_path.is_file():
        print(f"ERROR: constraints not found: {constraints_path}", file=sys.stderr)
        return 2

    findings, xs2d_notes = run_audit(pcb_path, constraints_path)
    out_path = Path(args.out)
    write_report(out_path, pcb_path, findings, xs2d_notes)

    fail_cnt = sum(1 for f in findings if f.status == "FAIL")
    pass_cnt = len(findings) - fail_cnt
    print(f"AUDIT COMPLETE: {pass_cnt} PASS, {fail_cnt} FAIL -> {out_path}")
    return 0 if (fail_cnt == 0 or args.no_fail_exit) else 1


if __name__ == "__main__":
    raise SystemExit(main())

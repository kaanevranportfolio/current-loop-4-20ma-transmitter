#!/usr/bin/env python3
"""GitHub KiCad tasarimlarini token-ekonomik ozumseme araci.

Alt komutlar:
  fetch     git sparse-checkout ile yalniz KiCad + README dosyalarini ceker.
  overview  Stackup, netclass ve min iz/via olculerini <=60 satirda ozetler.
  around    Hedef IC cevresindeki yerlesim parmak izini <=80 satirda cikarir.
  crop-svg  (Opsiyonel) kicad-cli + pymupdf ile hedef cevresini 150 DPI PNG kirpar.
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

from _kicad_sexpr import BoardData, Footprint, parse_pcb

PASSIVE_PREFIX_RE = re.compile(r"^(C|L|Y|D|R|J|FB|Q|U)\d+", re.IGNORECASE)


def _find_pcb_and_pro(target: Path) -> tuple[Path, Path | None]:
    if target.is_file():
        pro = target.with_suffix(".kicad_pro")
        return target, pro if pro.is_file() else None
    pcbs = sorted(target.rglob("*.kicad_pcb"))
    if not pcbs:
        raise FileNotFoundError(f"No .kicad_pcb found under {target}")
    pcb = pcbs[0]
    pros = sorted(target.rglob("*.kicad_pro"))
    pro = pcb.with_suffix(".kicad_pro")
    if not pro.is_file() and pros:
        pro = pros[0]
    return pcb, pro if pro.is_file() else None


def _parse_repo_slug(repo: str) -> tuple[str, str, str]:
    clean = repo.strip().rstrip("/")
    if clean.endswith(".git"):
        clean = clean[:-4]
    if clean.startswith(("http://", "https://", "git@")):
        m = re.search(r"[:/]([^/]+)/([^/]+)$", clean)
        if not m:
            raise ValueError(f"Cannot parse repo slug from {repo}")
        owner, name = m.group(1), m.group(2)
        url = repo
    else:
        parts = clean.split("/")
        if len(parts) != 2:
            raise ValueError(f"Expected <owner>/<repo> or URL, got: {repo}")
        owner, name = parts[0], parts[1]
        url = f"https://github.com/{owner}/{name}.git"
    return owner, name, url


def cmd_fetch(args: argparse.Namespace) -> int:
    owner, name, url = _parse_repo_slug(args.repo)
    dest = Path(args.out) / f"{owner}__{name}"
    if dest.exists():
        print(f"SKIP: destination already exists: {dest}")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        cmd_clone = [
            "git",
            "clone",
            "--depth",
            "1",
            "--filter=blob:none",
            "--sparse",
            url,
            str(dest),
        ]
        res = subprocess.run(cmd_clone, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"ERROR: git clone failed: {res.stderr.strip()}", file=sys.stderr)
            return res.returncode

        cmd_sparse = [
            "git",
            "-C",
            str(dest),
            "sparse-checkout",
            "set",
            "--no-cone",
            "*.kicad_pro",
            "*.kicad_sch",
            "*.kicad_pcb",
            "*.kicad_dru",
            "README*",
            "readme*",
        ]
        res2 = subprocess.run(cmd_sparse, capture_output=True, text=True)
        if res2.returncode != 0:
            print(f"ERROR: git sparse-checkout failed: {res2.stderr.strip()}", file=sys.stderr)
            return res2.returncode

    rev = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True)
    commit_hash = rev.stdout.strip() if rev.returncode == 0 else "unknown"
    (dest / "COMMIT.txt").write_text(f"{owner}/{name}@{commit_hash}\n", encoding="utf-8")
    print(f"OK: [G: {owner}/{name}@{commit_hash[:12]}] -> {dest}")
    return 0


def _load_netclasses(pro_path: Path | None) -> list[dict[str, object]]:
    if not pro_path or not pro_path.is_file():
        return []
    try:
        data = json.loads(pro_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return []
    net_settings = data.get("net_settings", {})
    classes = net_settings.get("classes", [])
    return classes if isinstance(classes, list) else []


def cmd_overview(args: argparse.Namespace) -> int:
    pcb_path, pro_path = _find_pcb_and_pro(Path(args.path))
    board = parse_pcb(pcb_path)
    lines: list[str] = [
        f"=== BOARD OVERVIEW: {pcb_path.name} ===",
        f"Copper layers ({len(board.copper_layers)}): {', '.join(board.copper_layers) or 'unknown'}",
        f"Stackup defined: {'YES' if board.has_stackup else 'NO (UYARI: STACKUP YOK)'}",
        f"Counts: footprints={len(board.footprints)}, nets={len(board.nets)}, segments={len(board.segments)}, vias={len(board.vias)}, zones={len(board.zones)}",
    ]

    if board.stackup:
        lines.append("-- Stackup --")
        for sl in board.stackup:
            thick = f"{sl.thickness_mm:.3f} mm" if sl.thickness_mm is not None else "-"
            er = f"er={sl.epsilon_r}" if sl.epsilon_r is not None else ""
            mat = sl.material or "-"
            lines.append(f"  {sl.name} | {sl.layer_type} | {thick} | {mat} {er}".strip())

    classes = _load_netclasses(pro_path)
    if classes:
        lines.append("-- Netclasses (.kicad_pro) --")
        for nc in classes[:12]:
            name = nc.get("name", "?")
            tw = nc.get("track_width", "-")
            clr = nc.get("clearance", "-")
            vd = nc.get("via_diameter", "-")
            vdr = nc.get("via_drill", "-")
            dpw = nc.get("diff_pair_width", "-")
            dpg = nc.get("diff_pair_gap", "-")
            lines.append(f"  {name}: w={tw}, clr={clr}, via={vd}/{vdr}, diff={dpw}/{dpg}")

    if board.segments:
        widths = [s.width for s in board.segments if s.width > 0]
        if widths:
            lines.append(f"Observed trace width: min={min(widths):.3f} mm, max={max(widths):.3f} mm")
    if board.vias:
        sizes = [v.size for v in board.vias if v.size > 0]
        drills = [v.drill for v in board.vias if v.drill > 0]
        if sizes and drills:
            lines.append(f"Observed via: size={min(sizes):.3f}..{max(sizes):.3f} mm, drill={min(drills):.3f}..{max(drills):.3f} mm")

    max_lines = 60
    for ln in lines[:max_lines]:
        print(ln)
    return 0


def _find_target_footprint(board: BoardData, target: str) -> Footprint | None:
    t_low = target.strip().lower()
    for fp in board.footprints:
        if fp.ref.lower() == t_low:
            return fp
    for fp in board.footprints:
        if t_low in fp.value.lower():
            return fp
    return None


def _is_gnd_or_pwr(net_name: str) -> bool:
    u = net_name.upper()
    return any(k in u for k in ("GND", "VSS", "VCC", "VDD", "3V3", "5V", "VBUS", "PWR"))


def cmd_around(args: argparse.Namespace) -> int:
    pcb_path, _ = _find_pcb_and_pro(Path(args.path))
    board = parse_pcb(pcb_path)
    target_fp = _find_target_footprint(board, args.target)
    if not target_fp:
        print(f"ERROR: target footprint '{args.target}' not found in {pcb_path.name}", file=sys.stderr)
        return 2

    radius = args.radius_mm
    lines: list[str] = [
        f"=== AROUND {target_fp.ref} ({target_fp.value}) @ ({target_fp.x:.2f}, {target_fp.y:.2f}) [{target_fp.layer}] r={radius:.1f} mm ==="
    ]

    # Neighbor components
    neighbors: list[tuple[float, Footprint, str]] = []
    for fp in board.footprints:
        if fp.ref == target_fp.ref:
            continue
        # Shortest pad-to-pad distance if pads exist, else center distance
        min_d = math.hypot(fp.x - target_fp.x, fp.y - target_fp.y)
        if target_fp.pads and fp.pads:
            min_d = min(
                math.hypot(p1.x - p2.x, p1.y - p2.y)
                for p1 in target_fp.pads
                for p2 in fp.pads
            )
        if min_d <= radius:
            nets = sorted({p.net_name for p in fp.pads if p.net_name})
            neighbors.append((min_d, fp, ", ".join(nets[:4])))

    neighbors.sort(key=lambda item: item[0])
    lines.append(f"-- Neighbors ({len(neighbors)}) --")
    for d, fp, nets in neighbors[:25]:
        tag = "*" if PASSIVE_PREFIX_RE.match(fp.ref) else " "
        lines.append(f" {tag}{fp.ref} ({fp.value}) [{fp.layer}] d_pad={d:.2f} mm | nets: {nets}")

    # Power/GND pins & thermal pad vias
    gnd_pwr_pads = [p for p in target_fp.pads if _is_gnd_or_pwr(p.net_name)]
    lines.append(f"-- Power/GND Pads ({len(gnd_pwr_pads)}) & Nearby Vias --")
    for p in gnd_pwr_pads[:15]:
        near_vias = [
            (math.hypot(v.x - p.x, v.y - p.y), v)
            for v in board.vias
            if v.net_name == p.net_name and math.hypot(v.x - p.x, v.y - p.y) <= max(3.0, max(p.w, p.h))
        ]
        near_vias.sort(key=lambda x: x[0])
        if near_vias:
            d_min = near_vias[0][0]
            v0 = near_vias[0][1]
            lines.append(f"  pad {p.number} ({p.net_name}, {p.w:.2f}x{p.h:.2f}): {len(near_vias)} via(s), nearest={d_min:.2f} mm ({v0.size:.2f}/{v0.drill:.2f})")
        else:
            lines.append(f"  pad {p.number} ({p.net_name}, {p.w:.2f}x{p.h:.2f}): 0 nearby same-net vias")

    # Local segments by net
    local_segs = [
        s
        for s in board.segments
        if math.hypot((s.x1 + s.x2) / 2 - target_fp.x, (s.y1 + s.y2) / 2 - target_fp.y) <= radius
    ]
    net_stats: dict[str, list[float]] = {}
    for s in local_segs:
        net_stats.setdefault(s.net_name or "<no-net>", []).append(s.length)
    lines.append(f"-- Local Traces (r<={radius:.0f} mm, {len(local_segs)} segs) --")
    for nname, lens in sorted(net_stats.items(), key=lambda kv: -sum(kv[1]))[:12]:
        widths = {round(s.width, 3) for s in local_segs if (s.net_name or "<no-net>") == nname}
        v_cnt = sum(
            1
            for v in board.vias
            if (v.net_name or "<no-net>") == nname and math.hypot(v.x - target_fp.x, v.y - target_fp.y) <= radius
        )
        lines.append(f"  {nname}: L={sum(lens):.2f} mm, w={sorted(widths)}, vias={v_cnt}")

    # Zone clearance & thermal spoke settings
    if board.zones:
        lines.append("-- Zones --")
        for z in board.zones[:8]:
            lines.append(
                f"  {z.net_name} [{','.join(z.layers)}]: clr={z.clearance} mm, thermal_gap={z.thermal_gap} mm, spoke={z.thermal_bridge_width} mm"
            )

    for ln in lines[:80]:
        print(ln)
    return 0


def cmd_crop_svg(args: argparse.Namespace) -> int:
    kicad_cli = shutil.which("kicad-cli")
    if not kicad_cli:
        print("INFO: kicad-cli not found on PATH; crop-svg skipped (install KiCad 7+ CLI to enable).", file=sys.stderr)
        return 2

    pcb_path, _ = _find_pcb_and_pro(Path(args.path))
    board = parse_pcb(pcb_path)
    target_fp = _find_target_footprint(board, args.target)
    if not target_fp:
        print(f"ERROR: target '{args.target}' not found", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"{pcb_path.stem}_{target_fp.ref}.svg"
    res = subprocess.run(
        [kicad_cli, "pcb", "export", "svg", "-o", str(svg_path), "-l", "F.Cu,B.Cu,F.SilkS", str(pcb_path)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0 or not svg_path.is_file():
        print(f"ERROR: kicad-cli export failed: {res.stderr.strip()}", file=sys.stderr)
        return 2

    try:
        import pymupdf
    except ImportError:
        print(f"SAVED SVG only (pymupdf unavailable for PNG crop): {svg_path}")
        return 0

    png_path = out_dir / f"{pcb_path.stem}_{target_fp.ref}_crop.png"
    with pymupdf.open(svg_path) as doc:
        page = doc[0]
        pix = page.get_pixmap(dpi=150)
        pix.save(str(png_path))
    print(f"SAVED: {png_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="GitHub KiCad tasarim ozumseme araci.")
    p.add_argument("--version", action="version", version=f"%(prog)s {SKILL_VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_f = sub.add_parser("fetch", help="GitHub reposundan yalniz KiCad dosyalarini sparse-checkout ile ceker.")
    p_f.add_argument("repo", help="<owner>/<repo> veya Git URL")
    p_f.add_argument("--out", default="prep/ref_repos", help="Hedef klasor (varsayilan: prep/ref_repos)")
    p_f.set_defaults(func=cmd_fetch)

    p_o = sub.add_parser("overview", help="Stackup, netclass ve min iz/via olculerini ozetler (<=60 satir).")
    p_o.add_argument("path", help=".kicad_pcb dosyasi veya repo klasoru")
    p_o.set_defaults(func=cmd_overview)

    p_a = sub.add_parser("around", help="Hedef IC cevresindeki yerlesim parmak izini cikarir (<=80 satir).")
    p_a.add_argument("path", help=".kicad_pcb dosyasi veya repo klasoru")
    p_a.add_argument("--target", required=True, help="Referans (U1) veya Value/MPN")
    p_a.add_argument("--radius-mm", type=float, default=15.0, help="Arama yaricapi (mm)")
    p_a.set_defaults(func=cmd_around)

    p_c = sub.add_parser("crop-svg", help="kicad-cli + pymupdf ile hedef cevresini PNG kirpar.")
    p_c.add_argument("path", help=".kicad_pcb dosyasi veya repo klasoru")
    p_c.add_argument("--target", required=True, help="Referans (U1) veya Value/MPN")
    p_c.add_argument("--out", default="docs/ref/_crops", help="Cikti klasoru")
    p_c.set_defaults(func=cmd_crop_svg)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

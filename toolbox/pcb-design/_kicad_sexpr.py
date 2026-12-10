#!/usr/bin/env python3
"""KiCad (.kicad_pcb) S-expression ayristirici ve geometri veri modeli."""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def parse_sexpr(text: str) -> list[Any]:
    """KiCad S-expression metnini ic ice listelere donusturur."""
    tokens: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif ch in "()":
            tokens.append(ch)
            i += 1
        elif ch == '"':
            j = i + 1
            buf: list[str] = []
            while j < n:
                c = text[j]
                if c == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif c == '"':
                    j += 1
                    break
                else:
                    buf.append(c)
                    j += 1
            tokens.append('"' + "".join(buf) + '"')
            i = j
        else:
            j = i
            while j < n and text[j] not in " \t\r\n()\"":
                j += 1
            tokens.append(text[i:j])
            i = j

    stack: list[list[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            new_list: list[Any] = []
            stack[-1].append(new_list)
            stack.append(new_list)
        elif tok == ")":
            if len(stack) > 1:
                stack.pop()
        else:
            if tok.startswith('"') and tok.endswith('"') and len(tok) >= 2:
                stack[-1].append(tok[1:-1])
            else:
                stack[-1].append(tok)
    return stack[0][0] if len(stack[0]) == 1 and isinstance(stack[0][0], list) else stack[0]


def find_children(node: list[Any], tag: str) -> list[list[Any]]:
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def find_first(node: list[Any], tag: str) -> list[Any] | None:
    for c in node:
        if isinstance(c, list) and c and c[0] == tag:
            return c
    return None


def _to_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


@dataclass
class StackupLayer:
    name: str
    layer_type: str
    thickness_mm: float | None = None
    material: str = ""
    epsilon_r: float | None = None


@dataclass
class Pad:
    number: str
    pad_type: str
    shape: str
    x: float
    y: float
    w: float
    h: float
    layers: list[str]
    net_id: int
    net_name: str


@dataclass
class Footprint:
    ref: str
    value: str
    layer: str
    x: float
    y: float
    angle: float
    pads: list[Pad] = field(default_factory=list)


@dataclass
class Segment:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    layer: str
    net_id: int
    net_name: str

    @property
    def length(self) -> float:
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)


@dataclass
class Via:
    x: float
    y: float
    size: float
    drill: float
    layers: list[str]
    net_id: int
    net_name: str


@dataclass
class Zone:
    net_id: int
    net_name: str
    layers: list[str]
    clearance: float | None = None
    thermal_gap: float | None = None
    thermal_bridge_width: float | None = None
    min_thickness: float | None = None
    outline_polygons: list[list[tuple[float, float]]] = field(default_factory=list)
    filled_polygons: list[tuple[str, list[tuple[float, float]]]] = field(default_factory=list)


@dataclass
class BoardData:
    copper_layers: list[str] = field(default_factory=list)
    stackup: list[StackupLayer] = field(default_factory=list)
    has_stackup: bool = False
    nets: dict[int, str] = field(default_factory=dict)
    footprints: list[Footprint] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    vias: list[Via] = field(default_factory=list)
    zones: list[Zone] = field(default_factory=list)
    design_rules: dict[str, float] = field(default_factory=dict)


def _local_to_world(fx: float, fy: float, angle_deg: float, lx: float, ly: float) -> tuple[float, float]:
    if angle_deg == 0.0:
        return fx + lx, fy + ly
    rad = math.radians(angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    return fx + lx * cos_a + ly * sin_a, fy - lx * sin_a + ly * cos_a


def _resolve_net(n_node: list[Any] | None, board: BoardData) -> tuple[int, str]:
    """KiCad 7/8 `(net 1 "GND")`/`(net 1)` ve KiCad 9 `(net "GND")` bicimlerini cozer."""
    if not n_node or len(n_node) < 2:
        return 0, ""
    raw = str(n_node[1])
    try:
        nid = int(raw)
        nname = str(n_node[2]) if len(n_node) > 2 else board.nets.get(nid, "")
        return nid, nname
    except ValueError:
        return 0, raw


def _parse_pts(node: list[Any]) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == "xy" and len(c) >= 3:
            pts.append((_to_float(c[1]), _to_float(c[2])))
    return pts


def parse_pcb(pcb_path: Path) -> BoardData:
    text = pcb_path.read_text(encoding="utf-8", errors="replace")
    root = parse_sexpr(text)
    board = BoardData()

    # Layers
    layers_node = find_first(root, "layers")
    if layers_node:
        for item in layers_node[1:]:
            if isinstance(item, list) and len(item) >= 3:
                lname = str(item[1])
                ltype = str(item[2])
                if ltype in ("signal", "power", "mixed", "jumper"):
                    board.copper_layers.append(lname)

    # Setup & stackup
    setup_node = find_first(root, "setup")
    if setup_node:
        stackup_node = find_first(setup_node, "stackup")
        if stackup_node:
            board.has_stackup = True
            for sl in find_children(stackup_node, "layer"):
                lname = str(sl[1]) if len(sl) > 1 else ""
                ltype_node = find_first(sl, "type")
                thick_node = find_first(sl, "thickness")
                mat_node = find_first(sl, "material")
                er_node = find_first(sl, "epsilon_r")
                board.stackup.append(
                    StackupLayer(
                        name=lname,
                        layer_type=str(ltype_node[1]) if ltype_node and len(ltype_node) > 1 else "",
                        thickness_mm=_to_float(thick_node[1]) if thick_node and len(thick_node) > 1 else None,
                        material=str(mat_node[1]) if mat_node and len(mat_node) > 1 else "",
                        epsilon_r=_to_float(er_node[1]) if er_node and len(er_node) > 1 else None,
                    )
                )

    # Nets
    for net_node in find_children(root, "net"):
        if len(net_node) >= 3:
            nid = int(_to_float(net_node[1], -1))
            board.nets[nid] = str(net_node[2])

    # Footprints (KiCad 6+: footprint, older: module)
    fp_nodes = find_children(root, "footprint") + find_children(root, "module")
    for fp_node in fp_nodes:
        at_node = find_first(fp_node, "at")
        fx = _to_float(at_node[1]) if at_node and len(at_node) > 1 else 0.0
        fy = _to_float(at_node[2]) if at_node and len(at_node) > 2 else 0.0
        fangle = _to_float(at_node[3]) if at_node and len(at_node) > 3 else 0.0
        layer_node = find_first(fp_node, "layer")
        flayer = str(layer_node[1]) if layer_node and len(layer_node) > 1 else "F.Cu"

        ref = ""
        val = ""
        for prop in find_children(fp_node, "property"):
            if len(prop) >= 3:
                pname = str(prop[1]).lower()
                if pname == "reference":
                    ref = str(prop[2])
                elif pname == "value":
                    val = str(prop[2])
        for fpt in find_children(fp_node, "fp_text"):
            if len(fpt) >= 3:
                kind = str(fpt[1]).lower()
                if kind == "reference" and not ref:
                    ref = str(fpt[2])
                elif kind == "value" and not val:
                    val = str(fpt[2])

        pads: list[Pad] = []
        for pnode in find_children(fp_node, "pad"):
            pnum = str(pnode[1]) if len(pnode) > 1 else ""
            ptype = str(pnode[2]) if len(pnode) > 2 else ""
            pshape = str(pnode[3]) if len(pnode) > 3 else ""
            pat = find_first(pnode, "at")
            lx = _to_float(pat[1]) if pat and len(pat) > 1 else 0.0
            ly = _to_float(pat[2]) if pat and len(pat) > 2 else 0.0
            wx, wy = _local_to_world(fx, fy, fangle, lx, ly)
            psize = find_first(pnode, "size")
            pw = _to_float(psize[1]) if psize and len(psize) > 1 else 0.0
            ph = _to_float(psize[2]) if psize and len(psize) > 2 else pw
            players_node = find_first(pnode, "layers")
            players = [str(x) for x in players_node[1:]] if players_node else []
            pnet_node = find_first(pnode, "net")
            nid, nname = _resolve_net(pnet_node, board)
            pads.append(
                Pad(
                    number=pnum,
                    pad_type=ptype,
                    shape=pshape,
                    x=wx,
                    y=wy,
                    w=pw,
                    h=ph,
                    layers=players,
                    net_id=nid,
                    net_name=nname,
                )
            )
        board.footprints.append(Footprint(ref=ref, value=val, layer=flayer, x=fx, y=fy, angle=fangle, pads=pads))

    # Segments
    for seg_node in find_children(root, "segment"):
        s_node = find_first(seg_node, "start")
        e_node = find_first(seg_node, "end")
        w_node = find_first(seg_node, "width")
        l_node = find_first(seg_node, "layer")
        n_node = find_first(seg_node, "net")
        if s_node and e_node and len(s_node) >= 3 and len(e_node) >= 3:
            nid, nname = _resolve_net(n_node, board)
            board.segments.append(
                Segment(
                    x1=_to_float(s_node[1]),
                    y1=_to_float(s_node[2]),
                    x2=_to_float(e_node[1]),
                    y2=_to_float(e_node[2]),
                    width=_to_float(w_node[1]) if w_node and len(w_node) > 1 else 0.0,
                    layer=str(l_node[1]) if l_node and len(l_node) > 1 else "F.Cu",
                    net_id=nid,
                    net_name=nname,
                )
            )

    # Vias
    for v_node in find_children(root, "via"):
        at_node = find_first(v_node, "at")
        sz_node = find_first(v_node, "size")
        dr_node = find_first(v_node, "drill")
        ls_node = find_first(v_node, "layers")
        n_node = find_first(v_node, "net")
        if at_node and len(at_node) >= 3:
            nid, nname = _resolve_net(n_node, board)
            board.vias.append(
                Via(
                    x=_to_float(at_node[1]),
                    y=_to_float(at_node[2]),
                    size=_to_float(sz_node[1]) if sz_node and len(sz_node) > 1 else 0.0,
                    drill=_to_float(dr_node[1]) if dr_node and len(dr_node) > 1 else 0.0,
                    layers=[str(x) for x in ls_node[1:]] if ls_node else [],
                    net_id=nid,
                    net_name=nname,
                )
            )

    # Zones
    for z_node in find_children(root, "zone"):
        n_node = find_first(z_node, "net")
        nn_node = find_first(z_node, "net_name")
        l_node = find_first(z_node, "layer")
        ls_node = find_first(z_node, "layers")
        mt_node = find_first(z_node, "min_thickness")
        cs_node = find_first(z_node, "connect_pads")
        clr_node = find_first(cs_node, "clearance") if cs_node else None
        fill_node = find_first(z_node, "fill")
        tgap_node = find_first(fill_node, "thermal_gap") if fill_node else None
        tbw_node = find_first(fill_node, "thermal_bridge_width") if fill_node else None

        nid, nname_resolved = _resolve_net(n_node, board)
        nname = str(nn_node[1]) if nn_node and len(nn_node) > 1 else nname_resolved
        zlayers = [str(x) for x in ls_node[1:]] if ls_node else ([str(l_node[1])] if l_node and len(l_node) > 1 else [])

        outlines: list[list[tuple[float, float]]] = []
        poly_node = find_first(z_node, "polygon")
        if poly_node:
            pts_node = find_first(poly_node, "pts")
            if pts_node:
                pts = _parse_pts(pts_node)
                if len(pts) >= 3:
                    outlines.append(pts)

        filled: list[tuple[str, list[tuple[float, float]]]] = []
        for fp in find_children(z_node, "filled_polygon"):
            fl_node = find_first(fp, "layer")
            flayer = str(fl_node[1]) if fl_node and len(fl_node) > 1 else (zlayers[0] if zlayers else "F.Cu")
            pts_node = find_first(fp, "pts")
            if pts_node:
                pts = _parse_pts(pts_node)
                if len(pts) >= 3:
                    filled.append((flayer, pts))

        board.zones.append(
            Zone(
                net_id=nid,
                net_name=nname,
                layers=zlayers,
                clearance=_to_float(clr_node[1]) if clr_node and len(clr_node) > 1 else None,
                thermal_gap=_to_float(tgap_node[1]) if tgap_node and len(tgap_node) > 1 else None,
                thermal_bridge_width=_to_float(tbw_node[1]) if tbw_node and len(tbw_node) > 1 else None,
                min_thickness=_to_float(mt_node[1]) if mt_node and len(mt_node) > 1 else None,
                outline_polygons=outlines,
                filled_polygons=filled,
            )
        )

    return board

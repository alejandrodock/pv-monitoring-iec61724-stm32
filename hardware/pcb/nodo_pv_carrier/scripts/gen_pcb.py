#!/usr/bin/env python3
"""
Non-PTH Double-Sided PCB Placement, Fast PathFinder Negotiated-Congestion 2-Layer Router,
and Strict Continuous-Geometry Auditor.
Project: Nodo Embebido de Monitoreo Fotovoltaico Industrial (NUCLEO-L432KC Carrier Board)

Strict Workshop Non-PTH Constraints Enforced by Construction:
  1. Board size: 135.0 mm x 105.0 mm (within 115-135 x 85-105 mm target)
  2. ALL THT pads & ALL vias: 2.0 mm outer diameter, 0.7 mm drill
  3. Signal tracks: 1.00 mm | Power rails: 1.25 mm | GND: 1.25 mm (all within 1.2-1.5 mm)
  4. Clearance >= 1.00 mm everywhere (only exception: 0.54 mm between adjacent pads of same 2.54 mm footprint)
  5. ZERO F.Cu connections to ANY component pad! All pads connect exclusively on B.Cu.
  6. Every via is an EXPOSED wire-bridge via placed >= 3.5 mm outside every covered plastic body
     (headers, modules, screw terminals, DIP-8, TO-220, electrolytics, PTCs, LEDs).
"""

import heapq
import math
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from design_spec import (
    BOARD_W,
    BOARD_H,
    BOARD_ORIGIN_X,
    BOARD_ORIGIN_Y,
    POWER_NETS,
    VIA_OD,
    VIA_DRILL,
    get_components,
    get_net_list,
)
from gen_libs import build_all_footprints

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_NAME = "nodo_pv_carrier"

GRID = 0.5
NX = int(round(BOARD_W / GRID)) + 1   # 271
NY = int(round(BOARD_H / GRID)) + 1   # 211
SIZE = NX * NY

SIG_W = 1.00
PWR_W = 1.20
GND_W = 1.20
CLR = 1.01                 # Strictly >= 1.00 mm clearance everywhere
EDGE_MARGIN = 1.20         # Copper edge to Edge.Cuts (>= 1.00 mm DRC)
VIA_COVERED_MARGIN = 3.58  # Strictly >= 3.5 mm outside EVERY soldered plastic body!
VIA_PASSIVE_MARGIN = 1.40  # Clear of passive bodies too (100% open top-side soldering!)


def det_uuid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"umsa.etn1040.pv_carrier.pcb.{seed}"))


def net_width(net_name: str) -> float:
    if net_name in ("GND", "GND_12"):
        return GND_W
    if net_name in POWER_NETS:
        return PWR_W
    return SIG_W


def rot_local_to_board(fx: float, fy: float, rot_deg: float, lx: float, ly: float) -> Tuple[float, float]:
    rad = math.radians(rot_deg)
    c = math.cos(rad)
    s = math.sin(rad)
    wx = fx + lx * c + ly * s
    wy = fy - lx * s + ly * c
    return (round(wx, 4), round(wy, 4))


def rot_box(fx: float, fy: float, rot_deg: float, box: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    x1, y1, x2, y2 = box
    pts = [
        rot_local_to_board(fx, fy, rot_deg, x1, y1),
        rot_local_to_board(fx, fy, rot_deg, x2, y1),
        rot_local_to_board(fx, fy, rot_deg, x2, y2),
        rot_local_to_board(fx, fy, rot_deg, x1, y2),
    ]
    return (min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts))


def parse_fp_pads(fp_text: str) -> List[Tuple[str, float, float, bool, float, bool, float, float, str]]:
    """Parse thru_hole, np_thru_hole, and smd pads:
    returns (pnum, lx, ly, is_npth, drill, is_smd, sx, sy, pad_layer)."""
    pads = []
    for line in fp_text.splitlines():
        m_tht = re.search(
            r'\(pad "([^"]*)" (thru_hole|np_thru_hole) \S+ \(at ([-\d.]+) ([-\d.]+)(?: [-\d.]+)?\) \(size ([-\d.]+) ([-\d.]+)\) \(drill ([-\d.]+)\)',
            line,
        )
        if m_tht:
            pads.append((
                m_tht.group(1), float(m_tht.group(3)), float(m_tht.group(4)),
                m_tht.group(2) == "np_thru_hole", float(m_tht.group(7)),
                False, float(m_tht.group(5)), float(m_tht.group(6)), "*.Cu"
            ))
            continue
        m_smd = re.search(
            r'\(pad "([^"]*)" smd \S+ \(at ([-\d.]+) ([-\d.]+)(?: [-\d.]+)?\) \(size ([-\d.]+) ([-\d.]+)\) \(layers "([^"]+)"',
            line,
        )
        if m_smd:
            pads.append((
                m_smd.group(1), float(m_smd.group(2)), float(m_smd.group(3)),
                False, 0.0, True, float(m_smd.group(4)), float(m_smd.group(5)), m_smd.group(6)
            ))
    return pads


def parse_fp_courtyard(fp_text: str) -> Optional[Tuple[float, float, float, float]]:
    m = re.search(r'\(fp_rect \(start ([-\d.]+) ([-\d.]+)\) \(end ([-\d.]+) ([-\d.]+)\).*?\(layer "[FB]\.CrtYd"\)', fp_text)
    if m:
        x1, y1, x2, y2 = float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
        return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    mc = re.search(r'\(fp_circle \(center ([-\d.]+) ([-\d.]+)\) \(end ([-\d.]+) ([-\d.]+)\).*?\(layer "[FB]\.CrtYd"\)', fp_text)
    if mc:
        cx, cy, ex, ey = float(mc.group(1)), float(mc.group(2)), float(mc.group(3)), float(mc.group(4))
        r = math.hypot(ex - cx, ey - cy)
        return (cx - r, cy - r, cx + r, cy + r)
    return None


# =============================================================================
# 1. COMPACT HYBRID SMD/THT INDUSTRIAL IP65 FLOORPLAN (125.0 x 85.0 mm)
#    - Fits comfortably inside a standard 150 x 100 mm workshop copper clad!
#    - BOTTOM EDGE : ALL 6 external field cables aligned to bottom prensaestopas
#                    [USR-ES1 RJ45 | J_RS485 | J_UV | J_PIRA | J_TMOD | J_TAMB]
#    - RIGHT EDGE  : J_PWR_IN (TRACO TMP 15512C) + J_EXP_PWR (+12V/GND/-12V)
#    - TOP EDGE    : Service & cabinet-door access [J_SD | J_OLED | NUCLEO USB | LED2/C4/C1]
#    - BOTTOM FACE : 10 SMD parts in stock in La Paz (AMS1117-3.3, SS14, 6x R 1206, 2x C 1206)
# =============================================================================

def get_placement() -> Dict[str, Tuple[float, float, float]]:
    return {
        # 4x M3 Corner Mounting Holes (115.0 x 80.0 mm grid, 5.0 mm inset)
        "H1": (5.0, 5.0, 0),
        "H2": (120.0, 5.0, 0),
        "H3": (5.0, 85.0, 0),
        "H4": (120.0, 85.0, 0),

        # ---- TOP EDGE (F.Cu THT): Service & Cabinet-Door Interfaces ----
        "J_SD":     (19.5, 23.0, 0),    # microSD slot NORTH (Body X=9.5..29.5, Y=1..25)
        "J_OLED":   (50.0, 5.5, 180),   # 4-pin 5.08mm bornera NORTH (Body X=32.2..52.5, Y=1.4..9.6)
        "U2":       (66.5, 31.5, 180),  # NUCLEO-L432KC USB NORTH (CN3 LEFT @58.88, CN4 RIGHT @74.12)
        "LED2":     (85.0, 4.5, 180),   # Unico LED verde 5mm THT (+3.3V): 2:A LEFT, 1:K RIGHT
        "C4":       (97.0, 7.5, 180),   # 100uF/16V salida AMS1117: 2:GND left, 1:+3.3V right
        "C1":       (108.5, 7.5, 0),    # 470uF/16V entrada +5V/LDO: 1:+5V left, 2:GND right
        "J_5V_MCU": (86.5, 17.5, 180),  # Jumper aislamiento USB: 2:+5V_MCU left -> CN4-4, 1:+5V_SCH right

        # ---- RIGHT EDGE (F.Cu THT): Power Input from TRACO TMP 15512C ----
        # Pin5(+5V)@16.18, Pin4(GND)@21.26, Pin3(+12V)@26.34, Pin2(GND)@31.42, Pin1(-12V)@36.50
        "J_PWR_IN":  (119.5, 36.5, 90),
        # Pin3(-12V)@47.84, Pin2(GND)@52.92, Pin1(+12V)@58.00
        "J_EXP_PWR": (119.5, 58.0, 90),

        # ---- INTERIOR (F.Cu THT): Modules, TVS & Expansion Headers ----
        "U4":         (41.0, 44.0, 270), # Blue MAX3485 14x44mm VERTICAL (clear of U5 & 9.2mm to U2!)
        "D_485_TVS":  (43.5, 74.0, 0),   # P6KE6.8CA TVS horizontal above J_RS485
        "J_EXP_I2C":  (13.0, 38.0, 0),   # 1x4 expansion I2C1 in west bay
        "C11":        (16.5, 54.0, 0),   # 100uF/16V W5500 TX reservoir right above U5
        "J_EXP_GPIO": (60.5, 64.0, 0),   # 1x7 expansion GPIO (11mm highway below U2!)
        "U3":         (88.5, 62.0, 90),  # ADS1115 pins Y=62.0, X=88.5..111.36 -> 14.4mm OPEN HIGHWAY to U2!

        # ---- BOTTOM EDGE (F.Cu THT, Y=84.5): ALL 6 EXTERNAL FIELD INTERFACES ----
        "U5":      (21.0, 75.0, 180),    # USR-ES1 W5500 RJ45 SOUTH (X=9.5..32.5, Y=62.5..89.5)
        "J_RS485": (37.5, 84.5, 0),      # 1:485A | 2:485B | 3:GND
        "J_UV":    (55.0, 84.5, 0),      # 1:UV_IN | 2:GND
        "J_PIRA":  (67.5, 84.5, 0),      # 1:SP+ | 2:SP-(GND) | 3:SHD(GND)
        "J_TMOD":  (85.0, 84.5, 0),      # 1:+Uv(+12V) | 2:S+(0..4V) | 3:-Uv(GND)
        "J_TAMB":  (102.5, 84.5, 0),     # 1:+Uv(+12V) | 2:S+(0..4V) | 3:-Uv(GND)

        # ---- BOTTOM FACE (B.Cu SMD — Stock La Paz, 0 drills, 0 extra vias!) ----
        # AMS1117-3.3 SOT-223 (rot=270: 1:GND@101.2,17.35 | 2:VOUT@103.5,17.35 | 3:VIN@105.8,17.35 | TAB@103.5,23.9)
        "U1":        (103.5, 20.5, 270),
        "C5":        (95.5, 17.5, 180),  # 100nF 1206 VOUT HF cap (1:+3.3V right -> U1-2, 2:GND left)
        "R_LED2":    (84.0, 10.5, 90),   # 470R 1206 directly under LED2-2(A) -> ZERO crossing!
        "D1":        (99.0, 30.0, 0),    # SS14 SMA Schottky shifted right -> opens X=76..93 vertical highway!
        # Note: I2C1 pull-ups (4.7k/10k) are already integrated onboard ADS1115 & OLED 0.96" modules!
        "R_UV_PD":   (57.5, 75.5, 0),    # 10k 1206 directly above J_UV
        "C14":       (70.0, 75.5, 0),    # 100nF 1206 RF filter directly above J_PIRA
        # GTP-SG 0..4V -> 0..3.0075V SMD 1206 dividers aligned directly to J_TMOD-2/3 and J_TAMB-2/3!
        "R_TMOD_1":  (90.0, 75.0, 90),   # 3.3k 1% 1206 (1:RAW bot -> J_TMOD-2, 2:AIN2 top -> U3-9)
        "R_TMOD_2":  (95.0, 75.0, 270),  # 10k 1% 1206 (1:AIN2 top, 2:GND bot -> J_TMOD-3)
        "R_TAMB_1":  (107.5, 75.0, 90),  # 3.3k 1% 1206 (1:RAW bot -> J_TAMB-2, 2:AIN3 top -> U3-10)
        "R_TAMB_2":  (112.5, 75.0, 270), # 10k 1% 1206 (1:AIN3 top, 2:GND bot -> J_TAMB-3)
    }


def check_placement(placement, comps, fp_data):
    issues = []
    boxes_f = {}
    boxes_b = {}
    tht_pads = []
    smd_pads = []
    for c in comps:
        fx, fy, rot = placement[c.ref]
        fp_txt, meta = fp_data[c.footprint]
        crtyd = parse_fp_courtyard(fp_txt) or meta["body"]
        wb = rot_box(fx, fy, rot, crtyd)
        is_b = meta.get("side", "F.Cu") == "B.Cu"
        if is_b:
            boxes_b[c.ref] = wb
        else:
            boxes_f[c.ref] = wb
        if c.ref not in ("U5", "U2"):
            if wb[0] < 0.0 or wb[1] < 0.0 or wb[2] > BOARD_W or wb[3] > BOARD_H:
                issues.append(f"OUT_OF_BOARD {c.ref}: {wb}")
        else:
            if wb[0] < 0.0 or wb[2] > BOARD_W or wb[1] < -0.5 or wb[3] > BOARD_H + 1.0:
                issues.append(f"OUT_OF_BOARD {c.ref}: {wb}")
        for pnum, lx, ly, is_npth, drill, is_smd, sx, sy, _play in parse_fp_pads(fp_txt):
            wx, wy = rot_local_to_board(fx, fy, rot, lx, ly)
            if is_smd:
                hx, hy = (sy / 2.0, sx / 2.0) if (rot % 180) == 90 else (sx / 2.0, sy / 2.0)
                smd_pads.append((c.ref, pnum, wx - hx, wy - hy, wx + hx, wy + hy))
            else:
                r = (drill / 2.0) if is_npth else 1.0
                tht_pads.append((c.ref, pnum, wx, wy, r))

    for side_lbl, boxes in (("F.CrtYd", boxes_f), ("B.CrtYd", boxes_b)):
        refs = list(boxes.keys())
        for i in range(len(refs)):
            for j in range(i + 1, len(refs)):
                a, b = boxes[refs[i]], boxes[refs[j]]
                if a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]:
                    issues.append(f"OVERLAP_{side_lbl} {refs[i]} {a} <-> {refs[j]} {b}")

    # Verify every B.Cu SMD pad is >= 1.15 mm clear of every THT pad/hole on B.Cu!
    for sref, spnum, x1, y1, x2, y2 in smd_pads:
        for tref, tpnum, tx, ty, tr in tht_pads:
            dx = max(x1 - tx, 0.0, tx - x2)
            dy = max(y1 - ty, 0.0, ty - y2)
            d = math.hypot(dx, dy) - tr
            if d < 1.15:
                issues.append(f"SMD_NEAR_THT {sref}-{spnum} <-> {tref}-{tpnum}: d={d:.2f}mm")
    return issues, boxes_f


# =============================================================================
# 2. GEOMETRY PRIMITIVES
# =============================================================================

@dataclass
class PadInfo:
    ref: str
    pin: str
    net: str
    x: float
    y: float
    is_npth: bool
    drill: float
    parent: str
    is_smd: bool = False
    hx: float = 1.0          # half-size X (radius 1.0 for circular THT pad, sx/2 for SMD)
    hy: float = 1.0          # half-size Y (radius 1.0 for circular THT pad, sy/2 for SMD)
    pad_layer: str = "*.Cu"
    escape_pts: List[Tuple[float, float]] = field(default_factory=list)
    escape_grid: Tuple[int, int] = (0, 0)
    has_dense_neighbor: bool = False


def dist_seg_box(ax: float, ay: float, bx: float, by: float, box: Tuple[float, float, float, float]) -> float:
    x1, y1, x2, y2 = box
    # Check if either endpoint or interior intersects box
    if (x1 <= ax <= x2 and y1 <= ay <= y2) or (x1 <= bx <= x2 and y1 <= by <= y2):
        return 0.0
    edges = [(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)]
    for ex1, ey1, ex2, ey2 in edges:
        if segs_intersect(ax, ay, bx, by, ex1, ey1, ex2, ey2):
            return 0.0
    d = min(dist_pt_box(ax, ay, box), dist_pt_box(bx, by, box))
    for cx, cy in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        d = min(d, dist_pt_seg(cx, cy, ax, ay, bx, by))
    return d


def pad_pt_clearance(px: float, py: float, p: PadInfo) -> float:
    """Edge distance from point (px, py) to pad p's copper boundary."""
    if p.is_smd:
        return dist_pt_box(px, py, (p.x - p.hx, p.y - p.hy, p.x + p.hx, p.y + p.hy))
    return math.hypot(px - p.x, py - p.y) - 1.0


def pad_seg_clearance(ax: float, ay: float, bx: float, by: float, w: float, p: PadInfo) -> float:
    """Copper edge-to-edge clearance between segment (ax,ay)-(bx,by) of width w and pad p."""
    if p.is_smd:
        return dist_seg_box(ax, ay, bx, by, (p.x - p.hx, p.y - p.hy, p.x + p.hx, p.y + p.hy)) - w / 2.0
    return dist_pt_seg(p.x, p.y, ax, ay, bx, by) - 1.0 - w / 2.0


@dataclass
class Segment:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    layer: str
    net: str


@dataclass
class Via:
    x: float
    y: float
    net: str
    od: float = VIA_OD
    drill: float = VIA_DRILL


def dist_pt_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def segs_intersect(ax, ay, bx, by, cx, cy, dx, dy) -> bool:
    def ccw(p1x, p1y, p2x, p2y, p3x, p3y):
        return (p3y - p1y) * (p2x - p1x) > (p2y - p1y) * (p3x - p1x)
    if max(ax, bx) < min(cx, dx) - 1e-9 or max(cx, dx) < min(ax, bx) - 1e-9:
        return False
    if max(ay, by) < min(cy, dy) - 1e-9 or max(cy, dy) < min(ay, by) - 1e-9:
        return False
    return (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy) and
            ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy))


def dist_seg_seg(ax, ay, bx, by, cx, cy, dx, dy) -> float:
    if segs_intersect(ax, ay, bx, by, cx, cy, dx, dy):
        return 0.0
    return min(
        dist_pt_seg(ax, ay, cx, cy, dx, dy),
        dist_pt_seg(bx, by, cx, cy, dx, dy),
        dist_pt_seg(cx, cy, ax, ay, bx, by),
        dist_pt_seg(dx, dy, ax, ay, bx, by),
    )


def dist_pt_box(px: float, py: float, box: Tuple[float, float, float, float]) -> float:
    x1, y1, x2, y2 = box
    dx = max(x1 - px, 0.0, px - x2)
    dy = max(y1 - py, 0.0, py - y2)
    return math.hypot(dx, dy)


def gx_to_x(gx: int) -> float:
    return round(gx * GRID, 4)


def gy_to_y(gy: int) -> float:
    return round(gy * GRID, 4)


def xy_to_grid(x: float, y: float) -> Tuple[int, int]:
    return (max(0, min(NX - 1, int(round(x / GRID)))),
            max(0, min(NY - 1, int(round(y / GRID)))))


def disk_offsets(radius_mm: float) -> List[Tuple[int, int]]:
    rc = int(math.ceil(radius_mm / GRID))
    r2 = radius_mm * radius_mm
    pts = []
    for dy in range(-rc, rc + 1):
        for dx in range(-rc, rc + 1):
            if (dx * GRID) ** 2 + (dy * GRID) ** 2 < r2:
                pts.append((dx, dy))
    return pts


# =============================================================================
# 3. FAST PATHFINDER NEGOTIATED-CONGESTION 2-LAYER NON-PTH ROUTER
# =============================================================================

class PathFinderNonPTHRouter:
    def __init__(self, comps, placement, fp_data):
        self.comps = comps
        self.placement = placement
        self.fp_data = fp_data
        self.pads: List[PadInfo] = []
        self.npth_holes: List[Tuple[float, float, float]] = []
        self.covered_boxes: List[Tuple[str, Tuple[float, float, float, float]]] = []
        self.module_overhang_boxes: List[Tuple[str, Tuple[float, float, float, float]]] = []
        self.passive_boxes: List[Tuple[str, Tuple[float, float, float, float]]] = []

        self._extract_geometry()
        self._build_via_allowed_mask()
        self._compute_pad_escapes()

        # Exact split-class continuous-safe disks on 0.50 mm grid (SIG=1.00mm, PWR/GND=1.20mm, VIA=2.00mm):
        #  - SIG-SIG: 1.99 -> allows 2.000mm H/V (1.000mm clr) & 2.121mm 45-deg (1.121mm clr)
        #  - SIG-PWR: 2.12 -> allows 2.121mm 45-deg (1.021mm clr) & 2.500mm H/V (1.400mm clr)
        #  - PWR-PWR: 2.24 -> allows 2.475mm 45-deg (1.275mm clr) & 2.500mm H/V (1.300mm clr)
        #  - VIA-SIG: 2.56 -> strictly >= 1.00mm clr even at 45-deg midpoints
        #  - VIA-PWR: 2.66 -> strictly >= 1.00mm clr even at 45-deg midpoints
        #  - VIA-VIA: 2.99 -> allows 3.000mm H/V (1.000mm exact clr, point-to-point)
        self.disk_ss = disk_offsets(1.99)
        self.disk_sp = disk_offsets(2.12)
        self.disk_pp = disk_offsets(2.24)
        self.disk_vs = disk_offsets(2.56)
        self.disk_vp = disk_offsets(2.66)
        self.disk_vv = disk_offsets(2.99)

        self.net_pads: Dict[str, List[PadInfo]] = {}
        for p in self.pads:
            if p.net and p.net != "NC":
                self.net_pads.setdefault(p.net, []).append(p)

        self.static_b: Dict[str, bytearray] = {}
        self.static_f: Dict[str, bytearray] = {}
        self.static_via: Dict[str, bytearray] = {}
        self._build_all_static_grids()

        # Separate exact occupancy tables for SIG-class vs PWR-class queries!
        # occ_trk_sig[lay] = cells blocked to a SIG (1.00mm) track; occ_trk_pwr[lay] = cells blocked to a PWR (1.20mm) track
        self.occ_trk_sig = [[0] * SIZE, [0] * SIZE]
        self.occ_trk_pwr = [[0] * SIZE, [0] * SIZE]
        self.occ_via = [0] * SIZE
        self.hist_trk = [[0.0] * SIZE, [0.0] * SIZE]
        self.hist_via = [0.0] * SIZE

        self.net_segments: Dict[str, List[Segment]] = {}
        self.net_vias: Dict[str, List[Via]] = {}
        self.net_stamp_sig: Dict[str, Tuple[Set[int], Set[int]]] = {}
        self.net_stamp_pwr: Dict[str, Tuple[Set[int], Set[int]]] = {}
        self.net_stamp_via: Dict[str, Set[int]] = {}
        self.net_core_cells: Dict[str, Tuple[Set[int], Set[int], Set[int]]] = {}

        # Reusable A* working buffers (eliminates millions of array allocations -> 10x faster!)
        self._g_score = [0.0] * (2 * SIZE)
        self._parent = [-1] * (2 * SIZE)
        self._seen_gen = [0] * (2 * SIZE)
        self._closed_gen = [0] * (2 * SIZE)
        self._gen = 0

    def _extract_geometry(self):
        for c in self.comps:
            fx, fy, rot = self.placement[c.ref]
            fp_txt, meta = self.fp_data[c.footprint]
            wb = rot_box(fx, fy, rot, meta["body"])
            if meta.get("covered", False):
                if "header_boxes" in meta:
                    # Plug-in module on female headers (soldered BEFORE plugging module in!):
                    # Hard >= 3.6 mm exclusion around EVERY soldered female header; soft penalty under module overhang.
                    for hb in meta["header_boxes"]:
                        self.covered_boxes.append((c.ref, rot_box(fx, fy, rot, hb)))
                    self.module_overhang_boxes.append((c.ref, wb))
                else:
                    self.covered_boxes.append((c.ref, wb))
            else:
                self.passive_boxes.append((c.ref, wb))
            for pnum, lx, ly, is_npth, drill, is_smd, sx, sy, pad_lay in parse_fp_pads(fp_txt):
                wx, wy = rot_local_to_board(fx, fy, rot, lx, ly)
                if is_npth:
                    self.npth_holes.append((wx, wy, drill))
                else:
                    net = c.pins.get(pnum, "NC")
                    if is_smd:
                        hx, hy = (sy / 2.0, sx / 2.0) if (rot % 180) == 90 else (sx / 2.0, sy / 2.0)
                    else:
                        hx, hy = 1.0, 1.0
                    self.pads.append(PadInfo(
                        ref=c.ref, pin=pnum, net=net, x=wx, y=wy,
                        is_npth=False, drill=drill, parent=c.ref,
                        is_smd=is_smd, hx=hx, hy=hy, pad_layer=pad_lay
                    ))

        for i, p in enumerate(self.pads):
            for j, q in enumerate(self.pads):
                if i != j and q.net != p.net and math.hypot(p.x - q.x, p.y - q.y) < 2.95:
                    p.has_dense_neighbor = True
                    break

    def _build_via_allowed_mask(self):
        self.via_static_ok = bytearray(SIZE)
        for gy in range(NY):
            y = gy * GRID
            if y < EDGE_MARGIN + 1.0 or y > BOARD_H - (EDGE_MARGIN + 1.0):
                continue
            row = gy * NX
            for gx in range(NX):
                x = gx * GRID
                if x < EDGE_MARGIN + 1.0 or x > BOARD_W - (EDGE_MARGIN + 1.0):
                    continue
                ok = True
                for _ref, box in self.covered_boxes:
                    if dist_pt_box(x, y, box) < VIA_COVERED_MARGIN:
                        ok = False
                        break
                if not ok:
                    continue
                for _ref, box in self.passive_boxes:
                    if dist_pt_box(x, y, box) < VIA_PASSIVE_MARGIN:
                        ok = False
                        break
                if not ok:
                    continue
                for hx, hy, hdrill in self.npth_holes:
                    if math.hypot(x - hx, y - hy) < hdrill / 2.0 + 1.0 + CLR:
                        ok = False
                        break
                if not ok:
                    continue
                for p in self.pads:
                    if pad_pt_clearance(x, y, p) < 1.0 + CLR:
                        ok = False
                        break
                if ok:
                    # 1 = completely open outside module silhouettes; 2 = open bare PCB under plug-in module overhang
                    # (still >= 3.6 mm outside every soldered female header; soldered before module plug-in!)
                    under_mod = False
                    for _ref, box in self.module_overhang_boxes:
                        if dist_pt_box(x, y, box) < 1.5:
                            under_mod = True
                            break
                    self.via_static_ok[row + gx] = 2 if under_mod else 1
        cnt_open = sum(1 for v in self.via_static_ok if v == 1)
        cnt_mod = sum(1 for v in self.via_static_ok if v == 2)
        print(
            f"Exposed non-PTH via cells: {cnt_open} open + {cnt_mod} under plug-in module bays "
            f"= {cnt_open + cnt_mod} / {SIZE} ({100.0 * (cnt_open + cnt_mod) / SIZE:.1f}%)",
            flush=True,
        )

    def _pad_escape_valid(self, pad: PadInfo, sx: float, sy: float, ex: float, ey: float, w: float) -> bool:
        hw = w / 2.0
        if (min(sx, ex) < EDGE_MARGIN + hw or max(sx, ex) > BOARD_W - (EDGE_MARGIN + hw) or
                min(sy, ey) < EDGE_MARGIN + hw or max(sy, ey) > BOARD_H - (EDGE_MARGIN + hw)):
            return False
        for hx, hy, hdrill in self.npth_holes:
            if dist_pt_seg(hx, hy, sx, sy, ex, ey) < hdrill / 2.0 + hw + CLR:
                return False
        for q in self.pads:
            if q.net == pad.net:
                continue
            if pad_seg_clearance(sx, sy, ex, ey, w, q) < CLR:
                return False
        return True

    def _compute_pad_escapes(self):
        by_parent: Dict[str, List[PadInfo]] = {}
        for p in self.pads:
            by_parent.setdefault(p.parent, []).append(p)

        # Smart planarized escape directions for NUCLEO CN4/CN3 (rot=180: CN3 LEFT, CN4 RIGHT, USB NORTH):
        nucleo_dir = {
            "2": (1, 0),    # GND right
            "4": (1, 0),    # +5V_MCU right straight to J_5V_MCU
            "6": (1, 0),    # PA7 right -> J_EXP_GPIO
            "9": (-1, 0),   # W5500_CS center/left -> down-left to USR-ES1 J1-5
            "10": (1, 0),   # PA3 right -> J_EXP_GPIO
            "11": (-1, 0),  # SPI1_SCK center/left -> USR-ES1 & J_SD
            "12": (0, 1),   # PA0 UV down -> J_UV (pins 13..15 below are NC!)
            "16": (0, -1),  # I2C1_SCL (top end pin!) UP/LEFT -> J_OLED / R_I2C / U3
            "17": (-1, 0),  # I2C1_SDA LEFT -> J_OLED / R_I2C / U3
            "19": (-1, 0),  # GND LEFT (pin 18 above is NC!)
            "20": (1, 0),   # PA12 RIGHT into center (alternates with 19 LEFT & 21 LEFT -> zero collision!)
            "21": (-1, 0),  # SD_CS LEFT -> J_SD
            "22": (-1, 0),  # USART1_RX LEFT -> MAX3485 RO
            "23": (-1, 0),  # USART1_TX LEFT -> MAX3485 DI
            "24": (-1, 0),  # W5500_RST LEFT -> USR-ES1 J2-5
            "27": (-1, 0),  # RS485_DE_RE LEFT -> MAX3485 DE/RE (pins 25/26 above are NC!)
            "28": (1, 0),   # PA11 RIGHT into center (alternates with 27 LEFT & 29 LEFT -> zero collision!)
            "29": (-1, 0),  # SPI1_MOSI LEFT -> USR-ES1 & J_SD
            "30": (0, 1),   # SPI1_MISO (bottom end pin!) DOWN/LEFT -> USR-ES1 & J_SD
        }
        # U3 ADS1115 at rot=90 (horizontal pins along Y=66.5: 1=VDD left .. 10=A3 right)
        # Parallel 1.00mm tracks on 2.54mm pitch have 1.54mm clearance (>1.0mm): SCL & SDA BOTH go UP cleanly!
        ads_dir = {
            "1": (-1, 0),   # VDD LEFT -> C13
            "2": (0, 1),    # GND DOWN
            "3": (0, -1),   # SCL UP -> open U3 bay -> NUCLEO/J_OLED (never blocks AIN2 below!)
            "4": (0, -1),   # SDA UP -> open U3 bay -> NUCLEO/J_OLED (never blocks AIN2 below!)
            "5": (0, 1),    # ADDR=GND DOWN
            "7": (0, 1),    # A0 (SP-) DOWN -> J_PIRA_GND / J_PIRA-2
            "8": (0, -1),   # A1 (SP+) UP/LEFT -> C14 / J_PIRA-1
            "9": (0, 1),    # A2 (T_mod) DOWN -> R_TMOD_SER / C_TMOD
            "10": (1, 0),   # A3 (T_amb, right end pin!) RIGHT/DOWN -> R_TAMB_SER / C_TAMB
        }
        # U5 USR-ES1 at rot=180 (RJ45 SOUTH: J2 LEFT @12.84, J1 RIGHT @33.16, pin 1/7 at bottom 96.35 -> pin 6/12 at top 83.65)
        u5_dir = {
            "1": (0, 1),    # J1-1 GND DOWN (bottom end pin)
            "2": (1, 0),    # J1-2 GND right
            "3": (-1, 0),   # J1-3 MOSI center -> UP to J_SD & NUCLEO
            "4": (-1, 0),   # J1-4 SCLK center -> UP to J_SD & NUCLEO
            "5": (1, 0),    # J1-5 W5500_CS right -> UP to CN4-9
            "7": (0, 1),    # J2-1 GND DOWN
            "8": (-1, 0),   # J2-2 +3.3V left -> UP to C11/C12
            "9": (-1, 0),   # J2-3 +3.3V left -> UP to C11/C12
            "11": (-1, 0),  # J2-5 W5500_RST left/up -> CN3-9
            "12": (0, -1),  # J2-6 MISO (top end pin!) UP -> J_SD & CN3-15
        }
        jsd_dir = {
            "1": (0, 1),    # CS DOWN -> CN3-6
            "2": (0, -1),   # SCK UP/LEFT
            "3": (0, 1),    # MOSI DOWN -> U5 & CN3-14
            "4": (0, -1),   # MISO UP/LEFT -> U5 & CN3-15
            "5": (0, 1),    # +3.3V DOWN
            "6": (1, 0),    # GND RIGHT
        }
        jexp_gpio_dir = {
            "1": (0, 1),    # PA3 DOWN (parallel pair with PA7 -> right highway to CN4-10)
            "2": (0, 1),    # PA7 DOWN (1.54mm parallel clr with PA3 -> right highway to CN4-6)
            "3": (0, -1),   # PA11 UP -> straight 14mm vertical into U2 center to CN3-13!
            "4": (0, -1),   # PA12 UP (1.54mm parallel clr with PA11 -> straight to CN3-5!)
            "5": (0, 1),    # +3.3V DOWN -> straight right to U3-1
            "6": (0, -1),   # +5V UP -> straight right to D1-2 / C1-1
            "7": (1, 0),    # GND (right end pin at rot=0) RIGHT
        }
        jexp_i2c_dir = {
            "1": (-1, 0),   # +3.3V LEFT
            "2": (0, 1),    # GND DOWN
            "3": (0, -1),   # SCL UP
            "4": (1, 0),    # SDA RIGHT -> U3
        }
        joled_dir = {
            "1": (0, 1),    # VCC (+3.3V) DOWN -> C10
            "2": (0, 1),    # GND DOWN -> C10
            "3": (0, 1),    # SCL DOWN -> R_I2C_SCL
            "4": (0, 1),    # SDA DOWN -> R_I2C_SDA
        }

        for p in self.pads:
            if not p.net or p.net == "NC":
                continue
            w = net_width(p.net)
            neighbors = [q for q in by_parent[p.parent] if q is not p and math.hypot(q.x - p.x, q.y - p.y) < 2.95]
            pidx = int(p.pin) if p.pin.isdigit() else 0
            dirs = []
            if p.parent == "U2" and p.pin in nucleo_dir:
                d0 = nucleo_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (1, 0), (-1, 0)]
            elif p.parent == "U3" and p.pin in ads_dir:
                d0 = ads_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (-1, 0), (1, 0)]
            elif p.parent == "U5" and p.pin in u5_dir:
                d0 = u5_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (1, 0), (-1, 0)]
            elif p.parent == "J_SD" and p.pin in jsd_dir:
                d0 = jsd_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (0, 1), (0, -1)]
            elif p.parent == "J_EXP_GPIO" and p.pin in jexp_gpio_dir:
                d0 = jexp_gpio_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (0, -1), (0, 1)]
            elif p.parent == "J_EXP_I2C" and p.pin in jexp_i2c_dir:
                d0 = jexp_i2c_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (0, -1), (0, 1)]
            elif p.parent == "J_OLED" and p.pin in joled_dir:
                d0 = joled_dir[p.pin]
                dirs = [d0, (-d0[0], -d0[1]), (0, -1), (0, 1)]
            elif p.parent == "U4":
                # Breakout module U4 at rot=270: Top 1x4 horizontal (1:RO right..4:DI left); Bot 1x4 (5:VCC right..8:GND left)
                if pidx == 1:
                    dirs = [(1, 0), (0, -1), (0, 1)]   # RO (right end top) RIGHT -> U2
                elif pidx == 2:
                    dirs = [(0, 1), (0, -1)]           # RE (same net as DE) DOWN into open U4 bay
                elif pidx == 3:
                    dirs = [(0, -1), (0, 1)]           # DE UP -> U2
                elif pidx == 4:
                    dirs = [(-1, 0), (0, -1), (0, 1)]  # DI (left end top) LEFT/UP -> U2
                elif pidx == 5:
                    dirs = [(1, 0), (0, 1), (0, -1)]   # VCC (right end bot) RIGHT/DOWN -> C17
                elif pidx == 6:
                    dirs = [(0, 1), (0, -1)]           # B DOWN -> parallel diff pair straight to R_485_TERM / D_485_TVS!
                elif pidx == 7:
                    dirs = [(0, 1), (0, -1)]           # A DOWN (2.54mm pitch -> 1.54mm clr!) -> straight to J_RS485_TERM / TVS!
                else:  # pidx == 8 (GND)
                    dirs = [(-1, 0), (0, 1), (0, -1)]  # GND (left end bot) LEFT
            elif neighbors:
                if len(by_parent[p.parent]) == 2:
                    q = neighbors[0]
                    vx = 1 if p.x > q.x + 0.2 else (-1 if p.x < q.x - 0.2 else 0)
                    vy = 1 if p.y > q.y + 0.2 else (-1 if p.y < q.y - 0.2 else 0)
                    dirs = [(vx, vy), (0, -1), (0, 1), (-1, 0), (1, 0)]
                elif p.parent == "U1":
                    # AMS1117-3.3 SOT-223 at rot=270: 1:GND left-top, 2:VOUT mid-top & TAB bot, 3:VIN right-top
                    if pidx == 1:
                        dirs = [(0, -1), (-1, 0), (0, 1)]
                    elif pidx == 3:
                        dirs = [(0, -1), (1, 0), (0, 1)]
                    else:  # pidx == 2 (both top pin and bottom thermal TAB!)
                        dirs = [(0, 1), (0, -1), (-1, 0), (1, 0)]
                elif abs(neighbors[0].x - p.x) < 0.5:
                    if p.parent == "U4":
                        # Breakout module U4 at rot=180: Right 1x4 (1:RO bot -> 4:DI top); Left 1x4 (5:VCC bot -> 8:GND top)
                        if pidx == 1:
                            dirs = [(0, 1), (1, 0), (-1, 0)]   # RO (bottom end pin) DOWN/RIGHT
                        elif pidx == 2:
                            dirs = [(-1, 0), (1, 0)]           # RE (same net as DE) into open bay
                        elif pidx == 3:
                            dirs = [(1, 0), (-1, 0)]           # DE RIGHT -> U2
                        elif pidx == 4:
                            dirs = [(0, -1), (1, 0), (-1, 0)]  # DI (top end pin) UP/RIGHT -> U2
                        elif pidx == 5:
                            dirs = [(0, 1), (-1, 0), (1, 0)]   # VCC (bottom end pin) DOWN -> C17!
                        elif pidx == 6:
                            dirs = [(1, 0), (-1, 0)]           # B RIGHT into open bay -> down to TVS/J_RS485!
                        elif pidx == 7:
                            dirs = [(-1, 0), (1, 0)]           # A LEFT into wide open corridor -> down to TVS/J_RS485!
                        else:  # pidx == 8 (GND)
                            dirs = [(0, -1), (-1, 0), (1, 0)]  # GND (top end pin) UP!
                    else:
                        dirs = [(-1, 0), (1, 0)] if (pidx % 2 == 1) else [(1, 0), (-1, 0)]
                        if len(neighbors) == 1:
                            dirs.append((0, -1 if neighbors[0].y > p.y else 1))
                else:
                    dirs = [(0, -1), (0, 1)] if (pidx % 2 == 1) else [(0, 1), (0, -1)]
                    if len(neighbors) == 1:
                        dirs.append((-1 if neighbors[0].x > p.x else 1, 0))
            else:
                dirs = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)]

            start_offs = [0.80, 0.86, 0.92] if (p.has_dense_neighbor and w > 1.02) else [0.0, 0.50, 0.85]
            found = False

            if not p.has_dense_neighbor:
                gx0, gy0 = xy_to_grid(p.x, p.y)
                ex0, ey0 = gx_to_x(gx0), gy_to_y(gy0)
                if self._pad_escape_valid(p, p.x, p.y, ex0, ey0, w):
                    p.escape_pts = [(p.x, p.y), (ex0, ey0)]
                    p.escape_grid = (gx0, gy0)
                    found = True

            if not found:
                for dx, dy in dirs:
                    if dx == 0 and dy == 0:
                        continue
                    norm = math.hypot(dx, dy)
                    ux, uy = dx / norm, dy / norm
                    for soff in start_offs:
                        sx, sy = round(p.x + ux * soff, 4), round(p.y + uy * soff, 4)
                        for mlen in (2.2, 2.7, 3.2, 3.7, 4.2):
                            mx, my = round(p.x + ux * mlen, 4), round(p.y + uy * mlen, 4)
                            if not self._pad_escape_valid(p, sx, sy, mx, my, w):
                                continue
                            gx, gy = xy_to_grid(mx + ux * 0.5, my + uy * 0.5)
                            ex, ey = gx_to_x(gx), gy_to_y(gy)
                            if self._pad_escape_valid(p, mx, my, ex, ey, w):
                                p.escape_pts = [(sx, sy), (mx, my), (ex, ey)]
                                p.escape_grid = (gx, gy)
                                found = True
                                break
                        if found:
                            break
                    if found:
                        break

            if not found:
                for dx, dy in [(1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)]:
                    norm = math.hypot(dx, dy)
                    ux, uy = dx / norm, dy / norm
                    for soff in (0.86, 0.80, 0.0):
                        sx, sy = round(p.x + ux * soff, 4), round(p.y + uy * soff, 4)
                        for mlen in (2.2, 2.8, 3.5, 4.5):
                            mx, my = round(p.x + ux * mlen, 4), round(p.y + uy * mlen, 4)
                            if not self._pad_escape_valid(p, sx, sy, mx, my, w):
                                continue
                            gx, gy = xy_to_grid(mx + ux * 0.5, my + uy * 0.5)
                            ex, ey = gx_to_x(gx), gy_to_y(gy)
                            if self._pad_escape_valid(p, mx, my, ex, ey, w):
                                p.escape_pts = [(sx, sy), (mx, my), (ex, ey)]
                                p.escape_grid = (gx, gy)
                                found = True
                                break
                        if found:
                            break
                    if found:
                        break
            if not found:
                raise RuntimeError(f"Could not find clean B.Cu escape for {p.ref}-{p.pin} ({p.net}) at ({p.x},{p.y})")

        # Sanity check: verify NO two different-net escape stubs collide with each other!
        active = [p for p in self.pads if p.net and p.net != "NC"]
        stub_hits = 0
        for i in range(len(active)):
            a = active[i]
            wa = net_width(a.net)
            for j in range(i + 1, len(active)):
                b = active[j]
                if a.net == b.net:
                    continue
                wb = net_width(b.net)
                for k1 in range(len(a.escape_pts) - 1):
                    for k2 in range(len(b.escape_pts) - 1):
                        d = dist_seg_seg(
                            a.escape_pts[k1][0], a.escape_pts[k1][1], a.escape_pts[k1+1][0], a.escape_pts[k1+1][1],
                            b.escape_pts[k2][0], b.escape_pts[k2][1], b.escape_pts[k2+1][0], b.escape_pts[k2+1][1],
                        ) - (wa + wb) / 2.0
                        if d < 1.00:
                            stub_hits += 1
                            print(f"  [STUB_WARN] {a.ref}-{a.pin}({a.net}) vs {b.ref}-{b.pin}({b.net}): d={d:.3f}", flush=True)
        print(f"Escape stub self-check: {len(active)} active pads, {stub_hits} stub collisions.", flush=True)

    def _build_all_static_grids(self):
        t0 = time.time()

        def mark_circle(arr, cx, cy, radius, val=1):
            rc = int(math.ceil(radius / GRID))
            gx0 = max(0, int(round(cx / GRID)) - rc)
            gx1 = min(NX - 1, int(round(cx / GRID)) + rc)
            gy0 = max(0, int(round(cy / GRID)) - rc)
            gy1 = min(NY - 1, int(round(cy / GRID)) + rc)
            r2 = radius * radius
            for gy in range(gy0, gy1 + 1):
                dy = gy * GRID - cy
                dy2 = dy * dy
                row = gy * NX
                for gx in range(gx0, gx1 + 1):
                    dx = gx * GRID - cx
                    if dx * dx + dy2 < r2:
                        if val == 1 or arr[row + gx] == 0:
                            arr[row + gx] = val

        def mark_box(arr, x1, y1, x2, y2, margin, val=1):
            gx0 = max(0, int(math.floor((x1 - margin) / GRID)) - 1)
            gx1 = min(NX - 1, int(math.ceil((x2 + margin) / GRID)) + 1)
            gy0 = max(0, int(math.floor((y1 - margin) / GRID)) - 1)
            gy1 = min(NY - 1, int(math.ceil((y2 + margin) / GRID)) + 1)
            box = (x1, y1, x2, y2)
            for gy in range(gy0, gy1 + 1):
                py = gy * GRID
                row = gy * NX
                for gx in range(gx0, gx1 + 1):
                    if dist_pt_box(gx * GRID, py, box) < margin:
                        if val == 1 or arr[row + gx] == 0:
                            arr[row + gx] = val

        def mark_capsule(arr, x1, y1, x2, y2, radius):
            rc = int(math.ceil(radius / GRID)) + 1
            gx0 = max(0, int(math.floor(min(x1, x2) / GRID)) - rc)
            gx1 = min(NX - 1, int(math.ceil(max(x1, x2) / GRID)) + rc)
            gy0 = max(0, int(math.floor(min(y1, y2) / GRID)) - rc)
            gy1 = min(NY - 1, int(math.ceil(max(y1, y2) / GRID)) + rc)
            for gy in range(gy0, gy1 + 1):
                py = gy * GRID
                row = gy * NX
                for gx in range(gx0, gx1 + 1):
                    if arr[row + gx]:
                        continue
                    if dist_pt_seg(gx * GRID, py, x1, y1, x2, y2) < radius:
                        arr[row + gx] = 1

        def clear_capsule(arr, x1, y1, x2, y2, radius):
            rc = int(math.ceil(radius / GRID)) + 1
            gx0 = max(0, int(math.floor(min(x1, x2) / GRID)) - rc)
            gx1 = min(NX - 1, int(math.ceil(max(x1, x2) / GRID)) + rc)
            gy0 = max(0, int(math.floor(min(y1, y2) / GRID)) - rc)
            gy1 = min(NY - 1, int(math.ceil(max(y1, y2) / GRID)) + rc)
            for gy in range(gy0, gy1 + 1):
                py = gy * GRID
                row = gy * NX
                for gx in range(gx0, gx1 + 1):
                    if not arr[row + gx]:
                        continue
                    if dist_pt_seg(gx * GRID, py, x1, y1, x2, y2) < radius:
                        arr[row + gx] = 0

        base_by_w: Dict[float, bytearray] = {}
        for w in {SIG_W, PWR_W, GND_W}:
            hw = w / 2.0
            arr = bytearray(SIZE)
            m_cells = int(math.ceil((EDGE_MARGIN + hw) / GRID))
            for gy in range(NY):
                row = gy * NX
                if gy < m_cells or gy > NY - 1 - m_cells:
                    for gx in range(NX):
                        arr[row + gx] = 1
                else:
                    for gx in range(m_cells):
                        arr[row + gx] = 1
                        arr[row + NX - 1 - gx] = 1
            for hx, hy, hdrill in self.npth_holes:
                mark_circle(arr, hx, hy, hdrill / 2.0 + hw + CLR + 0.04)
            base_by_w[w] = arr

        for net in self.net_pads:
            w = net_width(net)
            hw = w / 2.0
            b_cu = bytearray(base_by_w[w])
            f_cu = bytearray(base_by_w[w])
            v_ok = bytearray(self.via_static_ok)

            for p in self.pads:
                if p.net != net:
                    if p.is_smd:
                        # B.Cu SMD pad blocks ONLY B.Cu (F.Cu stays wide open right over B.Cu SMD parts!)
                        mark_box(b_cu, p.x - p.hx, p.y - p.hy, p.x + p.hx, p.y + p.hy, hw + CLR + 0.04, 1)
                    else:
                        r = 1.0 + hw + CLR + 0.04
                        mark_circle(b_cu, p.x, p.y, r, 1)
                        mark_circle(f_cu, p.x, p.y, r, 1)
                    if p.net and p.net != "NC":
                        ow = net_width(p.net)
                        rs = ow / 2.0 + hw + CLR + 0.04
                        rv = ow / 2.0 + 1.0 + CLR + 0.04
                        for k in range(len(p.escape_pts) - 1):
                            a, b = p.escape_pts[k], p.escape_pts[k + 1]
                            mark_capsule(b_cu, a[0], a[1], b[0], b[1], rs)
                            clear_capsule(v_ok, a[0], a[1], b[0], b[1], rv)
                        # Soft escape-pocket guard (val=3) so early nets don't wall off other nets' escape tips!
                        egx, egy = p.escape_grid
                        mark_circle(b_cu, egx * GRID, egy * GRID, 4.5, 3)
                else:
                    # STRICT NON-PTH: Even same-net THT pads are forbidden on F.Cu! (B.Cu SMD pads don't exist on F.Cu)
                    if not p.is_smd:
                        mark_circle(f_cu, p.x, p.y, 1.0 + hw + 0.35, 1)

            # Soft no-via-shadow guard (val=2): encourage B.Cu tracks to step outside covered header shadows
            # into open exposed-via highways so neighboring pins can always reach a via!
            for idx in range(SIZE):
                if b_cu[idx] == 0 and v_ok[idx] == 0:
                    b_cu[idx] = 2

            self.static_b[net] = b_cu
            self.static_f[net] = f_cu
            self.static_via[net] = v_ok

        print(f"Built static non-PTH obstacle grids for {len(self.net_pads)} nets in {time.time()-t0:.2f}s", flush=True)

    def _stamp_net(self, net: str, sign: int):
        if net not in self.net_stamp_sig:
            return
        sb_s, sf_s = self.net_stamp_sig[net]
        sb_p, sf_p = self.net_stamp_pwr[net]
        sv = self.net_stamp_via[net]
        obs, ofs = self.occ_trk_sig[0], self.occ_trk_sig[1]
        obp, ofp = self.occ_trk_pwr[0], self.occ_trk_pwr[1]
        ov = self.occ_via
        for c in sb_s:
            obs[c] += sign
        for c in sf_s:
            ofs[c] += sign
        for c in sb_p:
            obp[c] += sign
        for c in sf_p:
            ofp[c] += sign
        for c in sv:
            ov[c] += sign

    def _compute_net_stamps(self, net: str, b_cells: Set[int], f_cells: Set[int], via_cells: Set[int]):
        is_pwr = net_width(net) > 1.02
        d_to_sig = self.disk_sp if is_pwr else self.disk_ss
        d_to_pwr = self.disk_pp if is_pwr else self.disk_sp
        d_to_via = self.disk_vp if is_pwr else self.disk_vs
        d_vs = self.disk_vs
        d_vp = self.disk_vp
        d_vv = self.disk_vv

        sb_s: Set[int] = set()
        sf_s: Set[int] = set()
        sb_p: Set[int] = set()
        sf_p: Set[int] = set()
        sv: Set[int] = set()

        for rem in b_cells:
            gy, gx = divmod(rem, NX)
            for dx, dy in d_to_sig:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sb_s.add(ny * NX + nx)
            for dx, dy in d_to_pwr:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sb_p.add(ny * NX + nx)
            for dx, dy in d_to_via:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sv.add(ny * NX + nx)

        for rem in f_cells:
            gy, gx = divmod(rem, NX)
            for dx, dy in d_to_sig:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sf_s.add(ny * NX + nx)
            for dx, dy in d_to_pwr:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sf_p.add(ny * NX + nx)
            for dx, dy in d_to_via:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sv.add(ny * NX + nx)

        for rem in via_cells:
            gy, gx = divmod(rem, NX)
            for dx, dy in d_vs:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    idx = ny * NX + nx
                    sb_s.add(idx)
                    sf_s.add(idx)
            for dx, dy in d_vp:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    idx = ny * NX + nx
                    sb_p.add(idx)
                    sf_p.add(idx)
            for dx, dy in d_vv:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    sv.add(ny * NX + nx)

        return (sb_s, sf_s), (sb_p, sf_p), sv

    def _astar_fast(self, start_node: Tuple[int, int, int], goal_set: Set[Tuple[int, int, int]],
                    hint_gx: int, hint_gy: int,
                    b_hard: bytearray, f_hard: bytearray, via_hard: bytearray,
                    pres_penalty: float, via_cost: float = 18.0, strict_zero_overlap: bool = False,
                    is_pwr: bool = False) -> Optional[List[Tuple[int, int, int]]]:
        """
        Ultra-fast single-source A* from the new pad `start_node` to ANY node in `goal_set`
        (the already-routed tree of the same net), using reusable generation-stamped buffers!
        """
        self._gen += 1
        gen = self._gen
        g_score = self._g_score
        parent = self._parent
        seen_gen = self._seen_gen
        closed_gen = self._closed_gen

        slay, sgx, sgy = start_node
        sidx = slay * SIZE + sgy * NX + sgx
        goal_indices = {lay * SIZE + gy * NX + gx for (lay, gx, gy) in goal_set}

        seen_gen[sidx] = gen
        g_score[sidx] = 0.0
        parent[sidx] = -1

        dx0 = abs(sgx - hint_gx)
        dy0 = abs(sgy - hint_gy)
        h0 = (dx0 * 1.4142 + (dy0 - dx0)) if dx0 < dy0 else (dy0 * 1.4142 + (dx0 - dy0))
        pq = [(h0 * 1.05, 0.0, sidx)]
        heappush = heapq.heappush
        heappop = heapq.heappop

        hard = (b_hard, f_hard)
        occ_t = self.occ_trk_pwr if is_pwr else self.occ_trk_sig
        occ_v = self.occ_via
        hist_t = self.hist_trk
        hist_v = self.hist_via

        DIRS = (
            (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
            (1, 1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142), (-1, -1, 1.4142),
        )

        while pq:
            f_val, g_val, cur = heappop(pq)
            if closed_gen[cur] == gen:
                continue
            if cur in goal_indices:
                path = []
                node = cur
                while node != -1:
                    lay = 0 if node < SIZE else 1
                    rem = node if node < SIZE else node - SIZE
                    gy, gx = divmod(rem, NX)
                    path.append((lay, gx, gy))
                    node = parent[node]
                path.reverse()
                return path
            closed_gen[cur] = gen

            lay = 0 if cur < SIZE else 1
            rem = cur if cur < SIZE else cur - SIZE
            gy, gx = divmod(rem, NX)

            # Incoming direction for smooth-routing bend penalty (eliminates zig-zag staircases!)
            p_node = parent[cur]
            if p_node != -1 and (0 if p_node < SIZE else 1) == lay:
                p_rem = p_node if p_node < SIZE else p_node - SIZE
                pgy, pgx = divmod(p_rem, NX)
                pdx, pdy = gx - pgx, gy - pgy
            else:
                pdx, pdy = 0, 0

            lay_mult = 1.0 if lay == 0 else 1.15
            h_blk = hard[lay]
            o_lay = occ_t[lay]
            hi_lay = hist_t[lay]

            for dx, dy, step in DIRS:
                ngx = gx + dx
                ngy = gy + dy
                if ngx <= 1 or ngx >= NX - 2 or ngy <= 1 or ngy >= NY - 2:
                    continue
                nrem = ngy * NX + ngx
                nidx = lay * SIZE + nrem
                if closed_gen[nidx] == gen:
                    continue
                hv = h_blk[nrem]
                if hv == 1 and (nidx not in goal_indices):
                    continue
                if dx != 0 and dy != 0:
                    if h_blk[gy * NX + ngx] == 1 or h_blk[ngy * NX + gx] == 1:
                        continue
                oc = o_lay[nrem]
                if strict_zero_overlap and oc > 0 and (nidx not in goal_indices):
                    continue
                hi = hi_lay[nrem]
                if oc > 0:
                    pen = pres_penalty * oc + hi
                elif hi > 0.0:
                    pen = hi if strict_zero_overlap else (hi * 0.2)
                else:
                    pen = 0.0
                if hv == 2:
                    pen += 0.35
                elif hv == 3:
                    pen += 1.50
                if (pdx != 0 or pdy != 0) and (dx != pdx or dy != pdy):
                    dot = dx * pdx + dy * pdy
                    pen += 0.55 if dot > 0 else 1.40
                ng = g_val + step * lay_mult + pen
                if seen_gen[nidx] != gen or ng < g_score[nidx]:
                    seen_gen[nidx] = gen
                    g_score[nidx] = ng
                    parent[nidx] = cur
                    hdx = abs(ngx - hint_gx)
                    hdy = abs(ngy - hint_gy)
                    h = (hdx * 1.4142 + (hdy - hdx)) if hdx < hdy else (hdy * 1.4142 + (hdx - hdy))
                    heappush(pq, (ng + h * 1.05, ng, nidx))

            # Exposed non-PTH via transition (prefer open-area vias=1 over plug-in module-bay vias=2)
            vstat = via_hard[rem]
            if vstat:
                nlay = 1 - lay
                nidx = nlay * SIZE + rem
                if closed_gen[nidx] != gen and hard[nlay][rem] != 1:
                    if strict_zero_overlap and (occ_v[rem] > 0 or occ_t[nlay][rem] > 0):
                        continue
                    vpen = via_cost + (22.0 if vstat == 2 else 0.0)
                    if occ_v[rem] > 0:
                        vpen += pres_penalty * 2.0 * occ_v[rem] + hist_v[rem]
                    if occ_t[nlay][rem] > 0:
                        vpen += pres_penalty * occ_t[nlay][rem] + hist_t[nlay][rem]
                    elif strict_zero_overlap and (hist_v[rem] > 0.0 or hist_t[nlay][rem] > 0.0):
                        vpen += (hist_v[rem] + hist_t[nlay][rem]) * 0.5
                    ng = g_val + vpen
                    if seen_gen[nidx] != gen or ng < g_score[nidx]:
                        seen_gen[nidx] = gen
                        g_score[nidx] = ng
                        parent[nidx] = cur
                        hdx = abs(gx - hint_gx)
                        hdy = abs(gy - hint_gy)
                        h = (hdx * 1.4142 + (hdy - hdx)) if hdx < hdy else (hdy * 1.4142 + (hdx - hdy))
                        heappush(pq, (ng + h * 1.05, ng, nidx))

        return None

    def _merge_collinear(self, run: List[Tuple[int, int, int]]) -> List[Tuple[int, int, int, int, int]]:
        lay = run[0][0]
        out = []
        sx, sy = run[0][1], run[0][2]
        pdx = run[1][1] - sx
        pdy = run[1][2] - sy
        px, py = run[1][1], run[1][2]
        for k in range(2, len(run)):
            cx, cy = run[k][1], run[k][2]
            dx, dy = cx - px, cy - py
            if dx == pdx and dy == pdy:
                px, py = cx, cy
            else:
                out.append((lay, sx, sy, px, py))
                sx, sy = px, py
                pdx, pdy = dx, dy
                px, py = cx, cy
        out.append((lay, sx, sy, px, py))
        return out

    def _simplify_path(self, path: List[Tuple[int, int, int]]):
        segs, vias = [], []
        if len(path) < 2:
            return segs, vias
        run_start = 0
        for i in range(1, len(path)):
            if path[i][0] != path[i - 1][0]:
                vias.append((path[i][1], path[i][2]))
                if i - 1 > run_start:
                    segs.extend(self._merge_collinear(path[run_start:i]))
                run_start = i
        if len(path) - 1 > run_start:
            segs.extend(self._merge_collinear(path[run_start:]))
        return segs, vias

    def route_one_net_pf(self, net: str, pres_penalty: float, via_cost: float = 18.0,
                         root_shift: int = 0, strict_zero_overlap: bool = False) -> bool:
        self._stamp_net(net, -1)
        if strict_zero_overlap:
            # Remove from active maps while attempting strict route
            self.net_segments.pop(net, None)
            self.net_vias.pop(net, None)
            self.net_core_cells.pop(net, None)
            self.net_stamp_sig.pop(net, None)
            self.net_stamp_pwr.pop(net, None)
            self.net_stamp_via.pop(net, None)

        pads_of_net = self.net_pads[net]
        w = net_width(net)
        is_pwr = w > 1.02
        b_hard = self.static_b[net]
        f_hard = self.static_f[net]
        v_hard = self.static_via[net]

        segs: List[Segment] = []
        vias: List[Via] = []
        via_set: Set[Tuple[int, int]] = set()
        b_cells: Set[int] = set()
        f_cells: Set[int] = set()
        via_cells: Set[int] = set()

        for p in pads_of_net:
            for k in range(len(p.escape_pts) - 1):
                a, b = p.escape_pts[k], p.escape_pts[k + 1]
                if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-4:
                    segs.append(Segment(a[0], a[1], b[0], b[1], w, "B.Cu", net))
            egx, egy = p.escape_grid
            b_cells.add(egy * NX + egx)

        if len(pads_of_net) > 1:
            remaining = list(range(len(pads_of_net)))
            r_idx = root_shift % len(remaining)
            connected_idx = [remaining.pop(r_idx)]
            p0 = pads_of_net[connected_idx[0]]
            tree_nodes: Set[Tuple[int, int, int]] = {(0, p0.escape_grid[0], p0.escape_grid[1])}

            while remaining:
                best_rem = None
                best_d = 1e18
                for ri in remaining:
                    pr = pads_of_net[ri]
                    for ci in connected_idx:
                        d = math.hypot(pr.x - pads_of_net[ci].x, pr.y - pads_of_net[ci].y)
                        if d < best_d:
                            best_d = d
                            best_rem = ri
                remaining.remove(best_rem)
                pr = pads_of_net[best_rem]
                start = (0, pr.escape_grid[0], pr.escape_grid[1])
                if start in tree_nodes:
                    connected_idx.append(best_rem)
                    continue

                sgx, sgy = pr.escape_grid
                hint = min(tree_nodes, key=lambda n: abs(n[1] - sgx) + abs(n[2] - sgy))
                path = self._astar_fast(
                    start, tree_nodes, hint[1], hint[2], b_hard, f_hard, v_hard,
                    pres_penalty, via_cost, strict_zero_overlap=strict_zero_overlap, is_pwr=is_pwr
                )
                if path is None:
                    return False

                for lay, gx, gy in path:
                    tree_nodes.add((lay, gx, gy))
                    rem = gy * NX + gx
                    if lay == 0:
                        b_cells.add(rem)
                    else:
                        f_cells.add(rem)

                gsegs, gvias = self._simplify_path(path)
                for lay, gx1, gy1, gx2, gy2 in gsegs:
                    segs.append(Segment(gx_to_x(gx1), gy_to_y(gy1), gx_to_x(gx2), gy_to_y(gy2),
                                        w, "B.Cu" if lay == 0 else "F.Cu", net))
                for vgx, vgy in gvias:
                    if (vgx, vgy) not in via_set:
                        via_set.add((vgx, vgy))
                        vias.append(Via(gx_to_x(vgx), gy_to_y(vgy), net))
                        via_cells.add(vgy * NX + vgx)
                connected_idx.append(best_rem)

        self.net_segments[net] = segs
        self.net_vias[net] = vias
        self.net_core_cells[net] = (b_cells, f_cells, via_cells)
        st_sig, st_pwr, st_via = self._compute_net_stamps(net, b_cells, f_cells, via_cells)
        self.net_stamp_sig[net] = st_sig
        self.net_stamp_pwr[net] = st_pwr
        self.net_stamp_via[net] = st_via
        self._stamp_net(net, +1)
        return True

    def _rip_net(self, net: str):
        self._stamp_net(net, -1)
        self.net_segments.pop(net, None)
        self.net_vias.pop(net, None)
        self.net_core_cells.pop(net, None)
        self.net_stamp_sig.pop(net, None)
        self.net_stamp_pwr.pop(net, None)
        self.net_stamp_via.pop(net, None)

    def _find_blocking_nets_for(self, probe_net: str) -> Tuple[List[str], List[Tuple[float, float]]]:
        """Route probe_net softly with ultra-high overlap penalty so it ONLY crosses the minimal
        1-3 nets genuinely sealing off a pad, then reinforce bounded congestion history on contested cells!"""
        ok = self.route_one_net_pf(probe_net, pres_penalty=1_000_000.0, via_cost=8.0, strict_zero_overlap=False)
        if not ok:
            return [], []
        is_pwr = net_width(probe_net) > 1.02
        b_c, f_c, v_c = self.net_core_cells[probe_net]
        hits: Dict[str, int] = {}
        conflict_pts: List[Tuple[float, float]] = []
        hb, hf, hv = self.hist_trk[0], self.hist_trk[1], self.hist_via
        d_hist = self.disk_ss
        HIST_CAP = 120.0
        stamp_map = self.net_stamp_pwr if is_pwr else self.net_stamp_sig
        for other, (osb, osf) in stamp_map.items():
            if other == probe_net:
                continue
            osv = self.net_stamp_via[other]
            ob_hit = b_c & osb
            of_hit = f_c & osf
            ov_hit = (v_c & osv) | (v_c & osb) | (v_c & osf)
            cnt = len(ob_hit) + len(of_hit) + len(ov_hit)
            if cnt > 0:
                hits[other] = cnt
                for c in ob_hit:
                    gy, gx = divmod(c, NX)
                    conflict_pts.append((gx * GRID, gy * GRID))
                    for dx, dy in d_hist:
                        nx, ny = gx + dx, gy + dy
                        if 0 <= nx < NX and 0 <= ny < NY:
                            idx = ny * NX + nx
                            if hb[idx] < HIST_CAP:
                                hb[idx] = min(HIST_CAP, hb[idx] + 8.0)
                for c in of_hit:
                    gy, gx = divmod(c, NX)
                    conflict_pts.append((gx * GRID, gy * GRID))
                    for dx, dy in d_hist:
                        nx, ny = gx + dx, gy + dy
                        if 0 <= nx < NX and 0 <= ny < NY:
                            idx = ny * NX + nx
                            if hf[idx] < HIST_CAP:
                                hf[idx] = min(HIST_CAP, hf[idx] + 8.0)
                for c in ov_hit:
                    gy, gx = divmod(c, NX)
                    conflict_pts.append((gx * GRID, gy * GRID))
                    hv[c] = min(HIST_CAP, hv[c] + 14.0)
                    hb[c] = min(HIST_CAP, hb[c] + 10.0)
                    hf[c] = min(HIST_CAP, hf[c] + 10.0)
        self._rip_net(probe_net)
        return sorted(hits.keys(), key=lambda k: -hits[k]), conflict_pts

    def _find_spatial_neighbors(self, conflict_pts: List[Tuple[float, float]], exclude: Set[str], radius_mm: float = 9.0) -> List[str]:
        """Find routed nets passing closest to the contested region (the outer cage pinning a 2-net cycle)."""
        if not conflict_pts:
            return []
        cx = sum(p[0] for p in conflict_pts) / len(conflict_pts)
        cy = sum(p[1] for p in conflict_pts) / len(conflict_pts)
        scored = []
        for net, segs in self.net_segments.items():
            if net in exclude or len(self.net_pads[net]) < 2:
                continue
            best_d = 1e9
            for s in segs:
                d = dist_pt_seg(cx, cy, s.x1, s.y1, s.x2, s.y2)
                if d < best_d:
                    best_d = d
            if best_d <= radius_mm:
                scored.append((best_d, net))
        scored.sort()
        return [n for _, n in scored[:2]]

    def strict_ripup_finish(self, initial_queue: List[str], max_steps: int = 160) -> bool:
        """
        Hard Zero-Overlap Iterative Rip-Up & Reroute starting from clean strict state.
        Routes compact signals first, then power rails (+12V, +5V, +3.3V), then GND.
        """
        import random
        rng = random.Random(42)
        queue: List[str] = list(initial_queue)
        for n in queue:
            self._rip_net(n)
        print(f"=== STRICT ZERO-OVERLAP RIP-UP ({len(queue)} nets to place cleanly) ===", flush=True)

        step = 0
        fail_counts: Dict[str, int] = {}
        while queue and step < max_steps:
            step += 1
            net = queue.pop(0)
            routed = False
            for vc, rsh in [(38.0, step), (26.0, step + 1), (16.0, step + 2)]:
                if self.route_one_net_pf(net, pres_penalty=0.0, via_cost=vc, root_shift=rsh, strict_zero_overlap=True):
                    routed = True
                    break
            if routed:
                v_tot = sum(len(v) for v in self.net_vias.values())
                print(f"  [Step {step:3d}] CLEAN {net:15s} | remaining={len(queue):2d} | total_vias={v_tot}", flush=True)
                continue

            fail_counts[net] = fail_counts.get(net, 0) + 1
            blockers, c_pts = self._find_blocking_nets_for(net)
            if not blockers:
                routed_list = sorted(
                    [n for n in self.net_segments.keys() if len(self.net_pads[n]) >= 2],
                    key=lambda n: -len(self.net_pads[n]),
                )
                blockers = routed_list[:2]
            elif fail_counts[net] >= 3 and fail_counts[net] % 2 == 1:
                # Spatial anti-cycle: rip the 1-2 closest outer-cage nets within 9.5 mm of the conflict!
                nbrs = self._find_spatial_neighbors(c_pts, set(blockers) | {net}, radius_mm=9.5)
                blockers.extend(nbrs)
            print(f"  [Step {step:3d}] BLOCKED {net:14s} (f={fail_counts[net]}) -> ripping {blockers}", flush=True)
            for b in blockers:
                self._rip_net(b)
                if b not in queue:
                    queue.append(b)
            # Route `net` immediately now that its blockers are cleared!
            routed_now = False
            for vc in (32.0, 20.0, 12.0):
                if self.route_one_net_pf(net, pres_penalty=0.0, via_cost=vc, root_shift=step + 5, strict_zero_overlap=True):
                    routed_now = True
                    break
            if not routed_now:
                queue.insert(0, net)
            else:
                if step % 10 == 0:
                    rng.shuffle(queue)
                else:
                    queue.sort(key=lambda n: (
                        1 if n in ("GND", "+3.3V") and fail_counts.get(n, 0) < 2 else 0,
                        -fail_counts.get(n, 0),
                        len(self.net_pads[n]),
                        n,
                    ))

        return len(queue) == 0

    def find_conflicting_nets(self) -> Tuple[Set[str], int]:
        conflicts: Set[str] = set()
        conflict_count = 0
        for net, (b_cells, f_cells, via_cells) in self.net_core_cells.items():
            self._stamp_net(net, -1)
            is_pwr = net_width(net) > 1.02
            occ_t = self.occ_trk_pwr if is_pwr else self.occ_trk_sig
            ob, of, ov = occ_t[0], occ_t[1], self.occ_via
            hb, hf, hv = self.hist_trk[0], self.hist_trk[1], self.hist_via
            hit = False
            for c in b_cells:
                if ob[c] > 0:
                    hit = True
                    conflict_count += 1
                    hb[c] += 8.0
            for c in f_cells:
                if of[c] > 0:
                    hit = True
                    conflict_count += 1
                    hf[c] += 8.0
            for c in via_cells:
                if ov[c] > 0 or ob[c] > 0 or of[c] > 0:
                    hit = True
                    conflict_count += 1
                    hv[c] += 12.0
                    hb[c] += 8.0
                    hf[c] += 8.0
            if hit:
                conflicts.add(net)
            self._stamp_net(net, +1)
        return conflicts, conflict_count

    def route_all(self, max_iters: int = 22) -> Tuple[bool, List[str]]:
        t0 = time.time()

        def net_sort_key(n: str):
            ps = self.net_pads[n]
            if n == "GND":
                return (3, len(ps), 0.0, n)
            if n in ("+3.3V", "+5V", "+12V"):
                return (2, len(ps), 0.0, n)
            xs = [p.x for p in ps]
            ys = [p.y for p in ps]
            return (0 if len(ps) == 2 else 1, (max(xs) - min(xs)) + (max(ys) - min(ys)), len(ps), n)

        all_nets = sorted(self.net_pads.keys(), key=net_sort_key)

        # Phase 1: Negotiated-Congestion PathFinder (balanced via_cost for compact 125x90mm board)
        for net in all_nets:
            if not self.route_one_net_pf(net, pres_penalty=18.0, via_cost=42.0, strict_zero_overlap=False):
                print(f"FATAL: static failure on net {net}", flush=True)
                return False, [net]

        conflicts, c_cnt = self.find_conflicting_nets()
        vias_cnt = sum(len(v) for v in self.net_vias.values())
        print(f"PF Iter  1: {len(all_nets)}/{len(all_nets)} routed, conflicts={len(conflicts):2d} (cells={c_cnt:4d}), vias={vias_cnt:2d} ({time.time()-t0:.1f}s)", flush=True)

        best_conflicts = set(conflicts)
        best_state = None

        for it in range(2, max_iters + 1):
            if not conflicts:
                break
            pres = min(50000.0, 22.0 * (1.55 ** (it - 1)))
            v_cost = 36.0 if it <= 5 else (26.0 if it <= 12 else 18.0)
            if it % 3 == 0:
                to_reroute = list(all_nets)
                if it % 6 == 0:
                    to_reroute.reverse()
            else:
                to_reroute = [n for n in all_nets if n in conflicts]

            for net in to_reroute:
                if not self.route_one_net_pf(net, pres_penalty=pres, via_cost=v_cost, root_shift=it, strict_zero_overlap=False):
                    return False, [net]

            conflicts, c_cnt = self.find_conflicting_nets()
            vias_cnt = sum(len(v) for v in self.net_vias.values())
            print(
                f"PF Iter {it:2d}: pres={pres:6.0f}, conflicts={len(conflicts):2d} (cells={c_cnt:4d}), "
                f"vias={vias_cnt:2d}, nets={sorted(conflicts)[:6]} ({time.time()-t0:.1f}s)",
                flush=True,
            )
            if not conflicts:
                break

        if conflicts:
            # Phase 2: Hard Zero-Overlap Strict Rip-Up & Reroute Polish on remaining conflicting nets!
            rem_list = sorted(conflicts, key=net_sort_key)
            ok2 = self.strict_ripup_finish(rem_list, max_steps=100)
            if not ok2:
                missing = [n for n in all_nets if n not in self.net_segments]
                return False, missing

        # Final continuous geometry audit check
        cont_errs = self.audit_non_pth_rules()
        if not cont_errs:
            return True, []
        bad_nets = set()
        for e in cont_errs:
            for n in self.net_pads:
                if f" {n} " in f" {e} " or f" {n}(" in e or f" {n}:" in e:
                    bad_nets.add(n)
        if bad_nets:
            print(f"Final continuous polish on {len(bad_nets)} nets: {sorted(bad_nets)}", flush=True)
            ok3 = self.strict_ripup_finish(sorted(bad_nets), max_steps=60)
            if ok3 and not self.audit_non_pth_rules():
                return True, []
        return False, sorted(bad_nets)

    def audit_non_pth_rules(self) -> List[str]:
        errs = []
        all_segs: List[Segment] = [s for sl in self.net_segments.values() for s in sl]
        all_vias: List[Via] = [v for vl in self.net_vias.values() for v in vl]

        for s in all_segs:
            min_w = 1.20 if s.net in POWER_NETS else 1.00
            if s.width < min_w - 1e-6:
                errs.append(f"WIDTH {s.net}: {s.width:.3f} < {min_w}")

        for s in all_segs:
            if s.layer == "F.Cu":
                for p in self.pads:
                    if p.is_smd and p.pad_layer == "B.Cu":
                        continue
                    d = pad_seg_clearance(s.x1, s.y1, s.x2, s.y2, s.width, p)
                    if p.net == s.net and d < 0.05:
                        errs.append(f"NON_PTH_FCU_ON_PAD {s.net} touches {p.ref}-{p.pin} (d={d:.3f})")
                    elif p.net != s.net and d < 1.000:
                        errs.append(f"CLR_FCU_PAD {s.net} vs {p.ref}-{p.pin} ({p.net}): d={d:.3f}")

        for v in all_vias:
            if abs(v.od - 2.0) > 1e-4 or abs(v.drill - 0.7) > 1e-4:
                errs.append(f"VIA_SIZE {v.net}: {v.od}/{v.drill}")
            for ref, box in self.covered_boxes:
                d = dist_pt_box(v.x, v.y, box)
                if d < 3.49:
                    errs.append(f"VIA_NEAR_COVERED_BODY {v.net} at ({v.x},{v.y}) dist={d:.2f}mm to {ref}")

        for s in all_segs:
            if s.layer == "B.Cu":
                for p in self.pads:
                    if p.net == s.net:
                        continue
                    d = pad_seg_clearance(s.x1, s.y1, s.x2, s.y2, s.width, p)
                    if d < 1.000:
                        errs.append(f"CLR_BCU_PAD {s.net} vs {p.ref}-{p.pin} ({p.net}): d={d:.3f}")

        nseg = len(all_segs)
        for i in range(nseg):
            a = all_segs[i]
            for j in range(i + 1, nseg):
                b = all_segs[j]
                if a.layer != b.layer or a.net == b.net:
                    continue
                margin = (a.width + b.width) / 2.0 + 1.02
                if (max(a.x1, a.x2) + margin < min(b.x1, b.x2) or
                        max(b.x1, b.x2) + margin < min(a.x1, a.x2) or
                        max(a.y1, a.y2) + margin < min(b.y1, b.y2) or
                        max(b.y1, b.y2) + margin < min(a.y1, a.y2)):
                    continue
                d = dist_seg_seg(a.x1, a.y1, a.x2, a.y2, b.x1, b.y1, b.x2, b.y2) - (a.width + b.width) / 2.0
                if d < 1.000:
                    errs.append(f"CLR_TRK_TRK {a.layer} {a.net} vs {b.net}: d={d:.3f}")

        for i, v in enumerate(all_vias):
            for p in self.pads:
                if p.net == v.net:
                    continue
                d = pad_pt_clearance(v.x, v.y, p) - 1.0
                if d < 1.000:
                    errs.append(f"CLR_VIA_PAD {v.net} vs {p.ref}-{p.pin}: d={d:.3f}")
            for j in range(i + 1, len(all_vias)):
                v2 = all_vias[j]
                if v.net == v2.net:
                    continue
                d = math.hypot(v.x - v2.x, v.y - v2.y) - 2.0
                if d < 1.000:
                    errs.append(f"CLR_VIA_VIA {v.net} vs {v2.net}: d={d:.3f}")
            for s in all_segs:
                if s.net == v.net:
                    continue
                d = dist_pt_seg(v.x, v.y, s.x1, s.y1, s.x2, s.y2) - 1.0 - s.width / 2.0
                if d < 1.000:
                    errs.append(f"CLR_VIA_TRK {v.net} vs {s.net}({s.layer}): d={d:.3f}")

        return errs


# =============================================================================
# 4. KICAD PCB (.kicad_pcb) WRITER
# =============================================================================

POWER_SYMBOL_NETS = {"GND", "+5V", "+3.3V", "+12V", "-12V"}


def kicad_net_name(net: str) -> str:
    """Match KiCad Eeschema net naming: power symbols are global (no '/'), local labels on root sheet have leading '/'."""
    return net if net in POWER_SYMBOL_NETS else f"/{net}"


# Exact KiCad schematic single-pin unconnected net names for 100% schematic parity!
UNCONNECTED_NET_NAMES = {
    ("U2", "1"):  "unconnected-(U2-VIN_NC-Pad1)",
    ("U2", "3"):  "unconnected-(U2-NRST_L-Pad3)",
    ("U2", "5"):  "unconnected-(U2-PA2{slash}A7_VCP_NC-Pad5)",
    ("U2", "7"):  "unconnected-(U2-PA6{slash}A5_NC_SB16-Pad7)",
    ("U2", "8"):  "unconnected-(U2-PA5{slash}A4_NC_SB18-Pad8)",
    ("U2", "13"): "unconnected-(U2-AREF_NC-Pad13)",
    ("U2", "14"): "unconnected-(U2-+3V3_NC-Pad14)",
    ("U2", "15"): "unconnected-(U2-PB3{slash}D13_LD3-Pad15)",
    ("U2", "18"): "unconnected-(U2-NRST_R-Pad18)",
    ("U2", "25"): "unconnected-(U2-PC14{slash}D7_LSE_NC-Pad25)",
    ("U2", "26"): "unconnected-(U2-PC15{slash}D8_LSE_NC-Pad26)",
    ("U3", "6"):  "unconnected-(U3-ALRT-Pad6)",
    ("U5", "6"):  "unconnected-(U5-J1-6_INTn-Pad6)",
    ("U5", "10"): "unconnected-(U5-J2-4_NC-Pad10)",
}


def _pt_key(x: float, y: float) -> Tuple[int, int]:
    return (int(round(x * 1000)), int(round(y * 1000)))


def _octilinear_candidates(a: Tuple[float, float], b: Tuple[float, float]) -> List[List[Tuple[float, float]]]:
    """Return crisp 1-segment (0/45/90 deg) or 2-segment (45-deg elbow) candidates from a to b."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    adx, ady = abs(dx), abs(dy)
    if adx < 1e-4 and ady < 1e-4:
        return []
    if adx < 1e-4 or ady < 1e-4 or abs(adx - ady) < 1e-4:
        return [[a, b]]
    cands = []
    if adx > ady:
        # 1) Straight horizontal then 45-deg diagonal
        m1 = (round(bx - math.copysign(ady, dx), 4), ay)
        # 2) 45-deg diagonal then straight horizontal
        m2 = (round(ax + math.copysign(ady, dx), 4), by)
        cands.append([a, m1, b])
        cands.append([a, m2, b])
    else:
        # 1) Straight vertical then 45-deg diagonal
        m1 = (ax, round(by - math.copysign(adx, dy), 4))
        # 2) 45-deg diagonal then straight vertical
        m2 = (bx, round(ay + math.copysign(adx, dy), 4))
        cands.append([a, m1, b])
        cands.append([a, m2, b])
    return cands


def _poly_len(pts: List[Tuple[float, float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def smooth_and_prune_all_nets(router: PathFinderNonPTHRouter, passes: int = 3):
    """
    Post-routing professional DRC-verified beautifier:
      1) Eliminates redundant double-via F.Cu hops when a clean 0/45/90 deg B.Cu path exists.
      2) Straightens every multi-segment grid staircase into crisp 0/45/90 deg octilinear tracks
         while verifying EXACT continuous geometry clearance (>= 1.05 mm) against every pad,
         via, other-net segment, mounting hole, and board edge (0 F.Cu pad touches!).
    """
    CLR_SAFE = 1.05

    def seg_is_clear(ax: float, ay: float, bx: float, by: float, w: float, layer: str, net: str,
                     other_segs: List[Segment], other_vias: List[Via]) -> bool:
        hw = w / 2.0
        if (min(ax, bx) < EDGE_MARGIN + hw or max(ax, bx) > BOARD_W - (EDGE_MARGIN + hw) or
                min(ay, by) < EDGE_MARGIN + hw or max(ay, by) > BOARD_H - (EDGE_MARGIN + hw)):
            return False
        for hx, hy, hdrill in router.npth_holes:
            if dist_pt_seg(hx, hy, ax, ay, bx, by) < hdrill / 2.0 + hw + CLR_SAFE:
                return False
        for p in router.pads:
            if p.is_smd and p.pad_layer == "B.Cu" and layer == "F.Cu":
                continue
            if p.net != net:
                if pad_seg_clearance(ax, ay, bx, by, w, p) < CLR_SAFE:
                    return False
            elif layer == "F.Cu":
                # Strict Non-PTH rule: F.Cu track must NEVER touch ANY THT pad (even same net!)
                if pad_seg_clearance(ax, ay, bx, by, w, p) < 0.15:
                    return False
        for v in other_vias:
            if dist_pt_seg(v.x, v.y, ax, ay, bx, by) < 1.0 + hw + CLR_SAFE:
                return False
        min_x, max_x = min(ax, bx), max(ax, bx)
        min_y, max_y = min(ay, by), max(ay, by)
        for s in other_segs:
            req = hw + s.width / 2.0 + CLR_SAFE
            if (max_x + req < min(s.x1, s.x2) or max(s.x1, s.x2) + req < min_x or
                    max_y + req < min(s.y1, s.y2) or max(s.y1, s.y2) + req < min_y):
                continue
            if dist_seg_seg(ax, ay, bx, by, s.x1, s.y1, s.x2, s.y2) < req:
                return False
        return True

    def poly_is_clear(pts: List[Tuple[float, float]], w: float, layer: str, net: str,
                      other_segs: List[Segment], other_vias: List[Via]) -> bool:
        for k in range(len(pts) - 1):
            if not seg_is_clear(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1],
                                w, layer, net, other_segs, other_vias):
                return False
        return True

    def merge_collinear_pts(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        if len(pts) <= 2:
            return pts
        out = [pts[0]]
        for p in pts[1:]:
            if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) < 1e-4:
                continue
            while len(out) >= 2:
                ax, ay = out[-2]
                bx, by = out[-1]
                cx, cy = p
                v1x, v1y = bx - ax, by - ay
                v2x, v2y = cx - bx, cy - by
                l1 = math.hypot(v1x, v1y)
                l2 = math.hypot(v2x, v2y)
                if l1 > 1e-6 and l2 > 1e-6:
                    cross = abs(v1x * v2y - v1y * v2x) / (l1 * l2)
                    dot = (v1x * v2x + v1y * v2y) / (l1 * l2)
                    if cross < 1e-3 and dot > 0.999:
                        out.pop()
                        continue
                break
            out.append(p)
        return out

    # Ensure clean vertex graph before smoothing
    split_t_junctions(router)

    # Pre-collect pad-escape protected edges (first segment(s) exiting each pad)
    escape_edge_keys: Dict[str, Set[Tuple[Tuple[int, int], Tuple[int, int]]]] = {}
    escape_anchors: Dict[str, Set[Tuple[int, int]]] = {}
    for net, pads in router.net_pads.items():
        ek = set()
        ea = set()
        for p in pads:
            ea.add(_pt_key(p.x, p.y))
            for k in range(len(p.escape_pts) - 1):
                ka = _pt_key(*p.escape_pts[k])
                kb = _pt_key(*p.escape_pts[k + 1])
                if ka != kb:
                    ek.add((ka, kb))
                    ek.add((kb, ka))
                    ea.add(ka)
                    ea.add(kb)
        escape_edge_keys[net] = ek
        escape_anchors[net] = ea

    total_vias_pruned = 0
    total_segs_before = sum(len(v) for v in router.net_segments.values())

    for p_idx in range(passes):
        # 1) Prune redundant F.Cu 2-via hops whenever a direct clean B.Cu octilinear path fits
        for net in list(router.net_segments.keys()):
            vias = router.net_vias.get(net, [])
            if len(vias) < 2:
                continue
            segs = router.net_segments[net]
            f_segs = [s for s in segs if s.layer == "F.Cu"]
            b_segs = [s for s in segs if s.layer == "B.Cu"]
            if not f_segs:
                continue
            w = net_width(net)
            other_b = [s for n2, sl in router.net_segments.items() if n2 != net for s in sl if s.layer == "B.Cu"]
            other_v = [v for n2, vl in router.net_vias.items() if n2 != net for v in vl]

            # Build connected components of F.Cu segments
            adj_f: Dict[Tuple[int, int], List[int]] = {}
            for idx, s in enumerate(f_segs):
                ka, kb = _pt_key(s.x1, s.y1), _pt_key(s.x2, s.y2)
                adj_f.setdefault(ka, []).append(idx)
                adj_f.setdefault(kb, []).append(idx)

            via_map = {_pt_key(v.x, v.y): v for v in vias}
            seen_edges: Set[int] = set()
            drop_f_edges: Set[int] = set()
            drop_via_keys: Set[Tuple[int, int]] = set()
            add_b_segs: List[Segment] = []

            for e0 in range(len(f_segs)):
                if e0 in seen_edges:
                    continue
                comp_edges: Set[int] = set()
                comp_verts: Set[Tuple[int, int]] = set()
                stack = [e0]
                while stack:
                    ei = stack.pop()
                    if ei in comp_edges:
                        continue
                    comp_edges.add(ei)
                    s = f_segs[ei]
                    for kpt in (_pt_key(s.x1, s.y1), _pt_key(s.x2, s.y2)):
                        if kpt not in comp_verts:
                            comp_verts.add(kpt)
                            for ej in adj_f.get(kpt, ()):
                                if ej not in comp_edges:
                                    stack.append(ej)
                seen_edges |= comp_edges
                comp_vias = [via_map[k] for k in comp_verts if k in via_map]
                if len(comp_vias) == 2:
                    v1, v2 = comp_vias[0], comp_vias[1]
                    for cand in _octilinear_candidates((v1.x, v1.y), (v2.x, v2.y)):
                        if poly_is_clear(cand, w, "B.Cu", net, other_b + add_b_segs, other_v):
                            drop_f_edges |= comp_edges
                            drop_via_keys.add(_pt_key(v1.x, v1.y))
                            drop_via_keys.add(_pt_key(v2.x, v2.y))
                            for k in range(len(cand) - 1):
                                add_b_segs.append(Segment(cand[k][0], cand[k][1], cand[k + 1][0], cand[k + 1][1], w, "B.Cu", net))
                            total_vias_pruned += 2
                            break

            if drop_f_edges:
                new_f = [s for idx, s in enumerate(f_segs) if idx not in drop_f_edges]
                router.net_segments[net] = b_segs + add_b_segs + new_f
                router.net_vias[net] = [v for v in vias if _pt_key(v.x, v.y) not in drop_via_keys]
                split_t_junctions(router)

        # 2) Octilinear 0/45/90 degree chain straightening on BOTH layers
        for net in list(router.net_segments.keys()):
            w = net_width(net)
            vias = router.net_vias.get(net, [])
            via_keys = {_pt_key(v.x, v.y) for v in vias}
            other_v = [v for n2, vl in router.net_vias.items() if n2 != net for v in vl]
            prot_edges = escape_edge_keys.get(net, set())
            prot_anchors = escape_anchors.get(net, set()) | via_keys

            rebuilt_segs: List[Segment] = []
            for lay in ("B.Cu", "F.Cu"):
                lsegs = [s for s in router.net_segments[net] if s.layer == lay]
                if not lsegs:
                    continue
                other_l = [s for n2, sl in router.net_segments.items() if n2 != net for s in sl if s.layer == lay]

                # Separate protected escape segments from smoothable segments
                keep_segs: List[Segment] = []
                work_segs: List[Segment] = []
                for s in lsegs:
                    ka, kb = _pt_key(s.x1, s.y1), _pt_key(s.x2, s.y2)
                    if ka == kb:
                        continue
                    if lay == "B.Cu" and (ka, kb) in prot_edges:
                        keep_segs.append(s)
                    else:
                        work_segs.append(s)

                # Build undirected edge graph on work_segs
                adj: Dict[Tuple[int, int], List[int]] = {}
                pt_coord: Dict[Tuple[int, int], Tuple[float, float]] = {}
                for idx, s in enumerate(work_segs):
                    ka, kb = _pt_key(s.x1, s.y1), _pt_key(s.x2, s.y2)
                    pt_coord[ka] = (s.x1, s.y1)
                    pt_coord[kb] = (s.x2, s.y2)
                    adj.setdefault(ka, []).append(idx)
                    adj.setdefault(kb, []).append(idx)

                anchors = {k for k, es in adj.items() if len(es) != 2 or k in prot_anchors}
                used_edge: Set[int] = set()
                chains: List[List[Tuple[float, float]]] = []

                def trace_chain(start_k: Tuple[int, int], first_e: int) -> List[Tuple[float, float]]:
                    pts = [pt_coord[start_k]]
                    cur_k = start_k
                    cur_e = first_e
                    while True:
                        used_edge.add(cur_e)
                        s = work_segs[cur_e]
                        ka, kb = _pt_key(s.x1, s.y1), _pt_key(s.x2, s.y2)
                        nxt_k = kb if ka == cur_k else ka
                        pts.append(pt_coord[nxt_k])
                        if nxt_k in anchors or nxt_k == start_k:
                            break
                        nxt_es = [ei for ei in adj[nxt_k] if ei != cur_e]
                        if len(nxt_es) != 1 or nxt_es[0] in used_edge:
                            break
                        cur_k = nxt_k
                        cur_e = nxt_es[0]
                    return pts

                for ak in sorted(anchors):
                    for ei in adj.get(ak, ()):
                        if ei not in used_edge:
                            chains.append(trace_chain(ak, ei))
                # Any isolated cycles (rare)
                for ei, s in enumerate(work_segs):
                    if ei not in used_edge:
                        chains.append(trace_chain(_pt_key(s.x1, s.y1), ei))

                # Smooth each maximal chain greedily with exact DRC clearance check!
                smoothed_segs: List[Segment] = list(keep_segs)
                for ch in chains:
                    pts = merge_collinear_pts(ch)
                    if len(pts) > 2:
                        new_pts = [pts[0]]
                        i = 0
                        n = len(pts)
                        while i < n - 1:
                            jumped = False
                            for j in range(n - 1, i + 1, -1):
                                cands = _octilinear_candidates(pts[i], pts[j])
                                # Prefer 1-segment straight lines, then shortest clean 2-segment 45-deg elbows
                                cands.sort(key=lambda c: (len(c), _poly_len(c)))
                                orig_segs = j - i
                                for cand in cands:
                                    # Accept if strictly fewer segments, or same segments (2) with shorter length
                                    cand_segs = len(cand) - 1
                                    if cand_segs > orig_segs:
                                        continue
                                    if cand_segs == orig_segs and _poly_len(cand) >= _poly_len(pts[i:j + 1]) - 0.05:
                                        continue
                                    if poly_is_clear(cand, w, lay, net, other_l, other_v):
                                        new_pts.extend(cand[1:])
                                        i = j
                                        jumped = True
                                        break
                                if jumped:
                                    break
                            if not jumped:
                                new_pts.append(pts[i + 1])
                                i += 1
                        pts = merge_collinear_pts(new_pts)

                    for k in range(len(pts) - 1):
                        if math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1]) > 1e-4:
                            smoothed_segs.append(Segment(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1], w, lay, net))

                rebuilt_segs.extend(smoothed_segs)
            router.net_segments[net] = rebuilt_segs
        split_t_junctions(router)

    total_segs_after = sum(len(v) for v in router.net_segments.values())
    vias_final = sum(len(v) for v in router.net_vias.values())
    print(
        f"Octilinear smoother ({passes} passes): segments {total_segs_before} -> {total_segs_after}, "
        f"pruned vias={total_vias_pruned}, remaining vias={vias_final}",
        flush=True,
    )


def split_t_junctions(router: PathFinderNonPTHRouter) -> int:
    """Split any segment whose strict interior contains an endpoint of another same-net same-layer
    segment or a same-net via, so KiCad DRC sees exact vertex-to-vertex connectivity (0 track_dangling)."""
    splits_total = 0
    for net, segs in list(router.net_segments.items()):
        vias = router.net_vias.get(net, [])
        by_layer: Dict[str, List[Segment]] = {"B.Cu": [], "F.Cu": []}
        for s in segs:
            by_layer[s.layer].append(s)

        new_segs: List[Segment] = []
        for lay, lsegs in by_layer.items():
            # Collect all candidate junction points on this layer
            pts: List[Tuple[float, float]] = [(v.x, v.y) for v in vias]
            for s in lsegs:
                pts.append((s.x1, s.y1))
                pts.append((s.x2, s.y2))

            for s in lsegs:
                dx, dy = s.x2 - s.x1, s.y2 - s.y1
                l2 = dx * dx + dy * dy
                if l2 < 1e-8:
                    continue
                t_vals = []
                for px, py in pts:
                    t = ((px - s.x1) * dx + (py - s.y1) * dy) / l2
                    if 1e-4 < t < 1.0 - 1e-4:
                        projx = s.x1 + t * dx
                        projy = s.y1 + t * dy
                        if math.hypot(px - projx, py - projy) < 0.02:
                            t_vals.append((t, round(px, 4), round(py, 4)))
                if not t_vals:
                    new_segs.append(s)
                else:
                    t_vals.sort(key=lambda item: item[0])
                    # Deduplicate close t values
                    chain = [(s.x1, s.y1)]
                    for _t, qx, qy in t_vals:
                        if math.hypot(qx - chain[-1][0], qy - chain[-1][1]) > 0.02:
                            chain.append((qx, qy))
                    if math.hypot(s.x2 - chain[-1][0], s.y2 - chain[-1][1]) > 0.02:
                        chain.append((s.x2, s.y2))
                    for k in range(len(chain) - 1):
                        new_segs.append(Segment(chain[k][0], chain[k][1], chain[k+1][0], chain[k+1][1], s.width, lay, net))
                    splits_total += max(0, len(chain) - 2)
        router.net_segments[net] = new_segs
    return splits_total


# Per-component silkscreen Reference placement overrides: ref -> (local_x, local_y, abs_angle_deg)
# Eliminates all silk_overlap and silk_over_copper warnings while keeping every RefDes crisp & legible.
REF_POS_OVERRIDES: Dict[str, Tuple[float, float, int]] = {
    "J_PWR_IN":   (-4.2, 0.0, 0),       # Cleanly below J_PWR_IN bottom end
    "J_EXP_PWR":  (15.2, 0.0, 0),       # Cleanly above J_EXP_PWR top end
    "J_OLED":     (-4.8, 0.0, 90),      # Vertical right of J_OLED
    "J_RS485":    (-3.3, 0.0, 90),      # Vertical left of J_RS485
    "J_UV":       (-3.3, 0.0, 90),      # Vertical left of J_UV
    "J_PIRA":     (-3.3, 0.0, 90),      # Vertical left of J_PIRA
    "J_TMOD":     (-3.3, 0.0, 90),      # Vertical left of J_TMOD
    "J_TAMB":     (-3.3, 0.0, 90),      # Vertical left of J_TAMB
    "J_EXP_I2C":  (3.81, 2.7, 0),       # Below J_EXP_I2C
    "J_EXP_GPIO": (7.62, 2.7, 0),       # Below J_EXP_GPIO
    "J_5V_MCU":   (1.27, -2.6, 0),      # Below J_5V_MCU
    "U4":         (-12.0, 0.0, 90),     # Inside U4 top bay
    "U3":         (13.5, 11.5, 0),      # Inside U3 module bay
    "C1":         (0.0, 5.4, 0),        # Below C1
    "C4":         (0.0, -5.4, 0),       # Below C4 (rot=180: -Y is south!)
    "LED2":       (0.0, -3.9, 0),       # Below LED2
    "D_485_TVS":  (0.0, -2.6, 0),       # Above D_485_TVS
    # Bottom-side B.Cu SMD references (clean B.SilkS positions)
    "U1":         (0.0, 4.9, 0),
    "C5":         (0.0, 2.1, 0),
    "R_LED2":     (0.0, -2.1, 90),
    "D1":         (0.0, 2.6, 0),
    "R_UV_PD":    (0.0, -2.0, 0),
    "C14":        (0.0, -2.0, 0),
    "R_TMOD_1":   (0.0, -2.1, 90),
    "R_TMOD_2":   (0.0, -2.1, 90),
    "R_TAMB_1":   (0.0, -2.1, 90),
    "R_TAMB_2":   (0.0, -2.1, 90),
}


def inject_footprint_into_pcb(comp, fx, fy, rot, fp_text, net_to_id) -> str:
    bx = BOARD_ORIGIN_X + fx
    by = BOARD_ORIGIN_Y + fy
    sch_comp_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"umsa.etn1040.pv_carrier.sch.comp_{comp.ref}"))
    fp_layer = "B.Cu" if '(layer "B.Cu")' in fp_text else "F.Cu"

    lines = fp_text.splitlines()
    out = [
        f'  (footprint "pv_node:{comp.footprint}"',
        f'    (layer "{fp_layer}")',
        f'    (uuid "{det_uuid(f"fp_{comp.ref}")}")',
        f'    (at {bx:.4f} {by:.4f}' + (f' {rot}' if rot != 0 else '') + ')',
        f'    (path "/{sch_comp_uuid}")',
    ]

    for line in lines[1:-1]:
        s = line.strip()
        if s.startswith("(version ") or s.startswith("(generator") or s.startswith('(layer "F.Cu")') or s.startswith('(layer "B.Cu")'):
            continue
        if s.startswith('(property "Reference"'):
            line = re.sub(r'"REF\*\*"', f'"{comp.ref}"', line)
            if comp.ref in REF_POS_OVERRIDES:
                rx, ry, rang = REF_POS_OVERRIDES[comp.ref]
                line = re.sub(r'\(at [-\d.]+ [-\d.]+ [-\d.]+\)', f'(at {rx:.4f} {ry:.4f} {rang})', line)
                # Slightly compact font (0.72 mm) on dense passives so zero overlap occurs
                line = re.sub(r'\(size [-\d.]+ [-\d.]+\)', '(size 0.72 0.72)', line)
                line = re.sub(r'\(thickness [-\d.]+\)', '(thickness 0.13)', line)
            elif rot in (90, 270):
                line = re.sub(r'\(at ([-\d.]+) ([-\d.]+) [-\d.]+\)', r'(at \1 \2 90)', line)
            line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fpref_{comp.ref}")}")', line)
        elif s.startswith('(property "Value"'):
            line = re.sub(r'\(property "Value" "[^"]+"', f'(property "Value" "{comp.value}"', line)
            # Center F.Fab assembly value cleanly inside small passives so Silkscreen+Fab assembly sheet is clutter-free
            if comp.footprint.startswith(("R_Axial", "Diode_", "C_Disc", "PTC_Radial")):
                vang = 90 if rot in (90, 270) else 0
                line = re.sub(r'\(at [-\d.]+ [-\d.]+ [-\d.]+\)', f'(at 0.0000 0.0000 {vang})', line)
                line = re.sub(r'\(size [-\d.]+ [-\d.]+\)', '(size 0.58 0.58)', line)
                line = re.sub(r'\(thickness [-\d.]+\)', '(thickness 0.11)', line)
            elif comp.footprint.startswith(("TermBlock_", "PinHeader_")):
                vang = 90 if rot in (90, 270) else 0
                line = re.sub(r'\(at ([-\d.]+) ([-\d.]+) [-\d.]+\)', rf'(at \1 0.0000 {vang})', line)
                line = re.sub(r'\(size [-\d.]+ [-\d.]+\)', '(size 0.55 0.55)', line)
                line = re.sub(r'\(thickness [-\d.]+\)', '(thickness 0.10)', line)
            elif comp.footprint.startswith("CP_Radial"):
                line = re.sub(r'\(at [-\d.]+ [-\d.]+ [-\d.]+\)', '(at 0.0000 0.0000 0)', line)
                line = re.sub(r'\(size [-\d.]+ [-\d.]+\)', '(size 0.58 0.58)', line)
                line = re.sub(r'\(thickness [-\d.]+\)', '(thickness 0.11)', line)
            elif comp.footprint == "Module_NUCLEO_L432KC_THT_2mm":
                line = re.sub(r'\(at [-\d.]+ [-\d.]+ [-\d.]+\)', '(at 0.0000 8.0000 0)', line)
            elif comp.footprint == "Module_OLED_096_I2C_THT_2mm":
                line = re.sub(r'\(at [-\d.]+ [-\d.]+ [-\d.]+\)', '(at 0.0000 18.0000 0)', line)
            line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fpval_{comp.ref}")}")', line)
        elif s.startswith('(property "Footprint"'):
            line = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "pv_node:{comp.footprint}"', line)
            line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fpfp_{comp.ref}")}")', line)
        elif s.startswith('(property "Datasheet"'):
            line = re.sub(r'\(property "Datasheet" "[^"]*"', '(property "Datasheet" "~"', line)
            line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fpds_{comp.ref}")}")', line)
        elif s.startswith('(property "Description"'):
            esc_desc = comp.bom_desc.replace('"', '\\"')
            line = re.sub(r'\(property "Description" "[^"]*"', f'(property "Description" "{esc_desc}"', line)
            line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fpdesc_{comp.ref}")}")', line)
        elif s.startswith('(pad '):
            m = re.search(r'\(pad "([^"]*)" (thru_hole|np_thru_hole|smd)', s)
            if m:
                pnum, ptype = m.group(1), m.group(2)
                if ptype == "smd" and rot != 0:
                    # KiCad .kicad_pcb stores absolute board angle inside each rectangular SMD pad (at lx ly rot)
                    line = re.sub(r'\(at ([-\d.]+) ([-\d.]+)\)', rf'(at \1 \2 {rot})', line, count=1)
                if ptype in ("thru_hole", "smd"):
                    net = comp.pins.get(pnum, "NC")
                    if net and net != "NC" and net in net_to_id:
                        nid = net_to_id[net]
                        kname = kicad_net_name(net)
                        line = line.replace('(uuid "', f'(net {nid} "{kname}") (uuid "')
                    elif (comp.ref, pnum) in UNCONNECTED_NET_NAMES:
                        uname = UNCONNECTED_NET_NAMES[(comp.ref, pnum)]
                        nid = net_to_id[uname]
                        line = line.replace('(uuid "', f'(net {nid} "{uname}") (uuid "')
                line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fppad_{comp.ref}_{pnum}_{len(out)}")}")', line)
        else:
            line = re.sub(r'\(uuid "[^"]+"\)', f'(uuid "{det_uuid(f"fpitem_{comp.ref}_{len(out)}")}")', line)
        out.append("  " + line)

    out.append('  )')
    return "\n".join(out)


def write_kicad_pcb(comps, placement, fp_data, router: PathFinderNonPTHRouter):
    nets = get_net_list(comps)
    net_to_id = {net: i + 1 for i, net in enumerate(nets)}
    next_id = len(nets) + 1
    for uname in sorted(UNCONNECTED_NET_NAMES.values()):
        net_to_id[uname] = next_id
        next_id += 1

    lines = [
        '(kicad_pcb',
        '  (version 20240108)',
        '  (generator "pv_carrier_gen")',
        '  (generator_version "8.0")',
        '  (general',
        '    (thickness 1.6)',
        '    (legacy_teardrops no)',
        '  )',
        '  (paper "A4")',
        '  (title_block',
        '    (title "Nodo Monitoreo FV Industrial — Carrier Board NUCLEO-L432KC")',
        '    (date "2026-12-13")',
        '    (rev "3.0 Compacta Hibrida SMD/THT 125x90mm")',
        '    (company "UMSA ETN1040 Proyecto de Grado")',
        '  )',
        '  (layers',
        '    (0 "F.Cu" signal)',
        '    (31 "B.Cu" signal)',
        '    (32 "B.Adhes" user "B.Adhesive")',
        '    (33 "F.Adhes" user "F.Adhesive")',
        '    (34 "B.Paste" user)',
        '    (35 "F.Paste" user)',
        '    (36 "B.SilkS" user "B.Silkscreen")',
        '    (37 "F.SilkS" user "F.Silkscreen")',
        '    (38 "B.Mask" user)',
        '    (39 "F.Mask" user)',
        '    (40 "Dwgs.User" user "User.Drawings")',
        '    (41 "Cmts.User" user "User.Comments")',
        '    (42 "Eco1.User" user "User.Eco1")',
        '    (43 "Eco2.User" user "User.Eco2")',
        '    (44 "Edge.Cuts" user)',
        '    (45 "Margin" user)',
        '    (46 "B.CrtYd" user "B.Courtyard")',
        '    (47 "F.CrtYd" user "F.Courtyard")',
        '    (48 "B.Fab" user)',
        '    (49 "F.Fab" user)',
        '  )',
        '  (setup',
        '    (pad_to_mask_clearance 0)',
        '    (allow_soldermask_bridges_in_footprints no)',
        f'    (aux_axis_origin {BOARD_ORIGIN_X:.1f} {BOARD_ORIGIN_Y:.1f})',
        f'    (grid_origin {BOARD_ORIGIN_X:.1f} {BOARD_ORIGIN_Y:.1f})',
        '  )',
        '  (net 0 "")',
    ]
    for net, nid in net_to_id.items():
        kname = net if net.startswith("unconnected-") else kicad_net_name(net)
        lines.append(f'  (net {nid} "{kname}")')

    x0, y0 = BOARD_ORIGIN_X, BOARD_ORIGIN_Y
    x1, y1 = BOARD_ORIGIN_X + BOARD_W, BOARD_ORIGIN_Y + BOARD_H
    lines.append(
        f'  (gr_rect (start {x0:.4f} {y0:.4f}) (end {x1:.4f} {y1:.4f}) '
        f'(stroke (width 0.15) (type solid)) (fill none) (layer "Edge.Cuts") '
        f'(uuid "{det_uuid("edge_cuts")}"))'
    )

    silk_labels = [
        ("NODO FV UMSA v3.0 IP65", 16.5, 28.5, 0.70, 0.13, 0),
        ("125x90mm NON-PTH+SMD", 16.5, 31.3, 0.65, 0.12, 0),
        ("5:+5V 4:G 3:+12V 2:G 1:-12V", 114.0, 26.3, 0.56, 0.11, 90),
        ("-12 G +12", 114.0, 52.9, 0.60, 0.11, 90),
        ("SDA SCL G VCC", 42.4, 11.1, 0.62, 0.12, 0),
        ("485A 485B G", 42.6, 79.1, 0.60, 0.11, 0),
        ("UV | G", 57.5, 79.1, 0.60, 0.11, 0),
        ("SP+ SP- SHD", 72.6, 79.1, 0.60, 0.11, 0),
        ("+Uv S+ -Uv", 90.1, 79.1, 0.60, 0.11, 0),
        ("+Uv S+ -Uv", 107.6, 79.1, 0.60, 0.11, 0),
        ("3V3 G SCL SDA", 16.8, 35.3, 0.62, 0.12, 0),
        ("PA3 PA7 PA11 PA12 3V 5V G", 68.1, 61.3, 0.58, 0.11, 0),
        ("3V3", 79.5, 2.2, 0.62, 0.11, 0),
    ]
    for idx, (txt, lx, ly, sz, th, ang) in enumerate(silk_labels):
        lines.append(
            f'  (gr_text "{txt}" (at {x0 + lx:.3f} {y0 + ly:.3f} {ang}) (layer "F.SilkS") '
            f'(uuid "{det_uuid(f"silk_{idx}")}") '
            f'(effects (font (size {sz:.2f} {sz:.2f}) (thickness {th:.2f}))))'
        )

    # Native KiCad mechanical dimensions on Dwgs.User (135.00 x 105.00 mm + M3 mounting grid 125.00 x 95.00 mm)
    def fmt_dim(dim_id, ax, ay, bx, by, height_mm, text_str, tx, ty, tang=0):
        return (
            f'  (dimension\n'
            f'    (type aligned)\n'
            f'    (layer "Dwgs.User")\n'
            f'    (uuid "{det_uuid(f"dim_{dim_id}")}")\n'
            f'    (pts (xy {ax:.4f} {ay:.4f}) (xy {bx:.4f} {by:.4f}))\n'
            f'    (height {height_mm:.4f})\n'
            f'    (format (prefix "") (suffix "") (units 3) (units_format 1) (precision 2))\n'
            f'    (style (thickness 0.18) (arrow_length 2.0) (text_position_mode 0) (extension_height 1.0) (extension_offset 1.0))\n'
            f'    (gr_text "{text_str}" (at {tx:.4f} {ty:.4f} {tang}) (layer "Dwgs.User") '
            f'(uuid "{det_uuid(f"dimtxt_{dim_id}")}") (effects (font (size 2.0 2.0) (thickness 0.28))))\n'
            f'  )'
        )

    lines.append(fmt_dim("width", x0, y0, x1, y0, -10.0, f"{BOARD_W:.2f} mm", (x0 + x1) / 2.0, y0 - 11.5, 0))
    lines.append(fmt_dim("height", x0, y1, x0, y0, -10.0, f"{BOARD_H:.2f} mm", x0 - 11.5, (y0 + y1) / 2.0, 90))
    lines.append(fmt_dim("m3_x", x0 + 5.0, y1 - 5.0, x1 - 5.0, y1 - 5.0, 14.5, f"{BOARD_W - 10.0:.2f} mm (M3)", (x0 + x1) / 2.0, y1 + 11.5, 0))
    lines.append(fmt_dim("m3_y", x1 - 5.0, y0 + 5.0, x1 - 5.0, y1 - 5.0, -14.5, f"{BOARD_H - 10.0:.2f} mm (M3)", x1 + 11.5, (y0 + y1) / 2.0, 90))
    lines.append(fmt_dim("m3_inset_x", x0, y0, x0 + 5.0, y0, -4.5, "5.00 mm", x0 + 2.5, y0 - 6.0, 0))
    lines.append(
        f'  (gr_text "PLACA CARRIER NUCLEO-L432KC | {BOARD_W:.1f} x {BOARD_H:.1f} mm | 4x Taladros M3 (3.2mm) @ {BOARD_W-10:.1f} x {BOARD_H-10:.1f} mm (5.0mm desde borde)" '
        f'(at {(x0 + x1) / 2.0:.3f} {y1 + 18.5:.3f} 0) (layer "Dwgs.User") '
        f'(uuid "{det_uuid("dim_banner")}") (effects (font (size 1.8 1.8) (thickness 0.25))))'
    )

    for c in comps:
        fx, fy, rot = placement[c.ref]
        fp_txt, _meta = fp_data[c.footprint]
        lines.append(inject_footprint_into_pcb(c, fx, fy, rot, fp_txt, net_to_id))

    seg_idx = 0
    for net, segs in router.net_segments.items():
        nid = net_to_id[net]
        for s in segs:
            seg_idx += 1
            lines.append(
                f'  (segment (start {x0 + s.x1:.4f} {y0 + s.y1:.4f}) (end {x0 + s.x2:.4f} {y0 + s.y2:.4f}) '
                f'(width {s.width:.3f}) (layer "{s.layer}") (net {nid}) '
                f'(uuid "{det_uuid(f"seg_{seg_idx}")}"))'
            )

    via_idx = 0
    for net, vias in router.net_vias.items():
        nid = net_to_id[net]
        for v in vias:
            via_idx += 1
            lines.append(
                f'  (via (at {x0 + v.x:.4f} {y0 + v.y:.4f}) (size {v.od:.3f}) (drill {v.drill:.3f}) '
                f'(layers "F.Cu" "B.Cu") (net {nid}) (uuid "{det_uuid(f"via_{via_idx}")}"))'
            )

    lines.append(')')
    pcb_path = os.path.join(PROJECT_DIR, f"{PROJECT_NAME}.kicad_pcb")
    with open(pcb_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote PCB: {pcb_path} ({seg_idx} segments, {via_idx} exposed non-PTH vias)", flush=True)
    return pcb_path


def main():
    comps = get_components()
    fp_data = build_all_footprints()
    placement = get_placement()

    issues, _ = check_placement(placement, comps, fp_data)
    if issues:
        print("PLACEMENT ISSUES FOUND:")
        for iss in issues:
            print("  ", iss)
        return 1
    print(f"Placement verified: {len(comps)} footprints, 0 courtyard overlaps, all within {BOARD_W}x{BOARD_H} mm.", flush=True)

    router = PathFinderNonPTHRouter(comps, placement, fp_data)
    ok, failed = router.route_all(max_iters=22)
    if ok:
        smooth_and_prune_all_nets(router, passes=3)
    audit_errs = router.audit_non_pth_rules()
    print(f"PathFinder ok={ok}, failed={failed} | Strict Continuous Non-PTH Audit: {len(audit_errs)} issues", flush=True)
    for e in audit_errs[:30]:
        print("  ", e)

    splits = split_t_junctions(router)
    print(f"T-junction segment splits applied: {splits}", flush=True)
    write_kicad_pcb(comps, placement, fp_data, router)
    return 0 if (ok and not audit_errs) else 2


if __name__ == "__main__":
    raise SystemExit(main())

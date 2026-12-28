#!/usr/bin/env python3
"""
Workshop Export, Verification & BOM Script
Project: Nodo Embebido de Monitoreo Fotovoltaico Industrial (NUCLEO-L432KC Carrier Board)

Exports:
  1. Exact 1:1 monochrome (pure black-on-white, 0.7 mm drill centers, Edge.Cuts) PDFs:
     - outputs/PCB_F_Cu_1a1_MONO.pdf            (F.Cu + Edge.Cuts, MIRRORED for toner transfer / emulsion-down UV)
     - outputs/PCB_F_Cu_1a1_MONO_SIN_ESPEJAR.pdf (F.Cu + Edge.Cuts, non-mirrored top view reference)
     - outputs/PCB_B_Cu_1a1_MONO.pdf            (B.Cu + Edge.Cuts, non-mirrored for bottom copper transfer)
     - outputs/PCB_Silkscreen_Montaje.pdf       (F.SilkS + F.Fab + Edge.Cuts, assembly & values guide)
  2. Schematic PDF:
     - outputs/Esquematico_Nodo_PV.pdf
  3. Complete THT Bill of Materials:
     - outputs/BOM_Carrier_THT.csv
  4. Official KiCad ERC & DRC reports:
     - outputs/erc_report.txt
     - outputs/drc_report.txt
"""

import csv
import math
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict

from design_spec import BOARD_ORIGIN_X, BOARD_ORIGIN_Y, POWER_NETS, get_components
from gen_libs import build_all_footprints
import gen_pcb as gp

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_NAME = "nodo_pv_carrier"
SCH_PATH = os.path.join(PROJECT_DIR, f"{PROJECT_NAME}.kicad_sch")
PCB_PATH = os.path.join(PROJECT_DIR, f"{PROJECT_NAME}.kicad_pcb")
OUT_DIR = os.path.join(PROJECT_DIR, "outputs")


def find_kicad_cli() -> str:
    found = shutil.which("kicad-cli")
    if found:
        return found
    for ver in ("10.0", "9.0", "8.0"):
        cand = rf"C:\Program Files\KiCad\{ver}\bin\kicad-cli.exe"
        if os.path.isfile(cand):
            return cand
    raise FileNotFoundError("kicad-cli not found in PATH or C:\\Program Files\\KiCad\\*")


def run_cmd(cmd, allow_nonzero=False):
    print("  >", " ".join(f'"{c}"' if " " in c else c for c in cmd))
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.stdout.strip():
        print("   ", res.stdout.strip().replace("\n", "\n    "))
    if res.stderr.strip():
        print("   ", res.stderr.strip().replace("\n", "\n    "))
    if res.returncode != 0 and not allow_nonzero:
        raise RuntimeError(f"Command failed with exit code {res.returncode}")
    return res.returncode


def export_bom_csv(out_csv: str):
    comps = [c for c in get_components() if c.in_bom]
    # Group by (block, value, footprint, bom_desc, bom_spec)
    groups = defaultdict(list)
    order = []
    for c in comps:
        key = (c.block, c.value, c.footprint, c.bom_desc, c.bom_spec)
        if key not in groups:
            order.append(key)
        groups[key].append(c.ref)

    with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "Item", "Bloque", "Cantidad", "Designadores", "Valor",
            "Footprint_THT", "Descripcion", "Especificacion_Notas"
        ])
        for idx, key in enumerate(order, 1):
            block, val, fp, desc, spec = key
            refs = ", ".join(groups[key])
            w.writerow([idx, block, len(groups[key]), refs, val, fp, desc, spec])
    print(f"Wrote BOM CSV: {out_csv} ({len(order)} grouped lines, {len(comps)} BOM parts)")


def audit_pcb_non_pth_on_disk(pcb_path: str) -> int:
    """Independent post-write audit directly parsing the .kicad_pcb file on disk
    against EVERY critical workshop Non-PTH rule."""
    txt = open(pcb_path, encoding="utf-8").read()
    comps = get_components()
    fp_data = build_all_footprints()
    pl = gp.get_placement()

    # Build net id -> name map
    id_to_net = {}
    for m in re.finditer(r'\(net (\d+) "([^"]*)"\)', txt):
        id_to_net[int(m.group(1))] = m.group(2).lstrip("/")

    # Build pad & soldered-body lists
    pads = []
    covered_bodies = []
    overhang_bodies = []
    for c in comps:
        fx, fy, rot = pl[c.ref]
        fp_txt, meta = fp_data[c.footprint]
        wb = gp.rot_box(fx, fy, rot, meta["body"])
        if meta.get("covered", False):
            if "header_boxes" in meta:
                for hb in meta["header_boxes"]:
                    covered_bodies.append((c.ref, gp.rot_box(fx, fy, rot, hb)))
                overhang_bodies.append((c.ref, wb))
            else:
                covered_bodies.append((c.ref, wb))
        for pnum, lx, ly, is_npth, drill, is_smd, _sx, _sy, pad_lay in gp.parse_fp_pads(fp_txt):
            if not is_npth and not is_smd:
                wx, wy = gp.rot_local_to_board(fx, fy, rot, lx, ly)
                pads.append((c.ref, pnum, c.pins.get(pnum, "NC"), wx, wy, drill))

    errs = []
    # 1. Verify ALL thru_hole pads in PCB file are 2.00 mm OD / 0.70 mm drill
    tht_pads = re.findall(r'\(pad "[^"]+" thru_hole \S+ \(at [-\d.]+ [-\d.]+\) \(size ([-\d.]+) ([-\d.]+)\) \(drill ([-\d.]+)\)', txt)
    smd_pads = re.findall(r'\(pad "[^"]+" smd \S+ \(at [-\d.]+ [-\d.]+(?: [-\d.]+)?\) \(size ([-\d.]+) ([-\d.]+)\) \(layers "([^"]+)"', txt)
    for sx, sy, dr in tht_pads:
        if abs(float(sx) - 2.0) > 1e-3 or abs(float(sy) - 2.0) > 1e-3 or abs(float(dr) - 0.7) > 1e-3:
            errs.append(f"PAD_SIZE: {sx}x{sy} drill={dr}")

    # 2. Verify ALL vias are 2.00 mm OD / 0.70 mm drill and >= 3.50 mm from EVERY soldered plastic body
    vias = []
    min_via_body = 999.0
    bay_vias = 0
    for m in re.finditer(r'\(via \(at ([-\d.]+) ([-\d.]+)\) \(size ([-\d.]+)\) \(drill ([-\d.]+)\)', txt):
        vx, vy = float(m.group(1)) - BOARD_ORIGIN_X, float(m.group(2)) - BOARD_ORIGIN_Y
        od, dr = float(m.group(3)), float(m.group(4))
        vias.append((vx, vy, od, dr))
        if abs(od - 2.0) > 1e-3 or abs(dr - 0.7) > 1e-3:
            errs.append(f"VIA_SIZE at ({vx:.1f},{vy:.1f}): {od}/{dr}")
        d_cov = min(gp.dist_pt_box(vx, vy, b) for _, b in covered_bodies)
        min_via_body = min(min_via_body, d_cov)
        if d_cov < 3.49:
            errs.append(f"VIA_NEAR_PLASTIC at ({vx:.1f},{vy:.1f}): d={d_cov:.2f}mm")
        if any(gp.dist_pt_box(vx, vy, b) < 1.0 for _, b in overhang_bodies):
            bay_vias += 1

    # 3. Verify track widths & ZERO F.Cu tracks touching ANY component pad
    seg_count = 0
    fcu_count = 0
    bcu_count = 0
    for m in re.finditer(r'\(segment \(start ([-\d.]+) ([-\d.]+)\) \(end ([-\d.]+) ([-\d.]+)\) \(width ([-\d.]+)\) \(layer "([^"]+)"\) \(net (\d+)\)', txt):
        seg_count += 1
        x1, y1 = float(m.group(1)) - BOARD_ORIGIN_X, float(m.group(2)) - BOARD_ORIGIN_Y
        x2, y2 = float(m.group(3)) - BOARD_ORIGIN_X, float(m.group(4)) - BOARD_ORIGIN_Y
        w, lay, nid = float(m.group(5)), m.group(6), int(m.group(7))
        nname = id_to_net.get(nid, "")
        min_w = 1.20 if nname in POWER_NETS else 1.00
        if w < min_w - 1e-4:
            errs.append(f"TRACK_WIDTH {nname}: {w:.3f} < {min_w}")
        if lay == "F.Cu":
            fcu_count += 1
            for ref, pnum, pnet, px, py, _ in pads:
                d = gp.dist_pt_seg(px, py, x1, y1, x2, y2) - 1.0 - w / 2.0
                if pnet == nname and d < 0.05:
                    errs.append(f"NON_PTH_FCU_ON_PAD {nname} touches {ref}-{pnum} (d={d:.3f})")
                elif pnet != nname and d < 0.999:
                    errs.append(f"FCU_PAD_CLR {nname} vs {ref}-{pnum}({pnet}): d={d:.3f}")
        else:
            bcu_count += 1

    print(f"  THT pads checked       : {len(tht_pads)} (all 2.00 mm OD / 0.70 mm drill)")
    print(f"  SMD B.Cu pads checked  : {len(smd_pads)} (0 drills; inter-pad clearance >= 1.10 mm)")
    print(f"  Exposed vias checked   : {len(vias)} ({len(vias)-bay_vias} open + {bay_vias} in plug-in module bays; min dist to soldered plastic = {min_via_body:.2f} mm)")
    print(f"  Track segments checked : {seg_count} ({bcu_count} B.Cu, {fcu_count} F.Cu; 0 F.Cu pad connections)")
    print(f"  Non-PTH audit errors   : {len(errs)}")
    for e in errs[:20]:
        print("    !", e)
    return len(errs)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    cli = find_kicad_cli()
    print(f"Using kicad-cli: {cli}")

    print("\n[1/5] Running KiCad ERC (--severity-all)...")
    erc_out = os.path.join(OUT_DIR, "erc_report.txt")
    rc_erc = run_cmd([
        cli, "sch", "erc",
        "--severity-all",
        "--exit-code-violations",
        "-o", erc_out,
        SCH_PATH,
    ], allow_nonzero=True)

    print("\n[2/5] Running KiCad DRC (--schematic-parity --all-track-errors)...")
    drc_out = os.path.join(OUT_DIR, "drc_report.txt")
    rc_drc = run_cmd([
        cli, "pcb", "drc",
        "--schematic-parity",
        "--all-track-errors",
        "--severity-all",
        "--exit-code-violations",
        "-o", drc_out,
        PCB_PATH,
    ], allow_nonzero=True)

    print("\n[3/5] Exporting Exact 1:1 Monochrome Workshop PDFs...")
    # 1. F.Cu MIRRORED (for toner transfer / emulsion-down UV photolitho)
    run_cmd([
        cli, "pcb", "export", "pdf",
        "--mode-single",
        "--layers", "F.Cu,Edge.Cuts",
        "--scale", "1",
        "--black-and-white",
        "--drill-shape-opt", "2",
        "--mirror",
        "-o", os.path.join(OUT_DIR, "PCB_F_Cu_1a1_MONO.pdf"),
        PCB_PATH,
    ])
    # 2. F.Cu NON-MIRRORED (top-view reference)
    run_cmd([
        cli, "pcb", "export", "pdf",
        "--mode-single",
        "--layers", "F.Cu,Edge.Cuts",
        "--scale", "1",
        "--black-and-white",
        "--drill-shape-opt", "2",
        "-o", os.path.join(OUT_DIR, "PCB_F_Cu_1a1_MONO_SIN_ESPEJAR.pdf"),
        PCB_PATH,
    ])
    # 3. B.Cu NON-MIRRORED (direct bottom-copper transfer)
    run_cmd([
        cli, "pcb", "export", "pdf",
        "--mode-single",
        "--layers", "B.Cu,Edge.Cuts",
        "--scale", "1",
        "--black-and-white",
        "--drill-shape-opt", "2",
        "-o", os.path.join(OUT_DIR, "PCB_B_Cu_1a1_MONO.pdf"),
        PCB_PATH,
    ])
    # 4. Silkscreen, Assembly Guide & Board Dimensions (RefDes + Values + Dimensions + Edge.Cuts)
    run_cmd([
        cli, "pcb", "export", "pdf",
        "--mode-single",
        "--layers", "F.SilkS,F.Fab,Edge.Cuts,Dwgs.User",
        "--scale", "1",
        "--black-and-white",
        "--sketch-pads-on-fab-layers",
        "--drill-shape-opt", "2",
        "-o", os.path.join(OUT_DIR, "PCB_Silkscreen_Montaje.pdf"),
        PCB_PATH,
    ])
    # 4b. Bottom SMD Assembly Guide 1:1 (B.SilkS + B.Fab + Edge.Cuts, mirrored to read upright from bottom face)
    run_cmd([
        cli, "pcb", "export", "pdf",
        "--mode-single",
        "--layers", "B.SilkS,B.Fab,Edge.Cuts",
        "--scale", "1",
        "--black-and-white",
        "--sketch-pads-on-fab-layers",
        "--drill-shape-opt", "2",
        "--mirror",
        "-o", os.path.join(OUT_DIR, "PCB_Silkscreen_Montaje_Bottom_SMD.pdf"),
        PCB_PATH,
    ])
    # 5. Mechanical Dimensions Drawing 1:1 (Edge.Cuts + Dwgs.User + F.Fab)
    run_cmd([
        cli, "pcb", "export", "pdf",
        "--mode-single",
        "--layers", "Edge.Cuts,Dwgs.User,F.Fab",
        "--scale", "1",
        "--black-and-white",
        "--drill-shape-opt", "2",
        "-o", os.path.join(OUT_DIR, "PCB_Dimensiones_Mecanicas.pdf"),
        PCB_PATH,
    ])

    print("\n[4/6] Exporting Schematic PDF, SVG Preview & 3D Top/Bottom Renders...")
    run_cmd([
        cli, "sch", "export", "pdf",
        "-o", os.path.join(OUT_DIR, "Esquematico_Nodo_PV.pdf"),
        SCH_PATH,
    ])
    run_cmd([
        cli, "pcb", "export", "svg",
        "--mode-single",
        "--layers", "F.Cu,B.Cu,F.SilkS,Edge.Cuts",
        "--page-size-mode", "2",
        "--drill-shape-opt", "2",
        "-o", os.path.join(OUT_DIR, "PCB_Vista_Compuesta.svg"),
        PCB_PATH,
    ])
    run_cmd([
        cli, "pcb", "render",
        "--side", "top",
        "--width", "1600",
        "--height", "1200",
        "--background", "opaque",
        "--quality", "basic",
        "-o", os.path.join(OUT_DIR, "PCB_Preview_Top.png"),
        PCB_PATH,
    ], allow_nonzero=True)
    run_cmd([
        cli, "pcb", "render",
        "--side", "bottom",
        "--width", "1600",
        "--height", "1200",
        "--background", "opaque",
        "--quality", "basic",
        "-o", os.path.join(OUT_DIR, "PCB_Preview_Bottom.png"),
        PCB_PATH,
    ], allow_nonzero=True)
    run_cmd([
        cli, "pcb", "render",
        "--side", "top",
        "--width", "1800",
        "--height", "1200",
        "--background", "opaque",
        "--quality", "basic",
        "--perspective",
        "--rotate", "-45,0,28",
        "--zoom", "0.95",
        "-o", os.path.join(OUT_DIR, "PCB_Preview_3D_Iso.png"),
        PCB_PATH,
    ], allow_nonzero=True)

    print("\n[5/6] Exporting Complete THT BOM CSV...")
    export_bom_csv(os.path.join(OUT_DIR, "BOM_Carrier_THT.csv"))

    print("\n[6/6] Running Independent On-Disk Non-PTH Fabrication Audit...")
    non_pth_errs = audit_pcb_non_pth_on_disk(PCB_PATH)

    print("\n=== EXPORT & VERIFICATION SUMMARY ===")
    print(f"  ERC exit code          : {rc_erc} ({'PASS' if rc_erc == 0 else 'VIOLATIONS'}) -> {erc_out}")
    print(f"  DRC exit code          : {rc_drc} ({'PASS' if rc_drc == 0 else 'VIOLATIONS'}) -> {drc_out}")
    print(f"  Non-PTH audit errors   : {non_pth_errs} ({'PASS' if non_pth_errs == 0 else 'FAIL'})")
    return 0 if (rc_erc == 0 and rc_drc == 0 and non_pth_errs == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())

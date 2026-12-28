#!/usr/bin/env python3
"""
Local KiCad Symbol & Non-PTH THT Footprint Library Generator
Project: Nodo Embebido de Monitoreo Fotovoltaico Industrial (NUCLEO-L432KC Carrier Board)
Workshop Non-PTH Rules:
  - ALL THT pads: 2.0 mm outer diameter, 0.7 mm drill diameter
  - Mounting holes: M3 3.2 mm NPTH (and optional M2 2.2 mm NPTH on OLED module)
  - Compatible with KiCad 8, 9, and 10
"""

import os
import math
import uuid

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBS_DIR = os.path.join(PROJECT_DIR, "libs")
FP_DIR = os.path.join(LIBS_DIR, "pv_node.pretty")
SYM_PATH = os.path.join(LIBS_DIR, "pv_node.kicad_sym")

PAD_OD = 2.0
PAD_DRILL = 0.7


def det_uuid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"umsa.etn1040.pv_carrier.{seed}"))


# =============================================================================
# 1. FOOTPRINT GENERATOR (ALL THT PADS 2.0 mm OD / 0.7 mm DRILL)
# =============================================================================

def fmt_pad(num, x, y, shape="circle", pad_type="thru_hole", od=PAD_OD, drill=PAD_DRILL):
    if pad_type == "np_thru_hole":
        return (
            f'  (pad "" np_thru_hole circle (at {x:.4f} {y:.4f}) (size {drill:.4f} {drill:.4f}) '
            f'(drill {drill:.4f}) (layers "*.Cu" "*.Mask") (uuid "{det_uuid(f"npth_{num}_{x}_{y}")}"))'
        )
    # Workshop Non-PTH rule: ALL THT pads strictly 2.0 mm circular OD / 0.7 mm drill
    # (eliminates diagonal corner encroachment on 2.54 mm headers while keeping Pin-1 silkscreen markers)
    return (
        f'  (pad "{num}" thru_hole circle (at {x:.4f} {y:.4f}) (size {od:.4f} {od:.4f}) '
        f'(drill {drill:.4f}) (layers "*.Cu" "*.Mask") (uuid "{det_uuid(f"pad_{num}_{x}_{y}")}"))'
    )


def fmt_smd_pad(num, x, y, sx, sy, layer="B.Cu", shape="roundrect"):
    mask = "B.Mask" if layer == "B.Cu" else "F.Mask"
    paste = "B.Paste" if layer == "B.Cu" else "F.Paste"
    return (
        f'  (pad "{num}" smd {shape} (at {x:.4f} {y:.4f}) (size {sx:.4f} {sy:.4f}) '
        f'(layers "{layer}" "{mask}" "{paste}") (roundrect_rratio 0.20) '
        f'(uuid "{det_uuid(f"smd_{layer}_{num}_{x}_{y}")}"))'
    )


def fmt_line(x1, y1, x2, y2, layer="F.SilkS", width=0.15):
    return (
        f'  (fp_line (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) '
        f'(stroke (width {width:.3f}) (type solid)) (layer "{layer}") '
        f'(uuid "{det_uuid(f"line_{layer}_{x1}_{y1}_{x2}_{y2}")}"))'
    )


def fmt_rect(x1, y1, x2, y2, layer="F.SilkS", width=0.15):
    return (
        f'  (fp_rect (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) '
        f'(stroke (width {width:.3f}) (type solid)) (fill none) (layer "{layer}") '
        f'(uuid "{det_uuid(f"rect_{layer}_{x1}_{y1}_{x2}_{y2}")}"))'
    )


def fmt_circle(cx, cy, r, layer="F.SilkS", width=0.15):
    return (
        f'  (fp_circle (center {cx:.4f} {cy:.4f}) (end {cx + r:.4f} {cy:.4f}) '
        f'(stroke (width {width:.3f}) (type solid)) (fill none) (layer "{layer}") '
        f'(uuid "{det_uuid(f"circ_{layer}_{cx}_{cy}_{r}")}"))'
    )


def fmt_text(text, x, y, layer="F.SilkS", size=0.9, thickness=0.15, angle=0):
    return (
        f'  (fp_text user "{text}" (at {x:.4f} {y:.4f} {angle}) (layer "{layer}") '
        f'(uuid "{det_uuid(f"txt_{layer}_{text}_{x}_{y}")}") '
        f'(effects (font (size {size:.2f} {size:.2f}) (thickness {thickness:.2f}))))'
    )


def fmt_model(filename, offset=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0), rotate=(0.0, 0.0, 0.0)):
    return (
        f'  (model "${{KIPRJMOD}}/libs/3dmodels/{filename}"\n'
        f'    (offset (xyz {offset[0]:.4f} {offset[1]:.4f} {offset[2]:.4f}))\n'
        f'    (scale (xyz {scale[0]:.4f} {scale[1]:.4f} {scale[2]:.4f}))\n'
        f'    (rotate (xyz {rotate[0]:.4f} {rotate[1]:.4f} {rotate[2]:.4f}))\n'
        f'  )'
    )


def wrap_footprint(name, descr, tags, body_lines, ref_pos=(0, -3.0), val_pos=(0, 3.0),
                   crtyd_box=None, covered_body_box=None, exclude_from_bom=False, model_spec=None,
                   is_smd=False, side="F.Cu"):
    """
    Create a KiCad 8/9/10 compatible .kicad_mod string with portable 3D model link.
    Supports both F.Cu through_hole and B.Cu/F.Cu smd footprints cleanly.
    """
    silk_lay = "B.SilkS" if side == "B.Cu" else "F.SilkS"
    fab_lay = "B.Fab" if side == "B.Cu" else "F.Fab"
    crtyd_lay = "B.CrtYd" if side == "B.Cu" else "F.CrtYd"
    just = " (justify mirror)" if side == "B.Cu" else ""
    if is_smd:
        attr_str = "  (attr smd exclude_from_bom)" if exclude_from_bom else "  (attr smd)"
    else:
        attr_str = "  (attr through_hole exclude_from_bom)" if exclude_from_bom else "  (attr through_hole)"
    lines = [
        f'(footprint "{name}"',
        '  (version 20240108)',
        '  (generator "pv_carrier_gen")',
        '  (generator_version "8.0")',
        f'  (layer "{side}")',
        f'  (descr "{descr}")',
        f'  (tags "{tags}")',
        f'  (property "Reference" "REF**" (at {ref_pos[0]:.4f} {ref_pos[1]:.4f} 0) (layer "{silk_lay}") '
        f'(uuid "{det_uuid(f"{name}_ref")}") (effects (font (size 0.8 0.8) (thickness 0.13)){just}))',
        f'  (property "Value" "{name}" (at {val_pos[0]:.4f} {val_pos[1]:.4f} 0) (layer "{fab_lay}") '
        f'(uuid "{det_uuid(f"{name}_val")}") (effects (font (size 0.8 0.8) (thickness 0.13)){just}))',
        f'  (property "Footprint" "" (at 0 0 0) (unlocked yes) (layer "{fab_lay}") (hide yes) '
        f'(uuid "{det_uuid(f"{name}_fp")}") (effects (font (size 1.0 1.0) (thickness 0.15))))',
        f'  (property "Datasheet" "" (at 0 0 0) (unlocked yes) (layer "{fab_lay}") (hide yes) '
        f'(uuid "{det_uuid(f"{name}_ds")}") (effects (font (size 1.0 1.0) (thickness 0.15))))',
        f'  (property "Description" "" (at 0 0 0) (unlocked yes) (layer "{fab_lay}") (hide yes) '
        f'(uuid "{det_uuid(f"{name}_desc")}") (effects (font (size 1.0 1.0) (thickness 0.15))))',
        attr_str,
    ]
    if crtyd_box is not None:
        x1, y1, x2, y2 = crtyd_box
        lines.append(fmt_rect(x1, y1, x2, y2, layer=crtyd_lay, width=0.05))
    lines.extend(body_lines)
    if model_spec is not None:
        mfile, moff, mrot = model_spec
        lines.append(fmt_model(mfile, offset=moff, rotate=mrot))
    lines.append(')')
    return "\n".join(lines) + "\n"


def build_all_footprints():
    """Return dict of footprint_name -> (mod_text, metadata_dict)."""
    fps = {}

    # 1. Terminal blocks 5.08 mm (2, 3, 4, 5 pins)
    # Wire entry faces +Y (downward) in local 0-deg orientation; pins along X: pin 1 at x=0, pin N at x=(N-1)*5.08
    for n in (2, 3, 4, 5):
        name = f"TermBlock_1x0{n}_P5.08mm_THT_2mm"
        w = n * 5.08
        x_left = -2.54
        x_right = (n - 1) * 5.08 + 2.54
        cx = (n - 1) * 5.08 / 2.0
        # Body extends y=-4.1 (back) to y=+4.1 (wire entry front)
        body = [
            fmt_rect(x_left, -4.1, x_right, 4.1, "F.SilkS", 0.15),
            fmt_line(x_left, 2.8, x_right, 2.8, "F.SilkS", 0.15),  # wire entry side line
            fmt_rect(x_left, -4.1, x_right, 4.1, "F.Fab", 0.10),
        ]
        for i in range(n):
            px = i * 5.08
            body.append(fmt_pad(str(i + 1), px, 0.0, shape="roundrect" if i == 0 else "circle"))
        crtyd = (x_left - 0.5, -4.6, x_right + 0.5, 4.6)
        txt = wrap_footprint(
            name,
            f"Screw Terminal Block 1x{n} P5.08mm Non-PTH 2.0/0.7mm",
            f"terminal block 5.08mm {n}pin THT",
            body,
            ref_pos=(cx, -5.4),
            val_pos=(cx, 5.4),
            crtyd_box=crtyd,
            model_spec=(f"TerminalBlock_1x0{n}_P5.08mm.step", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        )
        fps[name] = (txt, {"body": (x_left, -4.1, x_right, 4.1), "covered": True})

    # 2. Pin headers 2.54 mm (1x2, 1x4, 1x7)
    for n in (2, 4, 7):
        name = f"PinHeader_1x0{n}_P2.54mm_THT_2mm"
        x_left = -1.27
        x_right = (n - 1) * 2.54 + 1.27
        cx = (n - 1) * 2.54 / 2.0
        body = [
            fmt_rect(x_left, -1.27, x_right, 1.27, "F.SilkS", 0.15),
            fmt_rect(x_left, -1.27, x_right, 1.27, "F.Fab", 0.10),
            fmt_line(-1.6, -1.6, -0.5, -1.6, "F.SilkS", 0.2),  # Pin 1 marker
            fmt_line(-1.6, -1.6, -1.6, -0.5, "F.SilkS", 0.2),
        ]
        for i in range(n):
            body.append(fmt_pad(str(i + 1), i * 2.54, 0.0, shape="roundrect" if i == 0 else "circle"))
        crtyd = (x_left - 0.5, -1.77, x_right + 0.5, 1.77)
        txt = wrap_footprint(
            name,
            f"Pin Header 1x{n} P2.54mm Non-PTH 2.0/0.7mm",
            f"header 2.54mm 1x{n} THT",
            body,
            ref_pos=(cx, -2.8),
            val_pos=(cx, 2.8),
            crtyd_box=crtyd,
            model_spec=(f"PinHeader_1x0{n}_P2.54mm.step", (0.0, 0.0, 0.0), (0.0, 0.0, -90.0)),
        )
        fps[name] = (txt, {"body": (x_left, -1.27, x_right, 1.27), "covered": True})

    # 3. NUCLEO-L432KC (UM1956 Arduino Nano format)
    # Top view, ST-LINK USB at BOTTOM (+Y).
    # Origin (0, 0) = center between CN4-1 and CN3-1? Let's make Origin = center of the 2x15 header rectangle!
    # CN4 (left): X = -7.62 mm; Pin 1 at BOTTOM Y = +17.78 mm, Pin 15 at TOP Y = -17.78 mm.
    # CN3 (right): X = +7.62 mm; Pin 1 (pad 16) at BOTTOM Y = +17.78 mm, Pin 15 (pad 30) at TOP Y = -17.78 mm.
    # Row spacing: 7.62 - (-7.62) = 15.24 mm (600 mil) EXACT!
    # Board outline: 18.54 mm wide (-9.27..+9.27) x 50.29 mm tall (-20.32 top .. +29.97 bottom incl. USB)
    name = "Module_NUCLEO_L432KC_THT_2mm"
    body = [
        # Outer NUCLEO PCB outline on F.SilkS & F.Fab
        fmt_rect(-9.27, -20.32, 9.27, 29.97, "F.SilkS", 0.15),
        fmt_rect(-9.27, -20.32, 9.27, 29.97, "F.Fab", 0.10),
        # CN4 & CN3 female header plastic outlines
        fmt_rect(-8.89, -19.05, -6.35, 19.05, "F.SilkS", 0.12),
        fmt_rect(6.35, -19.05, 8.89, 19.05, "F.SilkS", 0.12),
        # USB ST-LINK indicator at bottom
        fmt_rect(-4.0, 24.5, 4.0, 31.0, "F.SilkS", 0.15),
        fmt_text("USB ST-LINK", 0.0, 22.8, "F.SilkS", 0.85, 0.14),
        fmt_text("NUCLEO-L432KC", 0.0, -2.0, "F.Fab", 1.0, 0.16),
        fmt_text("NUCLEO", 0.0, -2.0, "F.SilkS", 0.9, 0.15),
        fmt_text("L432KC", 0.0, 0.5, "F.SilkS", 0.9, 0.15),
        fmt_text("CN4", -4.2, 17.78, "F.SilkS", 0.9, 0.15),
        fmt_text("CN3", 4.2, 17.78, "F.SilkS", 0.9, 0.15),
        fmt_text("1", -4.8, 17.78 - 2.0, "F.SilkS", 0.8, 0.14),
        fmt_text("15", -4.8, -17.78, "F.SilkS", 0.8, 0.14),
        fmt_text("1", 4.8, 17.78 - 2.0, "F.SilkS", 0.8, 0.14),
        fmt_text("15", 4.8, -17.78, "F.SilkS", 0.8, 0.14),
    ]
    # CN4: pads 1..15 (1 at bottom Y=+17.78 -> 15 at top Y=-17.78)
    for i in range(15):
        pin = i + 1
        py = 17.78 - i * 2.54
        body.append(fmt_pad(str(pin), -7.62, py, shape="roundrect" if pin == 1 else "circle"))
    # CN3: pads 16..30 (CN3-1 = pad 16 at bottom Y=+17.78 -> CN3-15 = pad 30 at top Y=-17.78)
    for i in range(15):
        pin = 16 + i
        py = 17.78 - i * 2.54
        body.append(fmt_pad(str(pin), 7.62, py, shape="roundrect" if pin == 16 else "circle"))
    crtyd = (-9.77, -20.82, 9.77, 31.5)
    txt = wrap_footprint(
        name,
        "STM32 NUCLEO-L432KC Dual 1x15 Female Header P2.54mm Row15.24mm Non-PTH 2.0/0.7mm",
        "NUCLEO-L432KC STM32 Arduino Nano 15.24mm THT",
        body,
        ref_pos=(0.0, -22.2),
        val_pos=(0.0, 2.0),
        crtyd_box=crtyd,
        model_spec=("Module_NUCLEO_L432KC.wrl", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {
        "body": (-9.27, -20.32, 9.27, 29.97),
        "header_boxes": [(-8.89, -19.05, -6.35, 19.05), (6.35, -19.05, 8.89, 19.05)],
        "covered": True,
    })

    # 4. USR-ES1 (W5500 Ethernet, WIZ820io form factor)
    # Top view, RJ45 mouth pointing UP (-Y, toward outer board edge).
    # Row separation J1 <-> J2 = 20.32 mm (800 mil): J1 at X=-10.16, J2 at X=+10.16.
    # J1 (left, pads 1..6): Pin 1 at front near RJ45 (Y=-6.35) -> Pin 6 at rear (Y=+6.35).
    # J2 (right, pads 7..12 = J2-1..J2-6): Pin 1 (pad 7) at front (Y=-6.35) -> Pin 6 (pad 12) at rear (Y=+6.35).
    # PCB size: 23.0 mm wide (-11.5..+11.5) x 25.0 mm deep (-12.5..+12.5).
    name = "Module_USR_ES1_W5500_THT_2mm"
    body = [
        fmt_rect(-11.5, -12.5, 11.5, 12.5, "F.SilkS", 0.15),
        fmt_rect(-11.5, -12.5, 11.5, 12.5, "F.Fab", 0.10),
        # RJ45 body outline protruding to top edge (-Y)
        fmt_rect(-8.0, -14.5, 8.0, 6.5, "F.SilkS", 0.15),
        fmt_text("RJ45 -> BORDE", 0.0, -10.5, "F.SilkS", 0.9, 0.15),
        fmt_text("USR-ES1 W5500", 0.0, 0.0, "F.SilkS", 1.0, 0.16),
        fmt_text("J1", -7.2, -6.35, "F.SilkS", 0.85, 0.14),
        fmt_text("J2", 7.2, -6.35, "F.SilkS", 0.85, 0.14),
        # Header outlines
        fmt_rect(-11.43, -7.62, -8.89, 7.62, "F.SilkS", 0.12),
        fmt_rect(8.89, -7.62, 11.43, 7.62, "F.SilkS", 0.12),
    ]
    for i in range(6):
        py = -6.35 + i * 2.54
        body.append(fmt_pad(str(i + 1), -10.16, py, shape="roundrect" if i == 0 else "circle"))
        body.append(fmt_pad(str(i + 7), 10.16, py, shape="roundrect" if i == 0 else "circle"))
    crtyd = (-12.0, -15.0, 12.0, 13.0)
    txt = wrap_footprint(
        name,
        "USR-ES1 W5500 Ethernet Module Dual 1x6 P2.54mm Row20.32mm Non-PTH 2.0/0.7mm",
        "USR-ES1 W5500 WIZ820io Ethernet 20.32mm THT",
        body,
        ref_pos=(0.0, 10.5),
        val_pos=(0.0, 4.0),
        crtyd_box=crtyd,
        model_spec=("Module_USR_ES1_W5500.wrl", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {
        "body": (-11.5, -14.5, 11.5, 12.5),
        "header_boxes": [(-11.43, -7.62, -8.89, 7.62), (8.89, -7.62, 11.43, 7.62)],
        "covered": True,
    })

    # 5. (OLED is now off-board via compact 1x4 male PinHeader_1x04_P2.54mm_THT_2mm — no bulky on-board OLED outline!)

    # 6. ADS1115 1x10 Module (GY-ADS1115, 28 x 18 mm)
    # Origin at pin 1? Let's place pins vertically along X=0:
    # Pin 1 (VDD) at Y=0, Pin 10 (A3) at Y=+22.86 (or top-to-bottom 1..10).
    # Module body extends to the RIGHT (+X: -1.5 .. +16.5, Y: -1.5 .. +24.36) — wait:
    # Let's check: when rotated 0 deg, pins are on the LEFT edge of the ADS1115 PCB (X=0), body extends X = -1.5 .. +16.5.
    # If we rotate 180 deg, pins are on the RIGHT edge, body extends LEFT, and Pin 1 is at BOTTOM, Pin 10 at TOP!
    name = "Module_ADS1115_1x10_THT_2mm"
    body = [
        fmt_rect(-1.5, -1.5, 16.5, 24.36, "F.SilkS", 0.15),
        fmt_rect(-1.5, -1.5, 16.5, 24.36, "F.Fab", 0.10),
        fmt_rect(-1.27, -1.27, 1.27, 24.13, "F.SilkS", 0.12),
        fmt_text("ADS1115", 9.0, 8.5, "F.SilkS", 0.85, 0.14),
        fmt_text("0x48", 9.0, 14.5, "F.SilkS", 0.85, 0.14),
    ]
    pin_lbls = ["VDD", "GND", "SCL", "SDA", "ADR", "ALR", "A0", "A1", "A2", "A3"]
    for i, lbl in enumerate(pin_lbls):
        py = i * 2.54
        body.append(fmt_pad(str(i + 1), 0.0, py, shape="roundrect" if i == 0 else "circle"))
        body.append(fmt_text(lbl, 3.3, py, "F.SilkS", 0.7, 0.12))
    crtyd = (-2.0, -2.0, 17.0, 24.86)
    txt = wrap_footprint(
        name,
        "ADS1115 16-bit I2C ADC Module 1x10 P2.54mm Non-PTH 2.0/0.7mm",
        "ADS1115 ADC I2C 1x10 THT",
        body,
        ref_pos=(7.5, -3.2),
        val_pos=(7.5, 25.8),
        crtyd_box=crtyd,
        model_spec=("Module_ADS1115.wrl", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {
        "body": (-1.5, -1.5, 16.5, 24.36),
        "header_boxes": [(-1.27, -1.27, 1.27, 24.13)],
        "covered": True,
    })

    # 7. microSD SPI 3.3V Module (1x6 header P2.54mm, card slot pointing UP -Y toward board edge)
    # Pins along X: Pin 1 (CS) at X=-6.35 .. Pin 6 (GND) at X=+6.35, Y=0.
    # Module body extends UP from header: X=-10.0..+10.0 (20 mm), Y=-22.0..+2.0 (24 mm).
    name = "Module_microSD_1x06_THT_2mm"
    body = [
        fmt_rect(-10.0, -22.0, 10.0, 2.0, "F.SilkS", 0.15),
        fmt_rect(-10.0, -22.0, 10.0, 2.0, "F.Fab", 0.10),
        fmt_rect(-7.62, -1.27, 7.62, 1.27, "F.SilkS", 0.12),
        fmt_text("SLOT SD -> BORDE", 0.0, -18.5, "F.SilkS", 0.85, 0.15),
        fmt_text("microSD 3.3V", 0.0, -11.0, "F.SilkS", 1.0, 0.16),
        fmt_text("CS SCK MO MI 3V G", 0.0, -3.5, "F.SilkS", 0.72, 0.13),
    ]
    for i in range(6):
        px = -6.35 + i * 2.54
        body.append(fmt_pad(str(i + 1), px, 0.0, shape="roundrect" if i == 0 else "circle"))
    crtyd = (-10.5, -22.5, 10.5, 2.5)
    txt = wrap_footprint(
        name,
        "microSD SPI 3.3V Module 1x6 P2.54mm Non-PTH 2.0/0.7mm",
        "microSD SPI 3.3V 1x6 THT",
        body,
        ref_pos=(0.0, -7.0),
        val_pos=(0.0, 3.2),
        crtyd_box=crtyd,
        model_spec=("Module_microSD_SPI.wrl", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {
        "body": (-10.0, -22.0, 10.0, 2.0),
        "header_boxes": [(-7.62, -1.27, 7.62, 1.27)],
        "covered": True,
    })

    # 8. Blue TTL-to-RS485 MAX3485 Breakout Module (44.0 x 14.0 mm, two 1x4 headers at X=±20.32 mm = 40.64 mm pitch)
    # Exact pinout from user photo (top view, logic left, 2-pin green terminal + power/bus right):
    #   Left header  (X=-20.32 mm, top->bot): 1:RO, 2:RE, 3:DE, 4:DI
    #   Right header (X=+20.32 mm, top->bot): 5:VCC, 6:B, 7:A, 8:GND
    name = "Module_MAX3485_Breakout_THT_2mm"
    body = [
        fmt_rect(-22.0, -7.0, 22.0, 7.0, "F.SilkS", 0.15),
        fmt_rect(-22.0, -7.0, 22.0, 7.0, "F.Fab", 0.10),
        # Female header outlines
        fmt_rect(-21.59, -5.08, -19.05, 5.08, "F.SilkS", 0.12),
        fmt_rect(19.05, -5.08, 21.59, 5.08, "F.SilkS", 0.12),
        # On-board 2-pin green screw terminal outline
        fmt_rect(8.2, -5.1, 15.8, 5.1, "F.SilkS", 0.12),
        fmt_text("MAX3485", -6.5, 0.0, "F.SilkS", 0.80, 0.14),
        fmt_text("TTL-RS485", 1.0, 0.0, "F.SilkS", 0.78, 0.14),
        fmt_text("B A", 12.0, 0.0, "F.SilkS", 0.8, 0.14, angle=90),
    ]
    left_lbls = ["RO", "RE", "DE", "DI"]
    right_lbls = ["VCC", "B", "A", "GND"]
    for i, lbl in enumerate(left_lbls):
        py = -3.81 + i * 2.54
        body.append(fmt_pad(str(i + 1), -20.32, py, shape="circle"))
        body.append(fmt_text(lbl, -16.8, py, "F.SilkS", 0.72, 0.12))
    for i, lbl in enumerate(right_lbls):
        py = -3.81 + i * 2.54
        body.append(fmt_pad(str(i + 5), 20.32, py, shape="circle"))
        body.append(fmt_text(lbl, 17.3, py, "F.SilkS", 0.68, 0.12))
    crtyd = (-22.5, -7.5, 22.5, 7.5)
    txt = wrap_footprint(
        name,
        "MAX3485 TTL-to-RS485 Breakout Module Dual 1x4 P2.54mm Row40.64mm Non-PTH 2.0/0.7mm",
        "MAX3485 MAX485 RS485 breakout module 44x14mm THT",
        body,
        ref_pos=(-3.0, 4.8),
        val_pos=(-3.0, -4.8),
        crtyd_box=crtyd,
        model_spec=("Module_MAX3485_Breakout.wrl", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {
        "body": (-22.0, -7.0, 22.0, 7.0),
        "header_boxes": [(-21.59, -5.08, -19.05, 5.08), (19.05, -5.08, 21.59, 5.08)],
        "covered": True,
    })

    # 9. TO-220-3 Vertical (LD1117V33 / LM1117T-3.3)
    # Looking from front (printed face): Pin 1 (GND) left (-2.54), Pin 2 (VOUT) center (0), Pin 3 (VIN) right (+2.54)
    # Metallic TAB is on the BACK (-Y side, Y=-2.5..-3.8 mm); extra heatsink clearance behind (-Y to -8.0 mm)
    name = "TO-220-3_Vertical_THT_2mm"
    body = [
        fmt_rect(-5.2, -3.6, 5.2, 1.8, "F.SilkS", 0.15),
        fmt_rect(-5.2, -3.6, 5.2, -2.2, "F.SilkS", 0.25),  # thick metal tab bar
        fmt_rect(-5.2, -3.6, 5.2, 1.8, "F.Fab", 0.10),
        fmt_text("TAB", 0.0, -4.6, "F.SilkS", 0.8, 0.14),
        fmt_text("1:G 2:O 3:I", 0.0, 3.0, "F.SilkS", 0.75, 0.13),
        fmt_pad("1", -2.54, 0.0, shape="roundrect"),
        fmt_pad("2", 0.0, 0.0, shape="circle"),
        fmt_pad("3", 2.54, 0.0, shape="circle"),
    ]
    crtyd = (-5.7, -5.5, 5.7, 2.3)
    txt = wrap_footprint(
        name,
        "TO-220-3 Vertical LD1117V33 Non-PTH 2.0/0.7mm",
        "TO-220 LDO LD1117V33 LM1117T THT",
        body,
        ref_pos=(0.0, -6.5),
        val_pos=(0.0, 4.4),
        crtyd_box=crtyd,
        model_spec=("TO-220-3_Vertical.step", (-2.54, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {
        "body": (-5.2, -4.5, 5.2, 1.8),
        "covered": True,
    })

    # 10. Axial Resistors (1/4W, pitch 10.16 mm)
    name = "R_Axial_P10.16mm_THT_2mm"
    body = [
        fmt_rect(-3.4, -1.35, 3.4, 1.35, "F.SilkS", 0.15),
        fmt_rect(-3.4, -1.35, 3.4, 1.35, "F.Fab", 0.10),
        fmt_line(-5.08, 0.0, -3.4, 0.0, "F.Fab", 0.12),
        fmt_line(3.4, 0.0, 5.08, 0.0, "F.Fab", 0.12),
        fmt_pad("1", -5.08, 0.0, shape="circle"),
        fmt_pad("2", 5.08, 0.0, shape="circle"),
    ]
    crtyd = (-6.58, -1.85, 6.58, 1.85)
    txt = wrap_footprint(
        name,
        "Axial Resistor 1/4W P10.16mm Non-PTH 2.0/0.7mm",
        "resistor axial 10.16mm THT",
        body,
        ref_pos=(0.0, -2.4),
        val_pos=(0.0, 2.4),
        crtyd_box=crtyd,
        model_spec=("R_Axial_P10.16mm.step", (-5.08, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {"body": (-6.1, -1.5, 6.1, 1.5), "covered": False})

    # 11. Axial Diodes: DO-35 (Zener, P10.16mm), DO-41 (1N5819, P10.16mm), DO-15 (P6KE6.8CA TVS, P12.70mm)
    # KiCad standard diode pin numbering: Pin 1 = Cathode (K, band on left -X), Pin 2 = Anode (A, right +X)
    for name, pitch, bw, bh, bidir, step_name in [
        ("Diode_DO35_P10.16mm_THT_2mm", 10.16, 2.4, 1.15, False, "D_DO35_P10.16mm.step"),
        ("Diode_DO41_P10.16mm_THT_2mm", 10.16, 2.8, 1.45, False, "D_DO41_P10.16mm.step"),
        ("Diode_DO15_P12.70mm_THT_2mm", 12.70, 3.8, 1.90, True, "D_DO15_P12.70mm.step"),
    ]:
        hp = pitch / 2.0
        body = [
            fmt_rect(-bw, -bh, bw, bh, "F.SilkS", 0.15),
            fmt_rect(-bw, -bh, bw, bh, "F.Fab", 0.10),
            fmt_line(-hp, 0.0, -bw, 0.0, "F.Fab", 0.12),
            fmt_line(bw, 0.0, hp, 0.0, "F.Fab", 0.12),
            fmt_pad("1", -hp, 0.0, shape="roundrect" if not bidir else "circle"),
            fmt_pad("2", hp, 0.0, shape="circle"),
        ]
        if not bidir:
            # Cathode band near pin 1 (-X)
            body.append(fmt_line(-bw + 0.6, -bh, -bw + 0.6, bh, "F.SilkS", 0.35))
            body.append(fmt_line(-bw + 1.0, -bh, -bw + 1.0, bh, "F.SilkS", 0.25))
        else:
            # Bidirectional TVS symbol mark in center
            body.append(fmt_line(-0.5, -bh + 0.3, -0.5, bh - 0.3, "F.SilkS", 0.2))
            body.append(fmt_line(0.5, -bh + 0.3, 0.5, bh - 0.3, "F.SilkS", 0.2))
        crtyd = (-hp - 1.5, -bh - 0.5, hp + 1.5, bh + 0.5)
        txt = wrap_footprint(
            name,
            f"Axial Diode {name} Non-PTH 2.0/0.7mm (Pin1=K, Pin2=A)",
            "diode axial THT",
            body,
            ref_pos=(0.0, -bh - 1.2),
            val_pos=(0.0, bh + 1.2),
            crtyd_box=crtyd,
            model_spec=(step_name, (-hp, 0.0, 0.0), (0.0, 0.0, 0.0)),
        )
        fps[name] = (txt, {"body": (-hp - 1.0, -bh - 0.2, hp + 1.0, bh + 0.2), "covered": False})

    # 12. Ceramic disc capacitor 100 nF (P5.08mm)
    name = "C_Disc_D5.0mm_P5.08mm_THT_2mm"
    body = [
        fmt_rect(-3.85, -1.55, 3.85, 1.55, "F.SilkS", 0.15),
        fmt_rect(-3.6, -1.4, 3.6, 1.4, "F.Fab", 0.10),
        fmt_pad("1", -2.54, 0.0, shape="circle"),
        fmt_pad("2", 2.54, 0.0, shape="circle"),
    ]
    crtyd = (-4.2, -2.0, 4.2, 2.0)
    txt = wrap_footprint(
        name,
        "Ceramic Disc Capacitor P5.08mm Non-PTH 2.0/0.7mm",
        "capacitor ceramic 5.08mm THT",
        body,
        ref_pos=(0.0, -2.5),
        val_pos=(0.0, 2.5),
        crtyd_box=crtyd,
        model_spec=("C_Disc_D5.0mm_P5.00mm.step", (-2.50, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {"body": (-3.6, -1.5, 3.6, 1.5), "covered": False})

    # 13. Electrolytic radial capacitors (Pin 1 = +, Pin 2 = -)
    for name, diam, pitch, step_name, offx in [
        ("CP_Radial_D10.0mm_P5.00mm_THT_2mm", 10.0, 5.00, "CP_Radial_D10.0mm_P5.00mm.step", -2.50),
        ("CP_Radial_D8.0mm_P3.50mm_THT_2mm", 8.0, 3.50, "CP_Radial_D8.0mm_P3.50mm.step", -1.75),
        ("CP_Radial_D5.0mm_P2.54mm_THT_2mm", 5.8, 2.54, "CP_Radial_D5.0mm_P2.50mm.step", -1.25),
    ]:
        r = diam / 2.0
        hp = pitch / 2.0
        body = [
            fmt_circle(0.0, 0.0, r, "F.SilkS", 0.15),
            fmt_circle(0.0, 0.0, r, "F.Fab", 0.10),
            fmt_text("+", -r - 0.5, -r + 0.3, "F.SilkS", 0.85, 0.15),
            # Shaded/marked negative indicator line on right (+X), outside pad edge
            fmt_line(r - 0.5, -r * 0.45, r - 0.5, r * 0.45, "F.SilkS", 0.20),
            fmt_pad("1", -hp, 0.0, shape="circle"),
            fmt_pad("2", hp, 0.0, shape="circle"),
        ]
        crtyd = (-r - 0.5, -r - 0.5, r + 0.5, r + 0.5)
        txt = wrap_footprint(
            name,
            f"Electrolytic Radial Capacitor D{diam}mm P{pitch}mm Non-PTH 2.0/0.7mm",
            "capacitor electrolytic radial THT",
            body,
            ref_pos=(0.0, -r - 1.3),
            val_pos=(0.0, r + 1.3),
            crtyd_box=crtyd,
            model_spec=(step_name, (offx, 0.0, 0.0), (0.0, 0.0, 0.0)),
        )
        fps[name] = (txt, {"body": (-r, -r, r, r), "covered": True})

    # 14. Resettable PTC fuse radial (P5.08mm)
    name = "PTC_Radial_P5.08mm_THT_2mm"
    body = [
        fmt_rect(-4.2, -1.7, 4.2, 1.7, "F.SilkS", 0.15),
        fmt_rect(-4.2, -1.7, 4.2, 1.7, "F.Fab", 0.10),
        fmt_pad("1", -2.54, 0.0, shape="circle"),
        fmt_pad("2", 2.54, 0.0, shape="circle"),
    ]
    crtyd = (-4.7, -2.2, 4.7, 2.2)
    txt = wrap_footprint(
        name,
        "Resettable PTC Fuse Radial P5.08mm Non-PTH 2.0/0.7mm",
        "PTC fuse polyfuse 5.08mm THT",
        body,
        ref_pos=(0.0, -2.8),
        val_pos=(0.0, 2.8),
        crtyd_box=crtyd,
        model_spec=("PTC_Polyfuse_P5.08mm.wrl", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    )
    fps[name] = (txt, {"body": (-4.2, -1.7, 4.2, 1.7), "covered": True})

    # 15. LEDs 5mm THT (Green, Yellow, Red — Pin 1 = K cathode flat side at -X, Pin 2 = A anode at +X)
    for color, step_name in [
        ("Green", "LED_D5.0mm_Green.step"),
        ("Yellow", "LED_D5.0mm_Yellow.step"),
        ("Red", "LED_D5.0mm_Red.step"),
    ]:
        name = f"LED_D5.0mm_{color}_THT_2mm"
        body = [
            fmt_circle(0.0, 0.0, 2.95, "F.SilkS", 0.15),
            fmt_line(-2.68, -1.4, -2.68, 1.4, "F.SilkS", 0.25),  # flat cathode side at pin 1 (-X)
            fmt_text("K", -3.55, 0.0, "F.SilkS", 0.70, 0.13),
            fmt_text("A", 3.55, 0.0, "F.SilkS", 0.70, 0.13),
            fmt_pad("1", -1.27, 0.0, shape="roundrect"),
            fmt_pad("2", 1.27, 0.0, shape="circle"),
        ]
        crtyd = (-3.4, -3.4, 3.4, 3.4)
        txt = wrap_footprint(
            name,
            f"LED 5mm {color} Radial P2.54mm Non-PTH 2.0/0.7mm (Pin1=K, Pin2=A)",
            f"LED 5mm {color} THT",
            body,
            ref_pos=(0.0, -3.8),
            val_pos=(0.0, 3.8),
            crtyd_box=crtyd,
            model_spec=(step_name, (-1.27, 0.0, 0.0), (0.0, 0.0, 0.0)),
        )
        fps[name] = (txt, {"body": (-2.7, -2.7, 2.7, 2.7), "covered": True})

    # 16. M3 Mounting Hole (3.2 mm NPTH)
    name = "MountingHole_3.2mm_M3_NPTH"
    body = [
        fmt_circle(0.0, 0.0, 3.1, "F.SilkS", 0.15),
        fmt_circle(0.0, 0.0, 3.1, "F.CrtYd", 0.05),
        fmt_pad("", 0.0, 0.0, pad_type="np_thru_hole", drill=3.2),
    ]
    txt = wrap_footprint(
        name,
        "Mounting Hole M3 3.2mm NPTH",
        "mounting hole M3 3.2mm NPTH",
        body,
        ref_pos=(0.0, -4.2),
        val_pos=(0.0, 4.2),
        crtyd_box=None,
        exclude_from_bom=True,
    )
    fps[name] = (txt, {"body": (-3.1, -3.1, 3.1, 3.1), "covered": True})

    # 17. SMD 1206 Resistor & Capacitor on B.Cu (inter-pad gap = 1.70 mm >> 1.00 mm workshop rule!)
    for name, step_name, descr, tags in [
        ("R_1206_SMD_BCu", "R_1206_3216Metric.step",
         "Resistor SMD 1206 (3216 Metric) on B.Cu, hand-solder pad gap 1.70mm >= 1.0mm", "resistor SMD 1206"),
        ("C_1206_SMD_BCu", "C_1206_3216Metric.step",
         "Capacitor SMD 1206 (3216 Metric) on B.Cu, hand-solder pad gap 1.70mm >= 1.0mm", "capacitor SMD 1206"),
    ]:
        body = [
            fmt_line(-0.65, -1.05, 0.65, -1.05, "B.SilkS", 0.14),
            fmt_line(-0.65, 1.05, 0.65, 1.05, "B.SilkS", 0.14),
            fmt_rect(-1.60, -0.80, 1.60, 0.80, "B.Fab", 0.10),
            fmt_smd_pad("1", -1.55, 0.0, 1.40, 1.70, layer="B.Cu"),
            fmt_smd_pad("2", 1.55, 0.0, 1.40, 1.70, layer="B.Cu"),
        ]
        crtyd = (-2.60, -1.25, 2.60, 1.25)
        txt = wrap_footprint(
            name, descr, tags, body,
            ref_pos=(0.0, -2.0), val_pos=(0.0, 2.0),
            crtyd_box=crtyd,
            model_spec=(step_name, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
            is_smd=True, side="B.Cu",
        )
        fps[name] = (txt, {"body": (-2.35, -1.05, 2.35, 1.05), "covered": False, "side": "B.Cu", "is_smd": True})

    # 18. SMD Schottky Diode SMA (DO-214AC, SS14/SS34) on B.Cu (Pin1=K left, Pin2=A right; gap=1.80mm!)
    name = "D_SMA_SMD_BCu"
    body = [
        fmt_line(-3.45, -1.55, -3.45, 1.55, "B.SilkS", 0.22),  # Cathode bar on Pin 1 (-X)
        fmt_line(-3.45, -1.55, 0.70, -1.55, "B.SilkS", 0.14),
        fmt_line(-3.45, 1.55, 0.70, 1.55, "B.SilkS", 0.14),
        fmt_rect(-2.30, -1.45, 2.30, 1.45, "B.Fab", 0.10),
        fmt_smd_pad("1", -2.00, 0.0, 2.20, 1.80, layer="B.Cu"),
        fmt_smd_pad("2", 2.00, 0.0, 2.20, 1.80, layer="B.Cu"),
    ]
    crtyd = (-3.65, -1.80, 3.65, 1.80)
    txt = wrap_footprint(
        name,
        "Schottky Diode SMA (DO-214AC, SS14/SS34) on B.Cu, pad gap 1.80mm >= 1.0mm (Pin1=K, Pin2=A)",
        "diode schottky SMA SS14 SS34 SMD",
        body,
        ref_pos=(0.0, -2.5), val_pos=(0.0, 2.5),
        crtyd_box=crtyd,
        model_spec=("D_SMA.step", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        is_smd=True, side="B.Cu",
    )
    fps[name] = (txt, {"body": (-3.45, -1.55, 3.45, 1.55), "covered": False, "side": "B.Cu", "is_smd": True})

    # 19. SMD LDO AMS1117-3.3 (SOT-223-3_TabPin2) on B.Cu
    # Flipped across X-axis (KiCad B.Cu convention): Pin1(GND)=(-3.15,+2.3), Pin2(VOUT)=(-3.15,0) & TAB=(+3.40,0), Pin3(VIN)=(-3.15,-2.3)
    # Pad height = 1.20 mm on 2.30 mm pitch -> gap = 1.10 mm (> 1.00 mm workshop rule!)
    name = "SOT-223-3_AMS1117_BCu"
    body = [
        fmt_line(-1.85, -3.45, 1.85, -3.45, "B.SilkS", 0.15),
        fmt_line(-1.85, 3.45, 1.85, 3.45, "B.SilkS", 0.15),
        fmt_line(-2.20, 3.45, -3.90, 3.45, "B.SilkS", 0.22),   # Pin 1 marker near (-3.15, +2.3)
        fmt_rect(-1.85, -3.35, 1.85, 3.35, "B.Fab", 0.10),
        fmt_smd_pad("1", -3.15, 2.30, 2.00, 1.20, layer="B.Cu"),  # Pin 1 = GND
        fmt_smd_pad("2", -3.15, 0.00, 2.00, 1.20, layer="B.Cu"),  # Pin 2 = VOUT (+3.3V)
        fmt_smd_pad("2", 3.40, 0.00, 2.80, 4.40, layer="B.Cu"),   # TAB = VOUT (+3.3V, enlarged thermal pad!)
        fmt_smd_pad("3", -3.15, -2.30, 2.00, 1.20, layer="B.Cu"), # Pin 3 = VIN (+5V)
    ]
    crtyd = (-4.50, -3.70, 5.10, 3.70)
    txt = wrap_footprint(
        name,
        "AMS1117-3.3 SOT-223-3 TabPin2 LDO on B.Cu, inter-pad gap 1.10mm >= 1.0mm (1:GND 2/TAB:VOUT 3:VIN)",
        "AMS1117 LD1117 SOT-223 LDO SMD",
        body,
        ref_pos=(0.0, -4.6), val_pos=(0.0, 4.6),
        crtyd_box=crtyd,
        model_spec=("SOT-223.step", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        is_smd=True, side="B.Cu",
    )
    fps[name] = (txt, {"body": (-4.30, -3.50, 4.90, 3.50), "covered": False, "side": "B.Cu", "is_smd": True})

    return fps


# =============================================================================
# 2. SYMBOL LIBRARY GENERATOR (pv_node.kicad_sym — KiCad 8/9/10 compatible)
# =============================================================================

def sym_prop(key, val, x=0, y=0, hide=False, size=1.27):
    hide_str = " (hide yes)" if hide else ""
    return (
        f'    (property "{key}" "{val}" (at {x:.3f} {y:.3f} 0)\n'
        f'      (effects (font (size {size:.2f} {size:.2f})){hide_str})\n'
        f'    )'
    )


def sym_pin(etype, x, y, angle, length, name, number, hide_name=False):
    return (
        f'      (pin {etype} line (at {x:.3f} {y:.3f} {angle}) (length {length:.2f})\n'
        f'        (name "{name}" (effects (font (size 1.016 1.016))))\n'
        f'        (number "{number}" (effects (font (size 1.016 1.016))))\n'
        f'      )'
    )


def sym_rect(x1, y1, x2, y2, fill="background"):
    return (
        f'      (rectangle (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f})\n'
        f'        (stroke (width 0.254) (type default))\n'
        f'        (fill (type {fill}))\n'
        f'      )'
    )


def sym_poly(pts, fill="none", width=0.254):
    pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in pts)
    return (
        f'      (polyline (pts {pts_str})\n'
        f'        (stroke (width {width:.3f}) (type default))\n'
        f'        (fill (type {fill}))\n'
        f'      )'
    )


def make_box_symbol(name, ref_prefix, default_fp, descr, left_pins, right_pins,
                    width_half=7.62, pin_pitch=2.54, pin_len=2.54, in_bom="yes", on_board="yes"):
    """
    Create a clean rectangular IC/module/connector symbol.
    left_pins / right_pins: list of (number_str, name_str, etype) ordered top-to-bottom.
    """
    nmax = max(len(left_pins), len(right_pins), 1)
    top_y = ((nmax - 1) / 2.0) * pin_pitch
    # Snap top_y to 1.27 grid? Better: snap every pin y to exact 2.54 mm grid!
    half_slots = nmax // 2
    ys = [(half_slots - i) * pin_pitch for i in range(nmax)]
    box_top = max(ys) + pin_pitch
    box_bot = min(ys) - pin_pitch

    lines = [
        f'  (symbol "{name}"',
        '    (pin_names (offset 1.016))',
        '    (exclude_from_sim no)',
        f'    (in_bom {in_bom})',
        f'    (on_board {on_board})',
        sym_prop("Reference", ref_prefix, 0, box_top + 2.54),
        sym_prop("Value", name, 0, box_bot - 2.54),
        sym_prop("Footprint", default_fp, 0, 0, hide=True),
        sym_prop("Datasheet", "~", 0, 0, hide=True),
        sym_prop("Description", descr, 0, 0, hide=True),
        f'    (symbol "{name}_0_1"',
        sym_rect(-width_half, box_top, width_half, box_bot),
        '    )',
        f'    (symbol "{name}_1_1"',
    ]
    for idx, (pnum, pname, etype) in enumerate(left_pins):
        py = ys[idx]
        lines.append(sym_pin(etype, -(width_half + pin_len), py, 0, pin_len, pname, pnum))
    for idx, (pnum, pname, etype) in enumerate(right_pins):
        py = ys[idx]
        lines.append(sym_pin(etype, width_half + pin_len, py, 180, pin_len, pname, pnum))
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def make_two_pin_passive(name, ref_prefix, default_fp, descr, style="R", p1_name="~", p2_name="~"):
    """Vertical 2-pin symbol: Pin 1 at (0, +3.81) pointing down (270), Pin 2 at (0, -3.81) pointing up (90)."""
    lines = [
        f'  (symbol "{name}"',
        '    (pin_numbers (hide yes))',
        '    (pin_names (offset 0.508) (hide yes))',
        '    (exclude_from_sim no)',
        '    (in_bom yes)',
        '    (on_board yes)',
        sym_prop("Reference", ref_prefix, 2.54, 1.27),
        sym_prop("Value", name, 2.54, -1.27),
        sym_prop("Footprint", default_fp, 0, 0, hide=True),
        sym_prop("Datasheet", "~", 0, 0, hide=True),
        sym_prop("Description", descr, 0, 0, hide=True),
        f'    (symbol "{name}_0_1"',
    ]
    if style == "R":
        lines.append(sym_rect(-1.016, 2.54, 1.016, -2.54, fill="none"))
    elif style == "PTC":
        lines.append(sym_rect(-1.016, 2.54, 1.016, -2.54, fill="none"))
        lines.append(sym_poly([(-1.778, -1.778), (-1.016, -1.778), (1.016, 1.778), (1.778, 1.778)]))
    elif style == "C":
        lines.append(sym_poly([(-2.032, 0.762), (2.032, 0.762)], width=0.508))
        lines.append(sym_poly([(-2.032, -0.762), (2.032, -0.762)], width=0.508))
        lines.append(sym_poly([(0, 2.54), (0, 0.762)]))
        lines.append(sym_poly([(0, -0.762), (0, -2.54)]))
    elif style == "CP":
        lines.append(sym_poly([(-2.032, 0.762), (2.032, 0.762)], width=0.508))
        lines.append(sym_poly([(-2.032, -0.762), (2.032, -0.762)], width=0.508))
        lines.append(sym_poly([(0, 2.54), (0, 0.762)]))
        lines.append(sym_poly([(0, -0.762), (0, -2.54)]))
        # Plus mark near pin 1 (+Y)
        lines.append(sym_poly([(-1.651, 1.651), (-0.889, 1.651)]))
        lines.append(sym_poly([(-1.270, 2.032), (-1.270, 1.270)]))
    elif style == "D_SCHOTTKY":
        # Pin 1 = K (left -3.81), Pin 2 = A (right +3.81) -> horizontal!
        pass
    lines.append('    )')
    lines.append(f'    (symbol "{name}_1_1"')
    lines.append(sym_pin("passive", 0, 3.81, 270, 1.27, p1_name, "1"))
    lines.append(sym_pin("passive", 0, -3.81, 90, 1.27, p2_name, "2"))
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def make_diode_symbol(name, ref_prefix, default_fp, descr, kind="schottky"):
    """Horizontal diode: Pin 1 = K at (-3.81, 0), Pin 2 = A at (+3.81, 0)."""
    lines = [
        f'  (symbol "{name}"',
        '    (pin_numbers (hide yes))',
        '    (pin_names (offset 0.508) (hide yes))',
        '    (exclude_from_sim no)',
        '    (in_bom yes)',
        '    (on_board yes)',
        sym_prop("Reference", ref_prefix, 0, 2.54),
        sym_prop("Value", name, 0, -2.54),
        sym_prop("Footprint", default_fp, 0, 0, hide=True),
        sym_prop("Datasheet", "~", 0, 0, hide=True),
        sym_prop("Description", descr, 0, 0, hide=True),
        f'    (symbol "{name}_0_1"',
    ]
    if kind == "tvs":
        # Bidirectional TVS: two opposing triangles
        lines.append(sym_poly([(-2.032, 1.016), (-2.032, -1.016), (0.0, 0.0), (-2.032, 1.016)], fill="outline"))
        lines.append(sym_poly([(2.032, 1.016), (2.032, -1.016), (0.0, 0.0), (2.032, 1.016)], fill="outline"))
        lines.append(sym_poly([(-0.508, 1.27), (0.0, 1.016), (0.0, -1.016), (0.508, -1.27)]))
    else:
        # Standard cathode-left (-1.27), anode-right (+1.27)
        lines.append(sym_poly([(1.27, 1.27), (1.27, -1.27), (-1.27, 0.0), (1.27, 1.27)], fill="none"))
        if kind == "schottky":
            lines.append(sym_poly([(-0.635, 1.27), (-1.27, 1.27), (-1.27, -1.27), (-1.905, -1.27)]))
        elif kind == "zener":
            lines.append(sym_poly([(-0.762, 1.524), (-1.27, 1.27), (-1.27, -1.27), (-1.778, -1.524)]))
        elif kind == "led":
            lines.append(sym_poly([(-1.27, 1.27), (-1.27, -1.27)]))
            lines.append(sym_poly([(-0.254, 1.778), (-1.27, 2.794)]))
            lines.append(sym_poly([(0.762, 1.778), (-0.254, 2.794)]))
    lines.append('    )')
    lines.append(f'    (symbol "{name}_1_1"')
    lines.append(sym_pin("passive", -3.81, 0, 0, 2.54, "K", "1"))
    lines.append(sym_pin("passive", 3.81, 0, 180, 2.54, "A", "2"))
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def make_power_symbol(name, is_gnd=False, is_flag=False):
    """Power rail / GND / PWR_FLAG symbol (KiCad standard power symbol)."""
    lines = [
        f'  (symbol "{name}"',
        '    (power)',
        '    (pin_numbers (hide yes))',
        '    (pin_names (offset 0) (hide yes))',
        '    (exclude_from_sim no)',
        '    (in_bom no)',
        '    (on_board no)',
        sym_prop("Reference", "#PWR" if not is_flag else "#FLG", 0, -3.81 if is_gnd else 3.81, hide=True),
        sym_prop("Value", name, 0, -2.54 if is_gnd else 3.556, hide=False, size=1.1),
        sym_prop("Footprint", "", 0, 0, hide=True),
        sym_prop("Datasheet", "", 0, 0, hide=True),
        f'    (symbol "{name}_0_1"',
    ]
    if is_flag:
        lines.append(sym_poly([(0, 0), (0, 1.27), (-0.889, 2.159), (0, 3.048), (0.889, 2.159), (0, 1.27)]))
    elif is_gnd:
        lines.append(sym_poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)]))
    else:
        lines.append(sym_poly([(-0.762, 1.27), (0, 2.54), (0.762, 1.27)]))
        lines.append(sym_poly([(0, 0), (0, 2.54)]))
    lines.append('    )')
    lines.append(f'    (symbol "{name}_1_1"')
    etype = "power_out" if is_flag else "power_in"
    angle = 270 if is_gnd else 90
    lines.append(
        f'      (pin {etype} line (at 0 0 {angle}) (length 0) (hide yes)\n'
        f'        (name "{name}" (effects (font (size 1.27 1.27))))\n'
        f'        (number "1" (effects (font (size 1.27 1.27))))\n'
        f'      )'
    )
    lines.append('    )')
    lines.append('  )')
    return "\n".join(lines)


def make_ld1117_symbol():
    """LD1117V33 TO-220-3: Pin 1=GND (bottom), Pin 2=VO (right, power_out), Pin 3=VI (left, power_in)."""
    return "\n".join([
        '  (symbol "LD1117V33"',
        '    (pin_names (offset 1.016))',
        '    (exclude_from_sim no)',
        '    (in_bom yes)',
        '    (on_board yes)',
        sym_prop("Reference", "U", 0, 6.35),
        sym_prop("Value", "LD1117V33", 0, -6.35),
        sym_prop("Footprint", "pv_node:TO-220-3_Vertical_THT_2mm", 0, 0, hide=True),
        sym_prop("Datasheet", "~", 0, 0, hide=True),
        sym_prop("Description", "3.3V 800mA LDO Regulator TO-220 (1=GND, 2=VOUT, 3=VIN)", 0, 0, hide=True),
        '    (symbol "LD1117V33_0_1"',
        sym_rect(-5.08, 3.81, 5.08, -3.81),
        '    )',
        '    (symbol "LD1117V33_1_1"',
        sym_pin("power_in", -7.62, 0.0, 0, 2.54, "VIN", "3"),
        sym_pin("power_out", 7.62, 0.0, 180, 2.54, "VOUT", "2"),
        sym_pin("power_in", 0.0, -6.35, 90, 2.54, "GND", "1"),
        '    )',
        '  )',
    ])


def make_mounting_hole_symbol():
    return "\n".join([
        '  (symbol "MountingHole_M3"',
        '    (exclude_from_sim no)',
        '    (in_bom no)',
        '    (on_board yes)',
        sym_prop("Reference", "H", 0, 3.81),
        sym_prop("Value", "MountingHole_M3", 0, -3.81),
        sym_prop("Footprint", "pv_node:MountingHole_3.2mm_M3_NPTH", 0, 0, hide=True),
        sym_prop("Datasheet", "~", 0, 0, hide=True),
        sym_prop("Description", "Mounting Hole M3 3.2mm NPTH", 0, 0, hide=True),
        '    (symbol "MountingHole_M3_0_1"',
        '      (circle (center 0 0) (radius 1.778) (stroke (width 0.254) (type default)) (fill (type none)))',
        '      (circle (center 0 0) (radius 0.889) (stroke (width 0.254) (type default)) (fill (type none)))',
        '    )',
        '  )',
    ])


def build_symbol_library():
    symbols = []

    # NUCLEO-L432KC (Left=CN4 15 top -> 1 bottom; Right=CN3 15 top -> 1 bottom — mirrors physical board!)
    cn4_top_to_bot = [
        ("15", "PB3/D13_LD3", "passive"),
        ("14", "+3V3_NC", "passive"),
        ("13", "AREF_NC", "passive"),
        ("12", "PA0/A0_UV", "bidirectional"),
        ("11", "PA1/A1_SCK", "bidirectional"),
        ("10", "PA3/A2_GPIO", "bidirectional"),
        ("9",  "PA4/A3_W55_CS", "bidirectional"),
        ("8",  "PA5/A4_NC_SB18", "passive"),
        ("7",  "PA6/A5_NC_SB16", "passive"),
        ("6",  "PA7/A6_GPIO", "bidirectional"),
        ("5",  "PA2/A7_VCP_NC", "passive"),
        ("4",  "+5V", "power_in"),
        ("3",  "NRST_L", "passive"),
        ("2",  "GND_L", "power_in"),
        ("1",  "VIN_NC", "passive"),
    ]
    cn3_top_to_bot = [
        ("30", "PB4/D12_MISO", "bidirectional"),
        ("29", "PB5/D11_MOSI", "bidirectional"),
        ("28", "PA11/D10_GPIO", "bidirectional"),
        ("27", "PA8/D9_485DE", "bidirectional"),
        ("26", "PC15/D8_LSE_NC", "passive"),
        ("25", "PC14/D7_LSE_NC", "passive"),
        ("24", "PB1/D6_W55_RST", "bidirectional"),
        ("23", "PB6/D5_TX1", "bidirectional"),
        ("22", "PB7/D4_RX1", "bidirectional"),
        ("21", "PB0/D3_SD_CS", "bidirectional"),
        ("20", "PA12/D2_GPIO", "bidirectional"),
        ("19", "GND_R", "power_in"),
        ("18", "NRST_R", "passive"),
        ("17", "PA10/D0_SDA", "bidirectional"),
        ("16", "PA9/D1_SCL", "bidirectional"),
    ]
    symbols.append(make_box_symbol(
        "NUCLEO-L432KC", "U", "pv_node:Module_NUCLEO_L432KC_THT_2mm",
        "STM32 NUCLEO-L432KC Module (CN4=1..15, CN3=16..30)",
        cn4_top_to_bot, cn3_top_to_bot, width_half=15.24, pin_pitch=2.54, pin_len=3.81
    ))

    # USR-ES1 (W5500) — J1 left (1..6), J2 right (7..12)
    usr_j1 = [
        ("1", "J1-1_GND", "power_in"),
        ("2", "J1-2_GND", "power_in"),
        ("3", "J1-3_MOSI", "input"),
        ("4", "J1-4_SCLK", "input"),
        ("5", "J1-5_SCSn", "input"),
        ("6", "J1-6_INTn", "passive"),
    ]
    usr_j2 = [
        ("7",  "J2-1_GND", "power_in"),
        ("8",  "J2-2_3V3", "power_in"),
        ("9",  "J2-3_3V3", "power_in"),
        ("10", "J2-4_NC", "passive"),
        ("11", "J2-5_RSTn", "input"),
        ("12", "J2-6_MISO", "tri_state"),
    ]
    symbols.append(make_box_symbol(
        "USR-ES1_W5500", "U", "pv_node:Module_USR_ES1_W5500_THT_2mm",
        "USR-ES1 WIZnet W5500 Ethernet Module (WIZ820io 2x6 20.32mm)",
        usr_j1, usr_j2, width_half=11.43, pin_pitch=2.54, pin_len=3.81
    ))

    # ADS1115 Module 1x10
    ads_left = [
        ("1", "VDD", "power_in"),
        ("2", "GND", "power_in"),
        ("3", "SCL", "input"),
        ("4", "SDA", "bidirectional"),
        ("5", "ADDR", "input"),
        ("6", "ALRT", "passive"),
    ]
    ads_right = [
        ("7",  "AIN0", "input"),
        ("8",  "AIN1", "input"),
        ("9",  "AIN2", "input"),
        ("10", "AIN3", "input"),
    ]
    symbols.append(make_box_symbol(
        "ADS1115_MOD", "U", "pv_node:Module_ADS1115_1x10_THT_2mm",
        "ADS1115 16-bit I2C ADC Module (0x48)",
        ads_left, ads_right, width_half=8.89, pin_pitch=2.54, pin_len=3.81
    ))

    # MAX3485 TTL-to-RS485 Breakout Module (Exact pinout from user photo: Left RO/RE/DE/DI, Right VCC/B/A/GND)
    max_left = [
        ("1", "RO", "output"),
        ("2", "~{RE}", "input"),
        ("3", "DE", "input"),
        ("4", "DI", "input"),
    ]
    max_right = [
        ("5", "VCC", "power_in"),
        ("6", "B", "bidirectional"),
        ("7", "A", "bidirectional"),
        ("8", "GND", "power_in"),
    ]
    symbols.append(make_box_symbol(
        "MAX3485_MOD", "U", "pv_node:Module_MAX3485_Breakout_THT_2mm",
        "MAX3485 TTL-to-RS485 Breakout Module (44x14mm, 2x4 40.64mm, RO/RE/DE/DI | VCC/B/A/GND)",
        max_left, max_right, width_half=8.89, pin_pitch=2.54, pin_len=3.81
    ))

    # OLED 0.96" SSD1306 Off-board Header (4 male pins / espadines: 1:VCC 2:GND 3:SCL 4:SDA)
    oled_pins = [
        ("1", "VCC_3V3", "power_in"),
        ("2", "GND", "power_in"),
        ("3", "SCL", "input"),
        ("4", "SDA", "bidirectional"),
    ]
    symbols.append(make_box_symbol(
        "OLED_096_SSD1306", "J", "pv_node:PinHeader_1x04_P2.54mm_THT_2mm",
        "Header 1x4 espadines para OLED 0.96 I2C SSD1306 externa (1:VCC 2:GND 3:SCL 4:SDA)",
        oled_pins, [], width_half=8.89, pin_pitch=2.54, pin_len=3.81
    ))

    # microSD SPI 3.3V Module (1:CS 2:SCK 3:MOSI 4:MISO 5:3V3 6:GND)
    sd_pins = [
        ("1", "CS", "input"),
        ("2", "SCK", "input"),
        ("3", "MOSI", "input"),
        ("4", "MISO", "tri_state"),
        ("5", "3V3", "power_in"),
        ("6", "GND", "power_in"),
    ]
    symbols.append(make_box_symbol(
        "microSD_SPI_3V3", "J", "pv_node:Module_microSD_1x06_THT_2mm",
        "microSD SPI 3.3V Card Reader Module 1x6",
        sd_pins, [], width_half=8.89, pin_pitch=2.54, pin_len=3.81
    ))

    # Generic connectors (2, 3, 4, 5, 7 pins)
    for n, fp_pref in [
        (2, "pv_node:PinHeader_1x02_P2.54mm_THT_2mm"),
        (3, "pv_node:TermBlock_1x03_P5.08mm_THT_2mm"),
        (4, "pv_node:PinHeader_1x04_P2.54mm_THT_2mm"),
        (5, "pv_node:TermBlock_1x05_P5.08mm_THT_2mm"),
        (7, "pv_node:PinHeader_1x07_P2.54mm_THT_2mm"),
    ]:
        pins = [(str(i + 1), f"P{i + 1}", "passive") for i in range(n)]
        symbols.append(make_box_symbol(
            f"Conn_01x0{n}", "J", fp_pref,
            f"Connector 1x{n}",
            [], pins, width_half=3.81, pin_pitch=2.54, pin_len=2.54
        ))

    # LD1117V33 LDO
    symbols.append(make_ld1117_symbol())

    # Passives & Diodes
    symbols.append(make_two_pin_passive("R", "R", "pv_node:R_Axial_P10.16mm_THT_2mm", "Resistor THT 1/4W", "R"))
    symbols.append(make_two_pin_passive("PTC_Fuse", "F", "pv_node:PTC_Radial_P5.08mm_THT_2mm", "Resettable PTC Fuse THT", "PTC"))
    symbols.append(make_two_pin_passive("C", "C", "pv_node:C_Disc_D5.0mm_P5.08mm_THT_2mm", "Ceramic Capacitor THT", "C"))
    symbols.append(make_two_pin_passive("C_Polarized", "C", "pv_node:CP_Radial_D8.0mm_P3.50mm_THT_2mm", "Electrolytic Capacitor THT", "CP", "+", "-"))
    symbols.append(make_diode_symbol("D_Schottky", "D", "pv_node:Diode_DO41_P10.16mm_THT_2mm", "Schottky Diode 1N5819", "schottky"))
    symbols.append(make_diode_symbol("D_Zener", "D", "pv_node:Diode_DO35_P10.16mm_THT_2mm", "Zener Diode 3.3V", "zener"))
    symbols.append(make_diode_symbol("D_TVS_Bidir", "D", "pv_node:Diode_DO15_P12.70mm_THT_2mm", "Bidirectional TVS P6KE6.8CA", "tvs"))
    symbols.append(make_diode_symbol("LED", "D", "pv_node:LED_D5.0mm_Green_THT_2mm", "LED Indicator 5mm THT", "led"))
    symbols.append(make_mounting_hole_symbol())

    # Power Symbols
    symbols.append(make_power_symbol("GND", is_gnd=True))
    symbols.append(make_power_symbol("+5V", is_gnd=False))
    symbols.append(make_power_symbol("+3.3V", is_gnd=False))
    symbols.append(make_power_symbol("+12V", is_gnd=False))
    symbols.append(make_power_symbol("-12V", is_gnd=True))
    symbols.append(make_power_symbol("PWR_FLAG", is_flag=True))

    header = (
        '(kicad_symbol_lib\n'
        '  (version 20231120)\n'
        '  (generator "pv_carrier_gen")\n'
        '  (generator_version "8.0")\n'
    )
    return header + "\n".join(symbols) + "\n)\n"


def generate_libraries():
    os.makedirs(FP_DIR, exist_ok=True)
    for old in os.listdir(FP_DIR):
        if old.endswith(".kicad_mod"):
            os.remove(os.path.join(FP_DIR, old))
    fps = build_all_footprints()
    for name, (txt, _meta) in fps.items():
        path = os.path.join(FP_DIR, f"{name}.kicad_mod")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
    sym_txt = build_symbol_library()
    with open(SYM_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(sym_txt)

    # sym-lib-table & fp-lib-table
    with open(os.path.join(PROJECT_DIR, "sym-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write(
            '(sym_lib_table\n'
            '  (version 7)\n'
            '  (lib (name "pv_node")(type "KiCad")(uri "${KIPRJMOD}/libs/pv_node.kicad_sym")(options "")(descr "Local symbols for PV Node Carrier Board"))\n'
            ')\n'
        )
    with open(os.path.join(PROJECT_DIR, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write(
            '(fp_lib_table\n'
            '  (version 7)\n'
            '  (lib (name "pv_node")(type "KiCad")(uri "${KIPRJMOD}/libs/pv_node.pretty")(options "")(descr "Local non-PTH THT footprints (2.0mm/0.7mm)"))\n'
            ')\n'
        )
    print(f"Generated {len(fps)} footprints in {FP_DIR}")
    print(f"Generated symbol library {SYM_PATH}")
    return fps


if __name__ == "__main__":
    generate_libraries()

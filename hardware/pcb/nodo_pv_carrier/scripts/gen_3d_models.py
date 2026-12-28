#!/usr/bin/env python3
"""
3D Model Library Generator & Packager (100% Portable KiCad 8/9/10)
Project: Nodo Embebido de Monitoreo Fotovoltaico Industrial (NUCLEO-L432KC Carrier Board)

Creates libs/3dmodels/ containing:
  1. Official KiCad .step models copied locally for all standard THT parts
     (resistors, diodes, ceramic/electrolytic caps, LEDs G/Y/R, TO-220, pin headers, screw terminals)
  2. High-detail multi-part procedural VRML 2.0 (.wrl) 3D models for:
     - Module_NUCLEO_L432KC.wrl       (White ST NUCLEO-32 on 2x 1x15 female headers + USB + STM32)
     - Module_USR_ES1_W5500.wrl       (Blue WIZ820io PCB on 2x 1x6 female headers + shielded RJ45 + W5500)
     - Module_ADS1115.wrl             (Blue GY-ADS1115 PCB on 1x10 female header + MSOP-10)
     - Module_microSD_SPI.wrl         (Blue microSD PCB on 1x6 female header + steel slot + microSD card)
     - Module_MAX3485_Breakout.wrl    (Exact blue 44x14mm breakout from user photo: 2x 1x4 headers, SOIC-8, green 2-pin terminal)
     - PTC_Polyfuse_P5.08mm.wrl       (Amber radial polyfuse PTC with straight P5.08mm leads)

Coordinate note (KiCad VRML 2.0 standard):
  1 VRML unit = 2.54 mm (0.1 inch).
  KiCad 3D axes relative to PCB footprint local coordinates (x_pcb, y_pcb):
    X_3d = +x_pcb / 2.54
    Y_3d = -y_pcb / 2.54   (PCB +Y is south/down; 3D +Y is north/up!)
    Z_3d = +z_mm  / 2.54   (above top copper surface)
"""

import os
import shutil

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS_DIR = os.path.join(PROJECT_DIR, "libs", "3dmodels")
S = 1.0 / 2.54  # mm -> KiCad VRML units (1 unit = 2.54 mm)


def find_kicad_3d_dir() -> str:
    for ver in ("10.0", "9.0", "8.0"):
        cand = rf"C:\Program Files\KiCad\{ver}\share\kicad\3dmodels"
        if os.path.isdir(cand):
            return cand
    return ""


# Official KiCad STEP models to copy locally into libs/3dmodels/ for KiCad 8/9/10 portability
KICAD_STEP_COPIES = {
    "TerminalBlock_1x02_P5.08mm.step": "TerminalBlock_Phoenix.3dshapes/TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal.step",
    "TerminalBlock_1x03_P5.08mm.step": "TerminalBlock_Phoenix.3dshapes/TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal.step",
    "TerminalBlock_1x04_P5.08mm.step": "TerminalBlock_Phoenix.3dshapes/TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal.step",
    "TerminalBlock_1x05_P5.08mm.step": "TerminalBlock_Phoenix.3dshapes/TerminalBlock_Phoenix_MKDS-1,5-5-5.08_1x05_P5.08mm_Horizontal.step",
    "PinHeader_1x02_P2.54mm.step": "Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x02_P2.54mm_Vertical.step",
    "PinHeader_1x04_P2.54mm.step": "Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x04_P2.54mm_Vertical.step",
    "PinHeader_1x07_P2.54mm.step": "Connector_PinHeader_2.54mm.3dshapes/PinHeader_1x07_P2.54mm_Vertical.step",
    "R_Axial_P10.16mm.step": "Resistor_THT.3dshapes/R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal.step",
    "D_DO35_P10.16mm.step": "Diode_THT.3dshapes/D_DO-35_SOD27_P10.16mm_Horizontal.step",
    "D_DO41_P10.16mm.step": "Diode_THT.3dshapes/D_DO-41_SOD81_P10.16mm_Horizontal.step",
    "D_DO15_P12.70mm.step": "Diode_THT.3dshapes/D_DO-15_P12.70mm_Horizontal.step",
    "C_Disc_D5.0mm_P5.00mm.step": "Capacitor_THT.3dshapes/C_Disc_D5.0mm_W2.5mm_P5.00mm.step",
    "CP_Radial_D10.0mm_P5.00mm.step": "Capacitor_THT.3dshapes/CP_Radial_D10.0mm_P5.00mm.step",
    "CP_Radial_D8.0mm_P3.50mm.step": "Capacitor_THT.3dshapes/CP_Radial_D8.0mm_P3.50mm.step",
    "CP_Radial_D5.0mm_P2.50mm.step": "Capacitor_THT.3dshapes/CP_Radial_D5.0mm_P2.50mm.step",
    "LED_D5.0mm_Green.step": "LED_THT.3dshapes/LED_D5.0mm_Green.step",
    "LED_D5.0mm_Yellow.step": "LED_THT.3dshapes/LED_D5.0mm_Yellow.step",
    "LED_D5.0mm_Red.step": "LED_THT.3dshapes/LED_D5.0mm.step",
    "TO-220-3_Vertical.step": "Package_TO_SOT_THT.3dshapes/TO-220-3_Vertical.step",
    "R_1206_3216Metric.step": "Resistor_SMD.3dshapes/R_1206_3216Metric.step",
    "C_1206_3216Metric.step": "Capacitor_SMD.3dshapes/C_1206_3216Metric.step",
    "D_SMA.step": "Diode_SMD.3dshapes/D_SMA.step",
    "SOT-223.step": "Package_TO_SOT_SMD.3dshapes/SOT-223.step",
}


class VRMLBuilder:
    """Clean helper to compose multi-material VRML 2.0 3D models in PCB mm coordinates (x_pcb, y_pcb, z_mm)."""

    def __init__(self):
        self.nodes = []

    def _mat(self, rgb, spec=(0.25, 0.25, 0.25), shine=0.35, emit=(0.0, 0.0, 0.0)):
        return (
            f"Material {{ diffuseColor {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} "
            f"specularColor {spec[0]:.3f} {spec[1]:.3f} {spec[2]:.3f} "
            f"emissiveColor {emit[0]:.3f} {emit[1]:.3f} {emit[2]:.3f} "
            f"shininess {shine:.2f} ambientIntensity 0.35 }}"
        )

    def box(self, x_pcb, y_pcb, z_bottom_mm, sx_mm, sy_mm, sz_mm, rgb,
            spec=(0.2, 0.2, 0.2), shine=0.3, rot_z_deg=0.0, emit=(0.0, 0.0, 0.0)):
        cx = x_pcb * S
        cy = -y_pcb * S
        cz = (z_bottom_mm + sz_mm / 2.0) * S
        rot_str = f"  rotation 0 0 1 {rot_z_deg * 3.14159265 / 180.0:.5f}\n" if abs(rot_z_deg) > 1e-4 else ""
        self.nodes.append(
            f"Transform {{\n"
            f"  translation {cx:.5f} {cy:.5f} {cz:.5f}\n"
            f"{rot_str}"
            f"  children [ Shape {{\n"
            f"    appearance Appearance {{ material {self._mat(rgb, spec, shine, emit)} }}\n"
            f"    geometry Box {{ size {sx_mm * S:.5f} {sy_mm * S:.5f} {sz_mm * S:.5f} }}\n"
            f"  }} ]\n"
            f"}}\n"
        )

    def cyl_z(self, x_pcb, y_pcb, z_bottom_mm, radius_mm, height_mm, rgb,
              spec=(0.5, 0.5, 0.5), shine=0.6):
        """Vertical cylinder along Z axis (VRML Cylinder defaults along Y -> rotate X by +90 deg)."""
        cx = x_pcb * S
        cy = -y_pcb * S
        cz = (z_bottom_mm + height_mm / 2.0) * S
        self.nodes.append(
            f"Transform {{\n"
            f"  translation {cx:.5f} {cy:.5f} {cz:.5f}\n"
            f"  rotation 1 0 0 1.5707963\n"
            f"  children [ Shape {{\n"
            f"    appearance Appearance {{ material {self._mat(rgb, spec, shine)} }}\n"
            f"    geometry Cylinder {{ radius {radius_mm * S:.5f} height {height_mm * S:.5f} }}\n"
            f"  }} ]\n"
            f"}}\n"
        )

    def add_female_header_row_y(self, x_pcb, y_list, h_mm=8.5):
        """Vertical female header strip with pins along Y, plus metallic solder pins extending into carrier PCB."""
        y_mid = (min(y_list) + max(y_list)) / 2.0
        length = (max(y_list) - min(y_list)) + 2.54
        self.box(x_pcb, y_mid, 0.0, 2.50, length, h_mm, (0.10, 0.10, 0.11), spec=(0.25, 0.25, 0.25), shine=0.4)
        for py in y_list:
            # Through-hole pin below board & contact mating pin
            self.box(x_pcb, py, -2.6, 0.64, 0.64, 3.0, (0.85, 0.72, 0.25), spec=(0.8, 0.75, 0.4), shine=0.8)
            self.box(x_pcb, py, h_mm - 0.1, 0.64, 0.64, 2.2, (0.85, 0.72, 0.25), spec=(0.8, 0.75, 0.4), shine=0.8)

    def add_female_header_row_x(self, x_list, y_pcb, h_mm=8.5):
        """Horizontal female header strip with pins along X."""
        x_mid = (min(x_list) + max(x_list)) / 2.0
        length = (max(x_list) - min(x_list)) + 2.54
        self.box(x_mid, y_pcb, 0.0, length, 2.50, h_mm, (0.10, 0.10, 0.11), spec=(0.25, 0.25, 0.25), shine=0.4)
        for px in x_list:
            self.box(px, y_pcb, -2.6, 0.64, 0.64, 3.0, (0.85, 0.72, 0.25), spec=(0.8, 0.75, 0.4), shine=0.8)
            self.box(px, y_pcb, h_mm - 0.1, 0.64, 0.64, 2.2, (0.85, 0.72, 0.25), spec=(0.8, 0.75, 0.4), shine=0.8)

    def add_smd_res(self, x_pcb, y_pcb, z_mm, sx=2.0, sy=1.2, h=0.55):
        self.box(x_pcb, y_pcb, z_mm, sx, sy, h, (0.09, 0.09, 0.10), spec=(0.2, 0.2, 0.2))
        cap = sx * 0.22
        self.box(x_pcb - sx / 2 + cap / 2, y_pcb, z_mm, cap, sy + 0.06, h + 0.04, (0.78, 0.80, 0.82), shine=0.8)
        self.box(x_pcb + sx / 2 - cap / 2, y_pcb, z_mm, cap, sy + 0.06, h + 0.04, (0.78, 0.80, 0.82), shine=0.8)

    def add_smd_cap(self, x_pcb, y_pcb, z_mm, sx=2.2, sy=1.3, h=0.85):
        self.box(x_pcb, y_pcb, z_mm, sx, sy, h, (0.68, 0.48, 0.28), spec=(0.35, 0.3, 0.2))
        cap = sx * 0.22
        self.box(x_pcb - sx / 2 + cap / 2, y_pcb, z_mm, cap, sy + 0.05, h + 0.03, (0.78, 0.80, 0.82), shine=0.8)
        self.box(x_pcb + sx / 2 - cap / 2, y_pcb, z_mm, cap, sy + 0.05, h + 0.03, (0.78, 0.80, 0.82), shine=0.8)

    def write(self, path: str):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("#VRML V2.0 utf8\n")
            f.write("# Generated by pv_carrier gen_3d_models.py (1 unit = 2.54 mm)\n\n")
            for n in self.nodes:
                f.write(n)


def build_nucleo_l432kc_wrl(path: str):
    """White ST NUCLEO-L432KC mounted on 2x 1x15 female headers (15.24 mm row spacing)."""
    v = VRMLBuilder()
    ys = [17.78 - i * 2.54 for i in range(15)]
    v.add_female_header_row_y(-7.62, ys, h_mm=8.5)
    v.add_female_header_row_y(+7.62, ys, h_mm=8.5)

    # White ST NUCLEO-32 PCB (18.54 x 50.29 x 1.6 mm), Y = -20.32..+29.97
    z_pcb = 8.5 + 2.54  # female header + male header plastic spacer
    # Male pin header black plastic bases on underside of NUCLEO
    v.box(-7.62, 0.0, 8.5, 2.50, 38.1, 2.54, (0.12, 0.12, 0.13))
    v.box(+7.62, 0.0, 8.5, 2.50, 38.1, 2.54, (0.12, 0.12, 0.13))
    v.box(0.0, 4.825, z_pcb, 18.54, 50.29, 1.6, (0.94, 0.95, 0.96), spec=(0.3, 0.3, 0.3), shine=0.4)

    z_top = z_pcb + 1.6
    # Gold plated solder pads on top of NUCLEO
    for py in ys:
        v.cyl_z(-7.62, py, z_top - 0.05, 0.85, 0.15, (0.86, 0.72, 0.25))
        v.cyl_z(+7.62, py, z_top - 0.05, 0.85, 0.15, (0.86, 0.72, 0.25))

    # Main STM32L432KC LQFP-32 MCU (rotated 45 deg, centered near Y=-4)
    v.box(0.0, -4.5, z_top, 7.0, 7.0, 1.4, (0.13, 0.13, 0.15), spec=(0.25, 0.25, 0.25), rot_z_deg=45.0)
    v.box(0.0, -4.5, z_top + 0.1, 8.6, 8.6, 0.35, (0.78, 0.80, 0.82), shine=0.8, rot_z_deg=45.0)

    # ST-LINK STM32F103 MCU (near bottom Y=+12)
    v.box(0.0, 12.0, z_top, 7.0, 7.0, 1.4, (0.13, 0.13, 0.15), spec=(0.25, 0.25, 0.25))
    v.box(0.0, 12.0, z_top + 0.1, 8.6, 8.6, 0.35, (0.78, 0.80, 0.82), shine=0.8)

    # Tactile Reset push-button (black button on white/silver frame near Y=-15)
    v.box(0.0, -14.5, z_top, 4.2, 3.2, 1.5, (0.82, 0.84, 0.86), shine=0.7)
    v.cyl_z(0.0, -14.5, z_top + 1.5, 1.0, 1.1, (0.12, 0.12, 0.14))

    # Micro-USB ST-LINK silver connector overhanging bottom edge (Y=+25..+31)
    v.box(0.0, 27.8, z_top, 7.6, 6.2, 2.8, (0.80, 0.82, 0.85), spec=(0.8, 0.8, 0.85), shine=0.85)
    v.box(0.0, 30.6, z_top + 0.5, 6.4, 0.8, 1.8, (0.08, 0.08, 0.10))

    # Crystal & Status LEDs (LD1 red/green, LD2 red, LD3 green)
    v.box(-2.8, 4.5, z_top, 3.2, 2.5, 0.9, (0.82, 0.78, 0.65), shine=0.75)
    v.box(-4.2, 21.0, z_top, 1.6, 0.9, 0.7, (0.15, 0.85, 0.25), emit=(0.05, 0.25, 0.05))
    v.box(4.2, 21.0, z_top, 1.6, 0.9, 0.7, (0.90, 0.18, 0.15), emit=(0.25, 0.04, 0.04))
    v.box(0.0, -18.0, z_top, 1.6, 0.9, 0.7, (0.15, 0.85, 0.25), emit=(0.05, 0.25, 0.05))
    v.write(path)


def build_usr_es1_w5500_wrl(path: str):
    """USR-ES1 (WIZnet W5500, WIZ820io format) on 2x 1x6 female headers (20.32 mm spacing), RJ45 facing North (-Y)."""
    v = VRMLBuilder()
    ys = [-6.35 + i * 2.54 for i in range(6)]
    v.add_female_header_row_y(-10.16, ys, h_mm=8.5)
    v.add_female_header_row_y(+10.16, ys, h_mm=8.5)

    z_pcb = 8.5 + 2.54
    v.box(-10.16, 0.0, 8.5, 2.50, 15.24, 2.54, (0.12, 0.12, 0.13))
    v.box(+10.16, 0.0, 8.5, 2.50, 15.24, 2.54, (0.12, 0.12, 0.13))

    # Dark royal-blue 23 x 25 mm PCB
    v.box(0.0, 0.0, z_pcb, 23.0, 25.0, 1.6, (0.06, 0.22, 0.56), spec=(0.25, 0.30, 0.45), shine=0.45)
    z_top = z_pcb + 1.6

    # Gold pads
    for py in ys:
        v.cyl_z(-10.16, py, z_top - 0.05, 0.85, 0.15, (0.86, 0.72, 0.25))
        v.cyl_z(+10.16, py, z_top - 0.05, 0.85, 0.15, (0.86, 0.72, 0.25))

    # Shielded metallic RJ45 Ethernet jack (16 x 21 x 13.5 mm) protruding toward North (-Y = -14.5..+6.5)
    v.box(0.0, -4.0, z_top, 16.0, 21.0, 13.5, (0.78, 0.80, 0.83), spec=(0.85, 0.85, 0.90), shine=0.85)
    # Dark front RJ45 cavity facing -Y
    v.box(0.0, -14.3, z_top + 2.5, 11.8, 0.7, 8.8, (0.08, 0.08, 0.10))
    # Green & Amber RJ45 Link/Activity LED lenses on front top corners
    v.box(-5.6, -14.35, z_top + 11.4, 2.4, 0.6, 1.4, (0.15, 0.88, 0.22), emit=(0.06, 0.30, 0.06))
    v.box(+5.6, -14.35, z_top + 11.4, 2.4, 0.6, 1.4, (0.95, 0.68, 0.10), emit=(0.30, 0.20, 0.02))

    # W5500 QFP-48 IC & 25 MHz crystal behind RJ45 (or underside/rear)
    v.box(0.0, 9.5, z_top, 7.0, 4.5, 1.1, (0.12, 0.12, 0.14))
    v.box(-6.0, 9.8, z_top, 3.2, 2.5, 0.8, (0.82, 0.80, 0.72), shine=0.8)
    v.add_smd_cap(5.5, 9.8, z_top, 2.0, 1.2, 0.8)
    v.write(path)


def build_ads1115_wrl(path: str):
    """GY-ADS1115 16-bit I2C ADC breakout module on 1x10 female header (pins along X=0, Y=0..22.86)."""
    v = VRMLBuilder()
    ys = [i * 2.54 for i in range(10)]
    v.add_female_header_row_y(0.0, ys, h_mm=8.5)
    v.box(0.0, 11.43, 8.5, 2.50, 25.4, 2.54, (0.12, 0.12, 0.13))

    z_pcb = 8.5 + 2.54
    # Deep blue-purple ADS1115 PCB: X=-1.5..+16.5 (18 mm), Y=-1.5..+24.36 (25.86 mm)
    v.box(7.5, 11.43, z_pcb, 18.0, 25.86, 1.6, (0.12, 0.18, 0.54), spec=(0.25, 0.25, 0.4), shine=0.45)
    z_top = z_pcb + 1.6
    for py in ys:
        v.cyl_z(0.0, py, z_top - 0.05, 0.85, 0.15, (0.86, 0.72, 0.25))

    # Corner gold mounting rings on right side
    v.cyl_z(13.5, 1.5, z_top - 0.05, 1.8, 0.15, (0.86, 0.72, 0.25))
    v.cyl_z(13.5, 21.36, z_top - 0.05, 1.8, 0.15, (0.86, 0.72, 0.25))

    # ADS1115 MSOP-10 IC in center
    v.box(8.0, 11.43, z_top, 3.2, 3.2, 1.0, (0.12, 0.12, 0.14))
    v.box(8.0, 11.43, z_top + 0.08, 4.9, 2.6, 0.25, (0.80, 0.82, 0.84), shine=0.8)
    # Pull-up SMD resistors & decoupling cap
    for ry in (5.0, 7.2, 15.6, 17.8):
        v.add_smd_res(7.8, ry, z_top, 2.0, 1.1, 0.55)
    v.add_smd_cap(12.2, 11.43, z_top, 2.2, 1.3, 0.85)
    v.write(path)


def build_microsd_wrl(path: str):
    """microSD SPI 3.3V module on 1x6 female header (pins along Y=0, X=-6.35..+6.35; slot facing North -Y)."""
    v = VRMLBuilder()
    xs = [-6.35 + i * 2.54 for i in range(6)]
    v.add_female_header_row_x(xs, 0.0, h_mm=8.5)
    v.box(0.0, 0.0, 8.5, 15.24, 2.50, 2.54, (0.12, 0.12, 0.13))

    z_pcb = 8.5 + 2.54
    # Royal-blue 20 x 24 mm PCB (X=-10..+10, Y=-22..+2)
    v.box(0.0, -10.0, z_pcb, 20.0, 24.0, 1.6, (0.08, 0.28, 0.65), spec=(0.25, 0.30, 0.45), shine=0.45)
    z_top = z_pcb + 1.6
    for px in xs:
        v.cyl_z(px, 0.0, z_top - 0.05, 0.85, 0.15, (0.86, 0.72, 0.25))

    # Brushed-steel microSD metal socket facing North (-Y)
    v.box(0.0, -14.2, z_top, 14.4, 15.0, 1.9, (0.80, 0.82, 0.85), spec=(0.9, 0.9, 0.92), shine=0.9)
    # Dark microSD card slightly protruding from North slot edge!
    v.box(0.0, -21.8, z_top + 0.3, 11.0, 4.0, 1.0, (0.12, 0.12, 0.14), spec=(0.3, 0.3, 0.3))
    v.box(0.0, -23.0, z_top + 1.25, 9.5, 1.0, 0.12, (0.85, 0.18, 0.14))  # red stripe accent

    # SMD passives between header and socket
    for px in (-5.5, -2.0, 1.5, 5.0):
        v.add_smd_res(px, -4.0, z_top, 1.8, 1.0, 0.5)
    v.add_smd_cap(7.5, -4.5, z_top, 2.0, 1.3, 0.85)
    v.write(path)


def build_max3485_breakout_wrl(path: str):
    """
    EXACT 3D replica of the user's blue MAX485/MAX3485 TTL-to-RS485 breakout module (44.0 x 14.0 mm):
      - Left 1x4 female header at X=-20.32 mm: RO, RE, DE, DI (Y=-3.81..+3.81)
      - Right 1x4 female header at X=+20.32 mm: VCC, B, A, GND (Y=-3.81..+3.81)
      - Blue PCB (44 x 14 x 1.6 mm), SOIC-8 IC, R1..R7 SMD resistors, tan MLCC C1
      - Iconic bright green 2-pin 5.08 mm screw terminal block with silver screws!
    """
    v = VRMLBuilder()
    ys = [-3.81, -1.27, 1.27, 3.81]
    v.add_female_header_row_y(-20.32, ys, h_mm=8.5)
    v.add_female_header_row_y(+20.32, ys, h_mm=8.5)

    z_pcb = 8.5 + 2.54
    v.box(-20.32, 0.0, 8.5, 2.50, 10.16, 2.54, (0.12, 0.12, 0.13))
    v.box(+20.32, 0.0, 8.5, 2.50, 10.16, 2.54, (0.12, 0.12, 0.13))

    # Royal-blue 44.0 x 14.0 x 1.6 mm PCB
    v.box(0.0, 0.0, z_pcb, 44.0, 14.0, 1.6, (0.05, 0.26, 0.62), spec=(0.25, 0.35, 0.50), shine=0.45)
    z_top = z_pcb + 1.6

    # Solder pads on top of breakout PCB
    for py in ys:
        v.cyl_z(-20.32, py, z_top - 0.05, 0.85, 0.15, (0.80, 0.82, 0.84))
        v.cyl_z(+20.32, py, z_top - 0.05, 0.85, 0.15, (0.80, 0.82, 0.84))

    # R1..R4 (103) vertical column on the left (-12.5 mm)
    for ry in (-4.2, -1.5, 1.3, 4.1):
        v.add_smd_res(-12.5, ry, z_top, 2.4, 1.3, 0.55)

    # SOIC-8 MAX3485 IC (at X=-4.5, Y=-1.8) with 8 silver gull-wing pins
    v.box(-4.5, -1.8, z_top + 0.1, 4.9, 3.9, 1.4, (0.12, 0.12, 0.14), spec=(0.25, 0.25, 0.25))
    for lx in (-6.4, -5.13, -3.86, -2.6):
        v.box(lx, -4.3, z_top, 0.45, 1.3, 0.3, (0.80, 0.82, 0.84), shine=0.8)
        v.box(lx, +0.7, z_top, 0.45, 1.3, 0.3, (0.80, 0.82, 0.84), shine=0.8)

    # Tan MLCC C1 below SOIC-8, and R5/R6/R7 between IC and green terminal
    v.add_smd_cap(-5.2, 4.2, z_top, 3.2, 1.7, 1.1)
    v.add_smd_cap(2.0, -4.4, z_top, 2.0, 1.2, 0.85)
    v.add_smd_res(2.0, -1.5, z_top, 2.4, 1.3, 0.55)
    v.add_smd_res(2.0, 1.3, z_top, 2.4, 1.3, 0.55)
    v.add_smd_res(2.0, 4.2, z_top, 2.4, 1.3, 0.55)

    # Iconic bright-green 2-pin 5.08 mm screw terminal block (at X=+12.0, Y=0.0, size 7.6 x 10.2 x 10.0 mm)
    v.box(12.0, 0.0, z_top, 7.6, 10.2, 10.0, (0.10, 0.68, 0.22), spec=(0.25, 0.40, 0.25), shine=0.45)
    # Recessed screw wells & metallic Philips screws on top
    for sy in (-2.54, +2.54):
        v.cyl_z(12.0, sy, z_top + 8.6, 1.9, 1.5, (0.07, 0.46, 0.15))
        v.cyl_z(12.0, sy, z_top + 9.2, 1.55, 0.9, (0.80, 0.82, 0.85), spec=(0.9, 0.9, 0.95), shine=0.9)
        # Screw slot line
        v.box(12.0, sy, z_top + 10.05, 2.2, 0.35, 0.15, (0.30, 0.32, 0.34))
        # Side wire-entry cavity facing +X (toward right header)
        v.box(15.65, sy, z_top + 1.8, 0.5, 3.2, 4.0, (0.05, 0.05, 0.06))
        v.box(15.3, sy, z_top + 2.2, 0.8, 2.4, 2.4, (0.75, 0.77, 0.80), shine=0.8)

    v.write(path)


def build_ptc_polyfuse_wrl(path: str):
    """Amber-gold radial PTC resettable polyfuse (pitch 5.08 mm: pins at -2.54 and +2.54)."""
    v = VRMLBuilder()
    # Two vertical metallic leads
    v.cyl_z(-2.54, 0.0, -2.5, 0.35, 5.5, (0.82, 0.84, 0.86), shine=0.85)
    v.cyl_z(+2.54, 0.0, -2.5, 0.35, 5.5, (0.82, 0.84, 0.86), shine=0.85)
    # Amber-yellow polymer radial disc body (7.8 x 2.6 x 8.5 mm, standing on leads at Z=2.2 mm)
    v.box(0.0, 0.0, 2.2, 7.8, 2.6, 8.2, (0.88, 0.62, 0.16), spec=(0.35, 0.30, 0.18), shine=0.4)
    v.write(path)


def generate_all_3d_models():
    os.makedirs(MODELS_DIR, exist_ok=True)
    kicad_3d = find_kicad_3d_dir()
    copied = 0
    if kicad_3d:
        for dst_name, rel_src in KICAD_STEP_COPIES.items():
            src = os.path.join(kicad_3d, rel_src)
            dst = os.path.join(MODELS_DIR, dst_name)
            if os.path.isfile(src):
                shutil.copy2(src, dst)
                copied += 1
            else:
                print(f"  [WARN] Missing KiCad 3D model: {src}")

    build_nucleo_l432kc_wrl(os.path.join(MODELS_DIR, "Module_NUCLEO_L432KC.wrl"))
    build_usr_es1_w5500_wrl(os.path.join(MODELS_DIR, "Module_USR_ES1_W5500.wrl"))
    build_ads1115_wrl(os.path.join(MODELS_DIR, "Module_ADS1115.wrl"))
    build_microsd_wrl(os.path.join(MODELS_DIR, "Module_microSD_SPI.wrl"))
    build_max3485_breakout_wrl(os.path.join(MODELS_DIR, "Module_MAX3485_Breakout.wrl"))
    build_ptc_polyfuse_wrl(os.path.join(MODELS_DIR, "PTC_Polyfuse_P5.08mm.wrl"))

    print(f"Prepared 3D model library in {MODELS_DIR}: {copied} KiCad STEP models + 6 custom VRML module/PTC models.")


if __name__ == "__main__":
    generate_all_3d_models()

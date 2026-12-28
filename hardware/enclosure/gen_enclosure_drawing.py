#!/usr/bin/env python3
"""
Scaled Technical Drawing Generator for Industrial IP65 Enclosure Integration
Generates both vector SVG and high-resolution PNG (for thesis & repo docs):
  - hardware/enclosure/enclosure_layout_IP65.svg
  - hardware/enclosure/enclosure_layout_IP65.png

Exact dimensions (100% coherent with nodo_pv_carrier v3.0 & TRACO POWER TMP 15512C):
  - Industrial IP65 Box : 255.0 x 200.0 x 100.0 mm (ABS/PC UV-stabilized, vertical mount)
  - Mounting Backplate  : 230.0 x 175.0 mm (galvanized steel)
  - Carrier PCB v3.0    : 125.0 x 90.0 mm (4x M3 @ 115.0 x 80.0 mm, 5.0 mm inset; Non-PTH + SMD B.Cu)
  - TRACO TMP 15512C    : 54.0 x 96.0 x 23.3 mm (4x 3.5 mm @ 46.0 x 88.0 mm, vertical right)
  - Bottom Cable Glands : 7 active (M20/RJ45 + 5x PG7 + PG9 AC) + 1 spare PG7
"""

import os
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
SVG_PATH = os.path.join(OUT_DIR, "enclosure_layout_IP65.svg")
PNG_PATH = os.path.join(OUT_DIR, "enclosure_layout_IP65.png")

# Enclosure geometry in mm (origin = top-left outer corner of 255 x 200 mm IP65 box)
BOX_W, BOX_H = 255.0, 200.0
PLATE_X, PLATE_Y, PLATE_W, PLATE_H = 12.5, 12.5, 230.0, 175.0

# Carrier PCB v3.0 (125 x 90 mm) cleanly positioned on left side of backplate
PCB_X, PCB_Y, PCB_W, PCB_H = 22.0, 38.0, 125.0, 90.0

# TRACO POWER TMP 15512C (54 x 96 mm) vertical on right side of backplate
PSU_X, PSU_Y, PSU_W, PSU_H = 180.0, 44.0, 54.0, 96.0

# Bottom cable glands (prensaestopas) along Y = BOX_H (200 mm), aligned directly below PCB/PSU
GLANDS = [
    # (x_mm, type_str, label1, label2, color, pcb_target_x)
    (PCB_X + 21.0,  "M20 / RJ45", "Ethernet LAN", "Cat5e/6 (W5500)", "#1d4ed8", PCB_X + 21.0),
    (PCB_X + 42.6,  "PG7",        "RS-485",       "Huawei L1",       "#7c3aed", PCB_X + 42.6),
    (PCB_X + 57.5,  "PG7",        "UV / Aux",     "Aux 0-3.3V",      "#0d9488", PCB_X + 57.5),
    (PCB_X + 72.6,  "PG7",        "SP Lite2",     "Irradiancia",     "#d97706", PCB_X + 72.6),
    (PCB_X + 90.1,  "PG7",        "GTP-SG #1",    "PT100 (0-4V)",    "#ea580c", PCB_X + 90.1),
    (PCB_X + 107.6, "PG7",        "GTP-SG #2",    "PT100 (0-4V)",    "#ea580c", PCB_X + 107.6),
    (160.0,         "PG7*",       "Reserva",      "Tapon IP65",      "#64748b", None),
    (PSU_X + 27.0,  "PG9",        "220 VAC",      "L / N (+PE)",     "#dc2626", PSU_X + 27.0),
]

MODS_V3 = [
    # (x, y, w, h, fill, stroke, text1, text2, is_dark_txt)
    (9.5,  1.0,  20.0, 24.0, "#1d4ed8", "#93c5fd", "J_SD", "microSD", False),
    (32.2, 1.4,  20.3, 8.2,  "#16a34a", "#bbf7d0", "J_OLED 1x4", "", False),
    (57.2, 1.5,  18.5, 50.3, "#f8fafc", "#475569", "NUCLEO", "L432KC", True),
    (34.0, 22.0, 14.0, 44.0, "#1e40af", "#93c5fd", "U4", "MAX3485", False),
    (87.0, 46.5, 25.8, 18.0, "#1d4ed8", "#93c5fd", "U3 ADS1115", "0x48", False),
    (9.5,  62.5, 23.0, 27.0, "#1e3a8a", "#93c5fd", "U5 USR-ES1", "RJ45", False),
    # Bottom screw terminals (Y=80.4..88.6)
    (35.0, 80.4, 15.2, 8.2, "#16a34a", "#bbf7d0", "RS485", "", False),
    (52.5, 80.4, 10.2, 8.2, "#16a34a", "#bbf7d0", "UV", "", False),
    (65.0, 80.4, 15.2, 8.2, "#16a34a", "#bbf7d0", "PIRA", "", False),
    (82.5, 80.4, 15.2, 8.2, "#16a34a", "#bbf7d0", "TMOD", "", False),
    (100.0, 80.4, 15.2, 8.2, "#16a34a", "#bbf7d0", "TAMB", "", False),
    # Right screw terminals
    (115.4, 13.6, 8.2, 25.4, "#16a34a", "#bbf7d0", "PWR", "IN", False),
    (115.4, 45.3, 8.2, 15.2, "#16a34a", "#bbf7d0", "±12", "", False),
]


def build_svg():
    sc = 4.0
    ox, oy = 110.0, 68.0
    W = int(BOX_W * sc + 200)
    H = int(BOX_H * sc + 250)

    def sx(x): return ox + x * sc
    def sy(y): return oy + y * sc

    el = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<defs>',
        '  <style>',
        '    .title { font: bold 20px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '    .sub   { font: 13px "Segoe UI", Arial, sans-serif; fill: #475569; }',
        '    .lbl   { font: bold 12px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '    .lblw  { font: bold 12px "Segoe UI", Arial, sans-serif; fill: #ffffff; }',
        '    .sm    { font: 10.5px "Segoe UI", Arial, sans-serif; fill: #1e293b; }',
        '    .smw   { font: 10.5px "Segoe UI", Arial, sans-serif; fill: #f8fafc; }',
        '    .dim   { font: bold 12px "Segoe UI", Arial, sans-serif; fill: #0f172a; }',
        '  </style>',
        '  <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '    <path d="M 0 1 L 10 5 L 0 9 z" fill="#0f172a"/>',
        '  </marker>',
        '</defs>',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
    ]

    el.append(f'<rect x="{sx(0):.1f}" y="{sy(0):.1f}" width="{BOX_W*sc:.1f}" height="{BOX_H*sc:.1f}" rx="18" fill="#e2e8f0" stroke="#334155" stroke-width="3.5"/>')
    el.append(f'<rect x="{sx(6):.1f}" y="{sy(6):.1f}" width="{(BOX_W-12)*sc:.1f}" height="{(BOX_H-12)*sc:.1f}" rx="10" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="6,4"/>')
    el.append(f'<rect x="{sx(PLATE_X):.1f}" y="{sy(PLATE_Y):.1f}" width="{PLATE_W*sc:.1f}" height="{PLATE_H*sc:.1f}" rx="4" fill="#f1f5f9" stroke="#64748b" stroke-width="1.5"/>')
    el.append(f'<text x="{sx(PLATE_X+4):.1f}" y="{sy(PLATE_Y+4.5):.1f}" class="sm" fill="#64748b">Placa de montaje galvanizada (230 x 175 mm)</text>')

    el.append(f'<rect x="{sx(174):.1f}" y="{sy(140):.1f}" width="{67*sc:.1f}" height="{54*sc:.1f}" fill="#fee2e2" fill-opacity="0.55" stroke="#ef4444" stroke-width="1.2" stroke-dasharray="5,3"/>')
    el.append(f'<text x="{sx(207.5):.1f}" y="{sy(172):.1f}" text-anchor="middle" class="sm" fill="#b91c1c" font-weight="bold">ZONA AC AISLADA</text>')
    el.append(f'<text x="{sx(207.5):.1f}" y="{sy(183):.1f}" text-anchor="middle" class="sm" fill="#b91c1c">100-240 VAC (L/N)</text>')
    el.append(f'<rect x="{sx(170.5):.1f}" y="{sy(138):.1f}" width="{3.0*sc:.1f}" height="{56*sc:.1f}" fill="#dc2626" opacity="0.85"/>')

    el.append(f'<rect x="{sx(22):.1f}" y="{sy(17):.1f}" width="{125*sc:.1f}" height="{15*sc:.1f}" fill="#dbeafe" fill-opacity="0.55" stroke="#3b82f6" stroke-width="1" stroke-dasharray="4,3"/>')
    el.append(f'<text x="{sx(84.5):.1f}" y="{sy(26.5):.1f}" text-anchor="middle" class="sm" fill="#1d4ed8" font-weight="bold">ZONA SERVICIO: microSD + Cable OLED Tapa + USB ST-LINK</text>')

    # Carrier PCB v3.0 (125 x 90 mm)
    el.append(f'<rect x="{sx(PCB_X):.1f}" y="{sy(PCB_Y):.1f}" width="{PCB_W*sc:.1f}" height="{PCB_H*sc:.1f}" rx="4" fill="#14532d" stroke="#052e16" stroke-width="2.5"/>')
    for mx, my in [(5, 5), (120, 5), (5, 85), (120, 85)]:
        el.append(f'<circle cx="{sx(PCB_X+mx):.1f}" cy="{sy(PCB_Y+my):.1f}" r="{2.8*sc:.1f}" fill="#cbd5e1" stroke="#0f172a" stroke-width="1"/>')
        el.append(f'<circle cx="{sx(PCB_X+mx):.1f}" cy="{sy(PCB_Y+my):.1f}" r="{1.6*sc:.1f}" fill="#ffffff"/>')

    for mx, my, mw, mh, fl, st, t1, t2, dark in MODS_V3:
        tc = "lbl" if dark else "smw"
        el.append(f'<rect x="{sx(PCB_X+mx):.1f}" y="{sy(PCB_Y+my):.1f}" width="{mw*sc:.1f}" height="{mh*sc:.1f}" rx="2" fill="{fl}" stroke="{st}" stroke-width="1.3"/>')
        cx, cy = sx(PCB_X + mx + mw / 2), sy(PCB_Y + my + mh / 2)
        if t2:
            el.append(f'<text x="{cx:.1f}" y="{cy-4:.1f}" text-anchor="middle" class="{tc}">{t1}</text>')
            el.append(f'<text x="{cx:.1f}" y="{cy+9:.1f}" text-anchor="middle" class="{tc}">{t2}</text>')
        else:
            el.append(f'<text x="{cx:.1f}" y="{cy+4:.1f}" text-anchor="middle" class="{tc}">{t1}</text>')

    el.append(f'<rect x="{sx(PCB_X+62.5):.1f}" y="{sy(PCB_Y-1.0):.1f}" width="{8.0*sc:.1f}" height="{5.0*sc:.1f}" fill="#cbd5e1" stroke="#334155" stroke-width="1"/>')
    el.append(f'<text x="{sx(PCB_X+66.5):.1f}" y="{sy(PCB_Y-3.0):.1f}" text-anchor="middle" class="sm" fill="#1d4ed8">USB ST-LINK</text>')
    el.append(f'<path d="M {sx(PCB_X+42.4):.1f} {sy(PCB_Y+1.4):.1f} L {sx(PCB_X+42.4):.1f} {sy(PCB_Y-11.0):.1f}" stroke="#0284c7" stroke-width="2.5" stroke-dasharray="4,2" marker-end="url(#arr)"/>')
    el.append(f'<text x="{sx(PCB_X+42.4):.1f}" y="{sy(PCB_Y-13.5):.1f}" text-anchor="middle" class="sm" fill="#0369a1" font-weight="bold">OLED 0.96" tapa</text>')

    el.append(f'<text x="{sx(PCB_X+66):.1f}" y="{sy(PCB_Y+69):.1f}" text-anchor="middle" class="lblw">PCB BASE</text>')
    el.append(f'<text x="{sx(PCB_X+66):.1f}" y="{sy(PCB_Y+74):.1f}" text-anchor="middle" class="smw">125 x 90 mm (Non-PTH + SMD)</text>')

    # TRACO POWER TMP 15512C
    el.append(f'<rect x="{sx(PSU_X):.1f}" y="{sy(PSU_Y):.1f}" width="{PSU_W*sc:.1f}" height="{PSU_H*sc:.1f}" rx="4" fill="#64748b" stroke="#1e293b" stroke-width="2.2"/>')
    el.append(f'<rect x="{sx(PSU_X+4):.1f}" y="{sy(PSU_Y+14):.1f}" width="{(PSU_W-8)*sc:.1f}" height="{(PSU_H-28)*sc:.1f}" rx="2" fill="#e11d48" stroke="#9f1239" stroke-width="1"/>')
    el.append(f'<rect x="{sx(PSU_X+12):.1f}" y="{sy(PSU_Y+2):.1f}" width="{30*sc:.1f}" height="{10*sc:.1f}" fill="#16a34a" stroke="#052e16" stroke-width="1.3"/>')
    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+8.5):.1f}" text-anchor="middle" class="smw" font-weight="bold">-12 G12 +12 G5 +5</text>')
    el.append(f'<rect x="{sx(PSU_X+19):.1f}" y="{sy(PSU_Y+PSU_H-12):.1f}" width="{16*sc:.1f}" height="{10*sc:.1f}" fill="#16a34a" stroke="#052e16" stroke-width="1.3"/>')
    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+PSU_H-5.5):.1f}" text-anchor="middle" class="smw" font-weight="bold">AC L | N</text>')
    for mx, my in [(4, 4), (50, 4), (4, 92), (50, 92)]:
        el.append(f'<circle cx="{sx(PSU_X+mx):.1f}" cy="{sy(PSU_Y+my):.1f}" r="{1.8*sc:.1f}" fill="#ffffff" stroke="#0f172a" stroke-width="1"/>')

    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+42):.1f}" text-anchor="middle" class="lblw">TRACO POWER</text>')
    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+50):.1f}" text-anchor="middle" class="lblw">TMP 15512C</text>')
    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+58):.1f}" text-anchor="middle" class="smw">54 x 96 x 23.3 mm</text>')
    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+66):.1f}" text-anchor="middle" class="smw">+5V/2A | ±12V/0.2A</text>')
    el.append(f'<text x="{sx(PSU_X+27):.1f}" y="{sy(PSU_Y+74):.1f}" text-anchor="middle" class="smw">100-240 VAC (15W)</text>')

    wire_colors = ["#1d4ed8", "#1e293b", "#f59e0b", "#475569", "#dc2626"]
    for idx, col in enumerate(wire_colors):
        tx = PSU_X + 15.0 + idx * 6.0
        ty = PSU_Y + 2.0
        jy = PCB_Y + 36.5 - idx * 5.08
        jx = PCB_X + PCB_W
        bend_y = PSU_Y - 12.0 + (4 - idx) * 2.4
        gutter_x = PCB_X + PCB_W + 9.0 + (4 - idx) * 3.0
        d = f"M {sx(tx):.1f} {sy(ty):.1f} L {sx(tx):.1f} {sy(bend_y):.1f} L {sx(gutter_x):.1f} {sy(bend_y):.1f} L {sx(gutter_x):.1f} {sy(jy):.1f} L {sx(jx):.1f} {sy(jy):.1f}"
        el.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.4" stroke-linejoin="round"/>')
    el.append(f'<text x="{sx(163):.1f}" y="{sy(28):.1f}" text-anchor="middle" class="sm" font-weight="bold" fill="#0f172a">5 hilos DC (18 AWG)</text>')
    el.append(f'<text x="{sx(163):.1f}" y="{sy(32.5):.1f}" text-anchor="middle" class="sm" fill="#475569">0 cruces</text>')

    for gx, gtype, l1, l2, col, target_x in GLANDS:
        gw = 14.0 if "M20" in gtype else (12.0 if "PG9" in gtype else 10.0)
        el.append(f'<rect x="{sx(gx - gw/2):.1f}" y="{sy(BOX_H - 6.0):.1f}" width="{gw*sc:.1f}" height="{6.0*sc:.1f}" fill="#94a3b8" stroke="#334155" stroke-width="1.2"/>')
        el.append(f'<rect x="{sx(gx - gw/2 + 1.0):.1f}" y="{sy(BOX_H):.1f}" width="{(gw-2.0)*sc:.1f}" height="{16.0*sc:.1f}" rx="2" fill="#475569" stroke="#0f172a" stroke-width="1.4"/>')
        el.append(f'<rect x="{sx(gx - gw/2 + 2.0):.1f}" y="{sy(BOX_H + 10.0):.1f}" width="{(gw-4.0)*sc:.1f}" height="{8.0*sc:.1f}" rx="2" fill="#334155"/>')
        if target_x is not None:
            top_y = (PSU_Y + PSU_H) if "PG9" in gtype else (PCB_Y + PCB_H)
            el.append(f'<line x1="{sx(gx):.1f}" y1="{sy(BOX_H - 6.0):.1f}" x2="{sx(target_x):.1f}" y2="{sy(top_y):.1f}" stroke="{col}" stroke-width="3.2"/>')
            el.append(f'<line x1="{sx(gx):.1f}" y1="{sy(BOX_H + 18.0):.1f}" x2="{sx(gx):.1f}" y2="{sy(BOX_H + 26.0):.1f}" stroke="{col}" stroke-width="3.2" stroke-dasharray="5,2"/>')
        el.append(f'<text x="{sx(gx):.1f}" y="{sy(BOX_H + 31.0):.1f}" text-anchor="middle" class="lbl" fill="{col}">{gtype}</text>')
        el.append(f'<text x="{sx(gx):.1f}" y="{sy(BOX_H + 35.5):.1f}" text-anchor="middle" class="sm" font-weight="bold">{l1}</text>')
        el.append(f'<text x="{sx(gx):.1f}" y="{sy(BOX_H + 39.5):.1f}" text-anchor="middle" class="sm">{l2}</text>')

    el.append(f'<line x1="{sx(0):.1f}" y1="{sy(-8):.1f}" x2="{sx(BOX_W):.1f}" y2="{sy(-8):.1f}" stroke="#0f172a" stroke-width="1.4" marker-start="url(#arr)" marker-end="url(#arr)"/>')
    el.append(f'<text x="{sx(BOX_W/2):.1f}" y="{sy(-10.5):.1f}" text-anchor="middle" class="dim">255.0 mm (Ancho exterior caja IP65)</text>')
    el.append(f'<line x1="{sx(-10):.1f}" y1="{sy(0):.1f}" x2="{sx(-10):.1f}" y2="{sy(BOX_H):.1f}" stroke="#0f172a" stroke-width="1.4" marker-start="url(#arr)" marker-end="url(#arr)"/>')
    el.append(f'<text x="{sx(-14):.1f}" y="{sy(BOX_H/2):.1f}" text-anchor="middle" class="dim" transform="rotate(-90 {sx(-14):.1f} {sy(BOX_H/2):.1f})">200.0 mm (Alto exterior caja IP65 | Profundidad 100.0 mm)</text>')
    el.append('</svg>')

    with open(SVG_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(el))
    print(f"Wrote SVG: {SVG_PATH}")


def build_png():
    sc = 6.0
    ox, oy = 155, 102
    W = int(BOX_W * sc + 275)
    H = int(BOX_H * sc + 370)
    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)

    def load_font(size, bold=False):
        for fname in (["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]):
            p = os.path.join(r"C:\Windows\Fonts", fname)
            if os.path.isfile(p):
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()

    f_title = load_font(30, True)
    f_sub   = load_font(20, False)
    f_lbl   = load_font(19, True)
    f_sm    = load_font(16, False)
    f_sm2   = load_font(13, False)
    f_smb   = load_font(16, True)
    f_xs    = load_font(14, True)

    def sx(x): return int(round(ox + x * sc))
    def sy(y): return int(round(oy + y * sc))
    def rect(x, y, w, h, fill, outline, width=2, radius=0):
        box = [sx(x), sy(y), sx(x + w), sy(y + h)]
        if radius > 0:
            d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
        else:
            d.rectangle(box, fill=fill, outline=outline, width=width)
    def text_c(x, y, txt, font, fill="#0f172a"):
        d.text((sx(x), sy(y)), txt, font=font, fill=fill, anchor="mm")

    rect(0, 0, BOX_W, BOX_H, "#e2e8f0", "#334155", width=5, radius=24)
    rect(6, 6, BOX_W - 12, BOX_H - 12, "#f8fafc", "#94a3b8", width=2, radius=14)
    rect(PLATE_X, PLATE_Y, PLATE_W, PLATE_H, "#f1f5f9", "#64748b", width=2, radius=6)
    d.text((sx(PLATE_X + 3), sy(PLATE_Y + 0.8)), "Placa de montaje galvanizada (230 x 175 mm)", font=f_xs, fill="#64748b")

    rect(174, 140, 67, 47, "#fee2e2", "#ef4444", width=2)
    text_c(207.5, 162, "ZONA AC AISLADA", f_smb, "#b91c1c")
    text_c(207.5, 171, "100-240 VAC (L / N)", f_sm, "#b91c1c")
    rect(170.5, 138, 3.0, 49, "#dc2626", "#991b1b", width=1)

    rect(22, 18.5, 125, 13, "#dbeafe", "#3b82f6", width=2)
    text_c(84.5, 25.0, "ZONA SERVICIO: microSD + Cable OLED Tapa + USB ST-LINK", f_xs, "#1d4ed8")

    # Carrier PCB v3.0 (125 x 90 mm)
    rect(PCB_X, PCB_Y, PCB_W, PCB_H, "#14532d", "#052e16", width=4, radius=6)
    for mx, my in [(5, 5), (120, 5), (5, 85), (120, 85)]:
        r1, r2 = int(2.8 * sc), int(1.6 * sc)
        cx, cy = sx(PCB_X + mx), sy(PCB_Y + my)
        d.ellipse([cx - r1, cy - r1, cx + r1, cy + r1], fill="#cbd5e1", outline="#0f172a", width=2)
        d.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], fill="#ffffff")

    for mx, my, mw, mh, fl, st, t1, t2, dark in MODS_V3:
        tc = "#0f172a" if dark else "#ffffff"
        rect(PCB_X + mx, PCB_Y + my, mw, mh, fl, st, width=2, radius=3)
        if t2:
            text_c(PCB_X + mx + mw / 2, PCB_Y + my + mh / 2 - 2.6, t1, f_xs, tc)
            text_c(PCB_X + mx + mw / 2, PCB_Y + my + mh / 2 + 2.8, t2, f_xs, tc)
        else:
            text_c(PCB_X + mx + mw / 2, PCB_Y + my + mh / 2, t1, f_xs, tc)

    rect(PCB_X + 62.5, PCB_Y - 1.5, 8.0, 4.5, "#cbd5e1", "#334155", width=2)
    text_c(PCB_X + 66, PCB_Y + 69, "PCB BASE", f_lbl, "#ffffff")
    text_c(PCB_X + 66, PCB_Y + 75, "125 x 90 mm (Non-PTH + SMD)", f_xs, "#dcfce7")

    # TRACO TMP 15512C
    rect(PSU_X, PSU_Y, PSU_W, PSU_H, "#64748b", "#1e293b", width=3, radius=6)
    rect(PSU_X + 4, PSU_Y + 14, PSU_W - 8, PSU_H - 28, "#e11d48", "#9f1239", width=2, radius=3)
    rect(PSU_X + 12, PSU_Y + 2, 30, 10, "#16a34a", "#052e16", width=2)
    text_c(PSU_X + 27, PSU_Y + 7, "-12 G12 +12 G5 +5", f_xs, "#ffffff")
    rect(PSU_X + 19, PSU_Y + PSU_H - 12, 16, 10, "#16a34a", "#052e16", width=2)
    text_c(PSU_X + 27, PSU_Y + PSU_H - 7, "AC L | N", f_xs, "#ffffff")
    for mx, my in [(4, 4), (50, 4), (4, 92), (50, 92)]:
        r = int(1.8 * sc)
        cx, cy = sx(PSU_X + mx), sy(PSU_Y + my)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#ffffff", outline="#0f172a", width=2)
    text_c(PSU_X + 27, PSU_Y + 38, "TRACO POWER", f_lbl, "#ffffff")
    text_c(PSU_X + 27, PSU_Y + 46, "TMP 15512C", f_lbl, "#ffffff")
    text_c(PSU_X + 27, PSU_Y + 55, "54 x 96 x 23.3 mm", f_sm, "#ffe4e6")
    text_c(PSU_X + 27, PSU_Y + 63, "+5V/2A | ±12V/0.2A", f_sm, "#ffe4e6")
    text_c(PSU_X + 27, PSU_Y + 71, "100-240 VAC (15W)", f_sm, "#ffe4e6")

    wire_colors = ["#1d4ed8", "#1e293b", "#f59e0b", "#475569", "#dc2626"]
    for idx, col in enumerate(wire_colors):
        tx = PSU_X + 15.0 + idx * 6.0
        ty = PSU_Y + 2.0
        jy = PCB_Y + 36.5 - idx * 5.08
        jx = PCB_X + PCB_W
        bend_y = PSU_Y - 12.0 + (4 - idx) * 2.4
        gutter_x = PCB_X + PCB_W + 9.0 + (4 - idx) * 3.0
        pts = [(sx(tx), sy(ty)), (sx(tx), sy(bend_y)), (sx(gutter_x), sy(bend_y)), (sx(gutter_x), sy(jy)), (sx(jx), sy(jy))]
        d.line(pts, fill=col, width=4, joint="curve")
    text_c(163, 26, "5 hilos DC", f_xs, "#0f172a")
    text_c(163, 30.5, "(0 cruces)", f_xs, "#475569")

    for gx, gtype, l1, l2, col, target_x in GLANDS:
        gw = 14.0 if "M20" in gtype else (12.0 if "PG9" in gtype else 10.0)
        rect(gx - gw / 2, BOX_H - 6.0, gw, 6.0, "#94a3b8", "#334155", width=2)
        rect(gx - gw / 2 + 1.0, BOX_H, gw - 2.0, 15.0, "#475569", "#0f172a", width=2, radius=3)
        rect(gx - gw / 2 + 2.0, BOX_H + 10.0, gw - 4.0, 7.0, "#334155", "#0f172a", width=2, radius=2)
        if target_x is not None:
            top_y = (PSU_Y + PSU_H) if "PG9" in gtype else (PCB_Y + PCB_H)
            d.line([(sx(gx), sy(BOX_H - 6.0)), (sx(target_x), sy(top_y))], fill=col, width=5)
            d.line([(sx(gx), sy(BOX_H + 17.0)), (sx(gx), sy(BOX_H + 24.0))], fill=col, width=5)
        text_c(gx, BOX_H + 29.5, gtype, f_smb, col)
        text_c(gx, BOX_H + 34.5, l1, f_xs, "#0f172a")
        text_c(gx, BOX_H + 39.0, l2, f_sm2, "#475569")

    d.line([(sx(0), sy(-7)), (sx(BOX_W), sy(-7))], fill="#0f172a", width=3)
    d.line([(sx(0), sy(-10)), (sx(0), sy(-2))], fill="#0f172a", width=2)
    d.line([(sx(BOX_W), sy(-10)), (sx(BOX_W), sy(-2))], fill="#0f172a", width=2)
    text_c(BOX_W / 2, -11.5, "255.0 mm (Ancho exterior caja IP65)", f_lbl, "#0f172a")

    d.line([(sx(-10), sy(0)), (sx(-10), sy(BOX_H))], fill="#0f172a", width=3)
    d.line([(sx(-13), sy(0)), (sx(-3), sy(0))], fill="#0f172a", width=2)
    d.line([(sx(-13), sy(BOX_H)), (sx(-3), sy(BOX_H))], fill="#0f172a", width=2)
    text_c(-18, BOX_H / 2 - 4, "200.0 mm", f_lbl, "#0f172a")
    text_c(-18, BOX_H / 2 + 3, "(Prof. 100)", f_sm, "#475569")

    img.save(PNG_PATH, dpi=(300, 300))
    print(f"Wrote PNG: {PNG_PATH} ({img.size})")


if __name__ == "__main__":
    build_svg()
    build_png()

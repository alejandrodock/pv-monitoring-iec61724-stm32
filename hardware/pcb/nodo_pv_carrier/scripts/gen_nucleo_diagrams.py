#!/usr/bin/env python3
"""
Generate 6 crisp vector SVG -> high-DPI PNG architectural & hardware diagrams
100% standardized to NUCLEO-L432KC (STM32L432KCU6), replacing ALL legacy
STM32F103 / Blue Pill LaTeX TikZ figures in 'informe de grado v4.docx':

  1. Fig21_Arquitectura_Capas.png
  2. Fig22_Conexiones_NUCLEO_L432KC.png
  3. Fig23_Reloj_Alimentacion_NUCLEO.png
  4. Fig24_Conexion_SPLite2_ADS1115.png
  5. Fig25_SPI1_W5500_microSD.png
  6. Fig26_RS485_MAX3485_NUCLEO.png

Zero embedded top titles (captions go in Word); crisp vector layout with
zero overlapping labels; saved in outputs/figuras_informe/.
"""

import os
import subprocess
import tempfile
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJ_DIR = os.path.dirname(SCRIPT_DIR)
FIG_DIR = os.path.join(PROJ_DIR, "outputs", "figuras_informe")
os.makedirs(FIG_DIR, exist_ok=True)

CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

COMMON_DEFS = """
  <defs>
    <style>
      .ztitle { font: bold 14px "Segoe UI", Arial, sans-serif; }
      .btitle { font: bold 15px "Segoe UI", Arial, sans-serif; fill: #0f172a; }
      .bsub   { font: 12.5px "Segoe UI", Arial, sans-serif; fill: #334155; }
      .pin    { font: bold 12px "Consolas", "Segoe UI", monospace; fill: #0f172a; }
      .tag    { font: bold 11.5px "Segoe UI", Arial, sans-serif; fill: #0f172a; }
      .sm     { font: 11.5px "Segoe UI", Arial, sans-serif; fill: #334155; }
      .smb    { font: bold 11.5px "Segoe UI", Arial, sans-serif; fill: #1e293b; }
      .pill   { font: bold 13px "Segoe UI", Arial, sans-serif; fill: #ffffff; }
    </style>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#1d4ed8"/>
    </marker>
    <marker id="arr-teal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#0f766e"/>
    </marker>
    <marker id="arr-orange" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#c2410c"/>
    </marker>
    <marker id="arr-purple" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#7e22ce"/>
    </marker>
    <marker id="arr-crimson" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#9f1239"/>
    </marker>
    <marker id="arr-slate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#334155"/>
    </marker>
    <marker id="arr-green" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#15803d"/>
    </marker>
  </defs>
"""


def trim_white(img, pad=18, threshold=250):
    rgb = img.convert("RGB")
    mask = rgb.convert("L").point(lambda p: 255 if p < threshold else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgb
    c = rgb.crop(bbox)
    out = Image.new("RGB", (c.width + 2 * pad, c.height + 2 * pad), (255, 255, 255))
    out.paste(c, (pad, pad))
    return out


def render_svg_to_png(svg_str, out_png, w, h, tmp_dir):
    svg_p = os.path.join(tmp_dir, os.path.basename(out_png) + ".svg")
    html_p = os.path.join(tmp_dir, os.path.basename(out_png) + ".html")
    raw_p = os.path.join(tmp_dir, os.path.basename(out_png) + "_raw.png")
    with open(svg_p, "w", encoding="utf-8") as f:
        f.write(svg_str)
    svg_url = "file:///" + svg_p.replace("\\", "/")
    with open(html_p, "w", encoding="utf-8") as f:
        f.write(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;width:{w}px;height:{h}px;background:#fff;overflow:hidden;}}
img{{display:block;width:{w}px;height:{h}px;}}
</style></head><body><img src="{svg_url}"/></body></html>""")
    res = subprocess.run([
        CHROME_EXE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        f"--window-size={w},{h}", "--force-device-scale-factor=2",
        f"--screenshot={raw_p}", "file:///" + html_p.replace("\\", "/")
    ], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Chrome render failed: {res.stderr}")
    im = trim_white(Image.open(raw_p), pad=22)
    im.save(out_png, dpi=(300, 300))
    print(f"  -> {out_png} {im.size}")


def box(x, y, w, h, fill, stroke, rx=10, sw=2.0, dash=None):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{da}/>'


def badge(cx, cy, w, h, text, fill="#ffffff", stroke="#64748b", tcolor="#0f172a", fs=11.5):
    return (
        f'<rect x="{cx - w/2}" y="{cy - h/2}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
        f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="{fs}" font-weight="bold" fill="{tcolor}">{text}</text>'
    )


def svg_fig21():
    """Figura 21: Diagrama de Arquitectura General por Capas (100% NUCLEO-L432KC + GTP-SG + microSD + TRACO)."""
    W, H = 1380, 380
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', COMMON_DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']

    # 5 Layer Zones
    zones = [
        (16,  36, 218, 326, "#fff7ed", "#c2410c", "1. Capa de Campo"),
        (254, 36, 408, 326, "#f0fdfa", "#0f766e", "2. Capa Edge (Nodo Embebido)"),
        (682, 36, 232, 326, "#faf5ff", "#7e22ce", "3. Capa de Transporte"),
        (934, 36, 248, 326, "#eff6ff", "#1d4ed8", "4. Capa Backend (Docker)"),
        (1202,36, 162, 326, "#fefce8", "#a16207", "5. Capa Frontend"),
    ]
    for x, y, w, h, fl, st, title in zones:
        p.append(f'<text x="{x + w/2}" y="{y - 10}" text-anchor="middle" class="ztitle" fill="{st}">{title}</text>')
        p.append(box(x, y, w, h, fl, st, rx=12, sw=1.8, dash="6,4"))

    # Zone 1: Field
    f_items = [
        (30, 56,  190, 58, "Piranómetro SP Lite2", "Irradiancia G_POA (µV)"),
        (30, 128, 190, 58, "2× PT100 + GTP-SG", "T_mod y T_amb (0...4 V)"),
        (30, 200, 190, 54, "Sensor Auxiliar / UV", "Señal 0–3,3 V (PA0)"),
        (30, 268, 190, 74, "Inversor Huawei", "SUN2000-L1 (RS-485)"),
    ]
    for x, y, w, h, t1, t2 in f_items:
        p.append(box(x, y, w, h, "#ffedd5", "#c2410c", rx=8, sw=1.8))
        p.append(f'<text x="{x+w/2}" y="{y+h/2-4}" text-anchor="middle" class="btitle" font-size="13.5">{t1}</text>')
        p.append(f'<text x="{x+w/2}" y="{y+h/2+14}" text-anchor="middle" class="sm">{t2}</text>')

    # Zone 2: Edge
    p.append(box(272, 62, 164, 114, "#ccfbf1", "#0f766e", rx=8, sw=1.8))
    p.append('<text x="354" y="96" text-anchor="middle" class="btitle" font-size="14">Conversor ADS1115</text>')
    p.append('<text x="354" y="116" text-anchor="middle" class="sm">16 bits · I2C (0x48)</text>')
    p.append('<text x="354" y="136" text-anchor="middle" class="sm">Divisor SMD 3,3k/10k</text>')
    p.append('<text x="354" y="156" text-anchor="middle" class="sm">en AIN2 / AIN3</text>')

    p.append(box(272, 268, 164, 74, "#ccfbf1", "#0f766e", rx=8, sw=1.8))
    p.append('<text x="354" y="298" text-anchor="middle" class="btitle" font-size="14">Transceptor MAX3485</text>')
    p.append('<text x="354" y="318" text-anchor="middle" class="sm">RS-485 3,3 V + TVS</text>')

    # NUCLEO-L432KC center-right of Zone 2
    p.append(box(470, 94, 178, 146, "#dbeafe", "#1d4ed8", rx=10, sw=2.2))
    p.append('<text x="559" y="130" text-anchor="middle" class="btitle" font-size="14.5" fill="#1e3a8a">NUCLEO-L432KC</text>')
    p.append('<text x="559" y="150" text-anchor="middle" class="smb" fill="#1d4ed8">STM32L432KCU6</text>')
    p.append('<text x="559" y="170" text-anchor="middle" class="sm">Cortex-M4F · 80 MHz</text>')
    p.append('<text x="559" y="189" text-anchor="middle" class="sm">FreeRTOS · RTC LSE</text>')
    p.append('<text x="559" y="208" text-anchor="middle" class="sm">IWDG · SRAM2 · PVD</text>')
    p.append('<text x="559" y="226" text-anchor="middle" class="sm">TRACO TMP 15512C + LDO</text>')

    # microSD below NUCLEO
    p.append(box(470, 268, 178, 74, "#e0f2fe", "#0369a1", rx=8, sw=1.8))
    p.append('<text x="559" y="298" text-anchor="middle" class="btitle" font-size="14">microSD SPI (FatFs)</text>')
    p.append('<text x="559" y="318" text-anchor="middle" class="sm">Respaldo Offline + CSV</text>')

    # Zone 3: Transport
    p.append(box(700, 96, 196, 86, "#f3e8ff", "#7e22ce", rx=8, sw=1.8))
    p.append('<text x="798" y="128" text-anchor="middle" class="btitle" font-size="14">Módulo USR-ES1</text>')
    p.append('<text x="798" y="148" text-anchor="middle" class="sm">WIZnet W5500 (TCP/IP)</text>')
    p.append('<text x="798" y="166" text-anchor="middle" class="sm">Servidor Modbus TCP :502</text>')

    p.append(box(700, 232, 196, 86, "#f3e8ff", "#7e22ce", rx=8, sw=1.8))
    p.append('<text x="798" y="266" text-anchor="middle" class="btitle" font-size="14">Red LAN Ethernet</text>')
    p.append('<text x="798" y="286" text-anchor="middle" class="sm">IEEE 802.3 (10/100)</text>')
    p.append('<text x="798" y="304" text-anchor="middle" class="sm">Switch Industrial / NTP</text>')

    # Zone 4: Backend
    p.append(box(954, 72, 208, 76, "#dbeafe", "#1d4ed8", rx=8, sw=1.8))
    p.append('<text x="1058" y="102" text-anchor="middle" class="btitle" font-size="14">Zabbix Agent 2</text>')
    p.append('<text x="1058" y="122" text-anchor="middle" class="sm">Plugin modbus.get (TCP)</text>')

    p.append(box(954, 174, 208, 76, "#dbeafe", "#1d4ed8", rx=8, sw=1.8))
    p.append('<text x="1058" y="204" text-anchor="middle" class="btitle" font-size="14">Zabbix Server 6.4</text>')
    p.append('<text x="1058" y="224" text-anchor="middle" class="sm">Triggers FCAPS · Web UI</text>')

    p.append(box(954, 274, 208, 68, "#e0e7ff", "#3730a3", rx=8, sw=1.8))
    p.append('<text x="1058" y="302" text-anchor="middle" class="btitle" font-size="13.5">PostgreSQL 15 + Writer</text>')
    p.append('<text x="1058" y="321" text-anchor="middle" class="sm">Persistencia On-Premise</text>')

    # Zone 5: Frontend
    p.append(box(1218, 134, 130, 124, "#fef9c3", "#a16207", rx=10, sw=2.0))
    p.append('<text x="1283" y="178" text-anchor="middle" class="btitle" font-size="15">Grafana</text>')
    p.append('<text x="1283" y="199" text-anchor="middle" class="sm">Dashboards FV</text>')
    p.append('<text x="1283" y="218" text-anchor="middle" class="sm">Cálculo PR</text>')
    p.append('<text x="1283" y="236" text-anchor="middle" class="sm">IEC 61724-1</text>')

    # Connections
    p.append('<line x1="220" y1="85" x2="270" y2="95" stroke="#c2410c" stroke-width="2" marker-end="url(#arr-orange)"/>')
    p.append('<line x1="220" y1="154" x2="270" y2="145" stroke="#c2410c" stroke-width="2" marker-end="url(#arr-orange)"/>')
    p.append('<path d="M 220 227 L 452 227 L 452 204 L 468 204" fill="none" stroke="#c2410c" stroke-width="1.8" marker-end="url(#arr-orange)"/>')
    p.append(badge(354, 227, 68, 20, "ADC1 (PA0)", "#fff7ed", "#c2410c", "#9a3412", 10.5))

    p.append('<line x1="220" y1="305" x2="270" y2="305" stroke="#c2410c" stroke-width="2" marker-start="url(#arr-orange)" marker-end="url(#arr-orange)"/>')
    p.append(badge(245, 290, 48, 18, "RS-485", "#fff7ed", "#c2410c", "#9a3412", 9.8))

    p.append('<path d="M 436 119 L 468 135" fill="none" stroke="#0f766e" stroke-width="2" marker-start="url(#arr-teal)" marker-end="url(#arr-teal)"/>')
    p.append(badge(452, 108, 38, 18, "I2C1", "#f0fdfa", "#0f766e", "#115e59", 10.2))

    p.append('<path d="M 436 305 L 458 305 L 458 182 L 468 182" fill="none" stroke="#0f766e" stroke-width="2" marker-start="url(#arr-teal)" marker-end="url(#arr-teal)"/>')
    p.append(badge(446, 260, 56, 18, "USART1", "#f0fdfa", "#0f766e", "#115e59", 10.0))

    p.append('<line x1="559" y1="242" x2="559" y2="266" stroke="#0369a1" stroke-width="2" marker-start="url(#arr-blue)" marker-end="url(#arr-blue)"/>')
    p.append(badge(598, 254, 62, 18, "SPI1 (SD)", "#e0f2fe", "#0369a1", "#0c4a6e", 9.8))

    p.append('<line x1="648" y1="140" x2="698" y2="140" stroke="#7e22ce" stroke-width="2.2" marker-start="url(#arr-purple)" marker-end="url(#arr-purple)"/>')
    p.append(badge(673, 122, 40, 18, "SPI1", "#faf5ff", "#7e22ce", "#581c87", 10.2))

    p.append('<line x1="798" y1="184" x2="798" y2="230" stroke="#7e22ce" stroke-width="2.2" marker-start="url(#arr-purple)" marker-end="url(#arr-purple)"/>')
    p.append(badge(798, 207, 62, 20, "TCP/IP", "#faf5ff", "#7e22ce", "#581c87", 10.5))

    p.append('<path d="M 896 275 L 924 275 L 924 110 L 952 110" fill="none" stroke="#1d4ed8" stroke-width="2.2" marker-start="url(#arr-blue)" marker-end="url(#arr-blue)"/>')
    p.append(badge(924, 192, 68, 20, "Modbus TCP", "#eff6ff", "#1d4ed8", "#1e3a8a", 9.5))

    p.append('<line x1="1058" y1="150" x2="1058" y2="172" stroke="#1d4ed8" stroke-width="2" marker-end="url(#arr-blue)"/>')
    p.append('<line x1="1058" y1="252" x2="1058" y2="272" stroke="#3730a3" stroke-width="2" marker-start="url(#arr-blue)" marker-end="url(#arr-blue)"/>')

    p.append('<line x1="1162" y1="205" x2="1216" y2="205" stroke="#a16207" stroke-width="2.2" marker-start="url(#arr-orange)" marker-end="url(#arr-orange)"/>')
    p.append(badge(1189, 184, 72, 20, "JSON-RPC", "#fefce8", "#a16207", "#713f12", 10.0))

    p.append('</svg>')
    return "\n".join(p), W, H


def svg_fig22():
    """Figura 22: Diagrama de Conexiones del Microcontrolador NUCLEO-L432KC (Pinout exacto compilado en firmware)."""
    W, H = 980, 740
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', COMMON_DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']

    # Left MCU block: NUCLEO-L432KC
    p.append(box(24, 24, 276, 692, "#eff6ff", "#1d4ed8", rx=14, sw=2.6))
    p.append('<text x="162" y="290" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="bold" fill="#0f172a">NUCLEO-L432KC</text>')
    p.append('<text x="162" y="318" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="bold" fill="#1d4ed8">STM32L432KCU6</text>')
    p.append('<text x="162" y="344" text-anchor="middle" class="bsub">(UFQFPN32 · Cortex-M4F · 80 MHz)</text>')
    p.append('<text x="162" y="370" text-anchor="middle" class="sm">256 KB Flash · 64 KB SRAM</text>')
    p.append(box(44, 596, 236, 98, "#ffffff", "#93c5fd", rx=8, sw=1.4, dash="4,3"))
    p.append('<text x="162" y="618" text-anchor="middle" class="smb" fill="#b91c1c">Pines sin conexión (NC obligatorio):</text>')
    p.append('<text x="162" y="638" text-anchor="middle" class="sm">PA5 / PA6 (SB18 / SB16 → PB6 / PB7)</text>')
    p.append('<text x="162" y="656" text-anchor="middle" class="sm">PC14 / PC15 (Cristal LSE 32,768 kHz)</text>')
    p.append('<text x="162" y="674" text-anchor="middle" class="sm">+3V3 CN4-14 (aislado del LDO externo)</text>')

    # Helper to draw bus zone on right
    def bus_zone(y, h, title, fill, stroke, bg):
        p.append(box(318, y, 638, h, bg, stroke, rx=10, sw=1.5, dash="5,4"))
        p.append(badge(456, y + 18, 178, 24, title, fill, stroke, "#0f172a", 12))

    # 1. I2C1 (Y=24..148)
    bus_zone(24, 122, "I2C1 (Pull-ups en módulos)", "#ffedd5", "#c2410c", "#fff7ed")
    p.append(box(616, 40, 322, 92, "#ffedd5", "#c2410c", rx=10, sw=2.0))
    p.append('<text x="777" y="74" text-anchor="middle" class="btitle">ADS1115 (ADC 16 bits, 0x48)</text>')
    p.append('<text x="777" y="96" text-anchor="middle" class="bsub">SP Lite2 (AIN0/1) · 2× GTP-SG (AIN2/3)</text>')
    p.append('<text x="777" y="116" text-anchor="middle" class="sm">+ Provisión HW J_OLED (SSD1306, 0x3C)</text>')

    for y, lbl, bi in [(74, "PA9 (D1 · SCL)", False), (112, "PA10 (D0 · SDA)", True)]:
        ms = ' marker-start="url(#arr-orange)"' if bi else ''
        p.append(f'<line x1="300" y1="{y}" x2="612" y2="{y}" stroke="#c2410c" stroke-width="2.2"{ms} marker-end="url(#arr-orange)"/>')
        p.append(badge(456, y, 146, 22, lbl, "#ffffff", "#c2410c", "#0f172a", 11.5))

    # 2. SPI1 Shared (Y=162..394)
    bus_zone(162, 232, "SPI1 Compartido (xSPIMutex)", "#ccfbf1", "#0f766e", "#f0fdfa")
    p.append(box(616, 186, 322, 108, "#ccfbf1", "#0f766e", rx=10, sw=2.0))
    p.append('<text x="777" y="220" text-anchor="middle" class="btitle">USR-ES1 (WIZnet W5500)</text>')
    p.append('<text x="777" y="242" text-anchor="middle" class="bsub">Ethernet 10/100 · TCP/IP HW</text>')
    p.append('<text x="777" y="264" text-anchor="middle" class="sm">J1-3..5 (MOSI/SCK/CS) · J2-5..6 (RST/MISO)</text>')

    p.append(box(616, 310, 322, 70, "#e0f2fe", "#0369a1", rx=10, sw=2.0))
    p.append('<text x="777" y="340" text-anchor="middle" class="btitle">Lector microSD SPI (3,3 V)</text>')
    p.append('<text x="777" y="362" text-anchor="middle" class="bsub">FatFs R0.15a · Respaldo Offline</text>')

    spi_lines = [
        (206, "PA1 (A1 · SCK)", "out", 206),
        (236, "PB5 (D11 · MOSI)", "out", 236),
        (266, "PB4 (D12 · MISO)", "in", 266),
        (296, "PA4 (A3 · W5500_CS)", "out", 274),
        (326, "PB1 (D6 · W5500_RST)", "out", 284),
        (358, "PB0 (D3 · SD_CS)", "out", 358),
    ]
    for y, lbl, dr, ty in spi_lines:
        col = "#0369a1" if "SD_CS" in lbl else "#0f766e"
        mk = "arr-blue" if "SD_CS" in lbl else "arr-teal"
        if dr == "out":
            if ty == y:
                p.append(f'<line x1="300" y1="{y}" x2="612" y2="{y}" stroke="{col}" stroke-width="2.1" marker-end="url(#{mk})"/>')
            else:
                p.append(f'<path d="M 300 {y} L 575 {y} L 598 {ty} L 612 {ty}" fill="none" stroke="{col}" stroke-width="2.1" marker-end="url(#{mk})"/>')
        else:
            p.append(f'<line x1="304" y1="{y}" x2="616" y2="{y}" stroke="{col}" stroke-width="2.1" marker-start="url(#{mk})"/>')
        p.append(badge(445, y, 162, 21, lbl, "#ffffff", col, "#0f172a", 11.2))
    # Shared bus drop to microSD (SCK/MOSI/MISO branch)
    p.append('<line x1="566" y1="206" x2="566" y2="334" stroke="#0f766e" stroke-width="1.6" stroke-dasharray="3,2"/>')
    p.append('<line x1="566" y1="334" x2="612" y2="334" stroke="#0f766e" stroke-width="1.8" marker-end="url(#arr-teal)"/>')
    p.append('<circle cx="566" cy="206" r="3" fill="#0f766e"/><circle cx="566" cy="236" r="3" fill="#0f766e"/><circle cx="566" cy="266" r="3" fill="#0f766e"/>')

    # 3. USART1 RS-485 (Y=408..540)
    bus_zone(408, 132, "USART1 + Control RS-485", "#f3e8ff", "#7e22ce", "#faf5ff")
    p.append(box(616, 426, 322, 100, "#f3e8ff", "#7e22ce", rx=10, sw=2.0))
    p.append('<text x="777" y="460" text-anchor="middle" class="btitle">Módulo MAX3485 (3,3 V)</text>')
    p.append('<text x="777" y="482" text-anchor="middle" class="bsub">Bus Modbus RTU (9600 8N1)</text>')
    p.append('<text x="777" y="504" text-anchor="middle" class="sm">Enlace Huawei SUN2000-L1 + TVS</text>')

    for y, lbl, dr in [(450, "PB6 (D5 · TX → DI)", "out"), (484, "PB7 (D4 · RX ← RO)", "in"), (516, "PA8 (D9 · DE / /RE)", "out")]:
        if dr == "out":
            p.append(f'<line x1="300" y1="{y}" x2="612" y2="{y}" stroke="#7e22ce" stroke-width="2.2" marker-end="url(#arr-purple)"/>')
        else:
            p.append(f'<line x1="304" y1="{y}" x2="616" y2="{y}" stroke="#7e22ce" stroke-width="2.2" marker-start="url(#arr-purple)"/>')
        p.append(badge(456, y, 158, 22, lbl, "#ffffff", "#7e22ce", "#0f172a", 11.2))

    # 4. ADC1, Expansion GPIO & ST-LINK VCP (Y=554..716)
    bus_zone(554, 162, "ADC1 · Expansión · VCP", "#dcfce7", "#15803d", "#f0fdf4")
    p.append(box(616, 574, 322, 42, "#dcfce7", "#15803d", rx=8, sw=1.8))
    p.append('<text x="777" y="600" text-anchor="middle" class="smb">Bornera J_UV (Entrada Auxiliar 0–3,3 V)</text>')

    p.append(box(616, 624, 322, 40, "#dcfce7", "#15803d", rx=8, sw=1.8))
    p.append('<text x="777" y="649" text-anchor="middle" class="smb">Header J_EXP_GPIO (Reserva + 3V3/5V/GND)</text>')

    p.append(box(616, 672, 322, 34, "#f1f5f9", "#475569", rx=8, sw=1.6))
    p.append('<text x="777" y="694" text-anchor="middle" class="sm">ST-LINK USB Virtual COM (115200 8N1)</text>')

    p.append('<line x1="304" y1="595" x2="616" y2="595" stroke="#15803d" stroke-width="2.1" marker-start="url(#arr-green)"/>')
    p.append(badge(456, 595, 166, 21, "PA0 (A0 · ADC1_IN5)", "#ffffff", "#15803d", "#0f172a", 11.0))

    p.append('<line x1="304" y1="644" x2="612" y2="644" stroke="#15803d" stroke-width="2.1" marker-start="url(#arr-green)" marker-end="url(#arr-green)"/>')
    p.append(badge(456, 644, 178, 21, "PA3, PA7 (ADC) · PA11, PA12", "#ffffff", "#15803d", "#0f172a", 10.6))

    p.append('<line x1="304" y1="689" x2="612" y2="689" stroke="#475569" stroke-width="1.9" marker-start="url(#arr-slate)" marker-end="url(#arr-slate)"/>')
    p.append(badge(456, 689, 166, 21, "PA2 / PA15 (USART2 VCP)", "#ffffff", "#475569", "#0f172a", 10.8))

    p.append('</svg>')
    return "\n".join(p), W, H


def svg_fig23():
    """Figura 23: Arquitectura de Reloj (MSI+PLL+LSE 80 MHz) y Alimentación Industrial (TRACO TMP 15512C + AMS1117-3.3)."""
    W, H = 1160, 620
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', COMMON_DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']

    # TOP SECTION: Industrial Power Supply Tree
    p.append('<text x="24" y="28" class="ztitle" fill="#c2410c">Sección 1: Alimentación Industrial (TRACO POWER TMP 15512C + Regulador Dedicado +3,3 V)</text>')
    p.append(box(20, 38, 1120, 276, "#fff7ed", "#c2410c", rx=12, sw=1.8, dash="6,4"))

    # TRACO TMP 15512C
    p.append(box(42, 68, 224, 220, "#ffe4e6", "#be123c", rx=10, sw=2.2))
    p.append('<text x="154" y="102" text-anchor="middle" class="btitle" fill="#881337">TRACO POWER</text>')
    p.append('<text x="154" y="124" text-anchor="middle" class="btitle" fill="#be123c">TMP 15512C</text>')
    p.append('<text x="154" y="148" text-anchor="middle" class="sm">85–264 VAC · 15 W · Clase II</text>')
    p.append('<text x="154" y="172" text-anchor="middle" class="smb">Salidas DC (J_PWR_IN):</text>')
    p.append('<text x="154" y="194" text-anchor="middle" class="pin">+5,0 V / 2000 mA</text>')
    p.append('<text x="154" y="214" text-anchor="middle" class="pin">+12,0 V / 200 mA</text>')
    p.append('<text x="154" y="234" text-anchor="middle" class="pin">-12,0 V / 200 mA</text>')
    p.append('<text x="154" y="258" text-anchor="middle" class="sm">GND_5 y GND_12 unidos</text>')
    p.append('<text x="154" y="274" text-anchor="middle" class="sm">en punto estrella</text>')

    # Hold-up C1
    p.append(box(314, 68, 160, 74, "#ffffff", "#c2410c", rx=8, sw=1.8))
    p.append('<text x="394" y="98" text-anchor="middle" class="btitle" font-size="14">Filtro Bulk C1</text>')
    p.append('<text x="394" y="118" text-anchor="middle" class="sm">470 µF / 16 V (THT)</text>')
    p.append('<text x="394" y="134" text-anchor="middle" class="sm">Reserva hold-up PVD</text>')

    # Branch A: Schottky SS14 + J_5V_MCU -> NUCLEO CN4-4
    p.append(box(524, 58, 250, 76, "#fef3c7", "#b45309", rx=8, sw=1.8))
    p.append('<text x="649" y="84" text-anchor="middle" class="btitle" font-size="13.5">Aislamiento USB ST-LINK</text>')
    p.append('<text x="649" y="104" text-anchor="middle" class="sm">D1: Schottky SS14 (SMA B.Cu)</text>')
    p.append('<text x="649" y="122" text-anchor="middle" class="sm">+ Jumper J_5V_MCU</text>')

    p.append(box(828, 56, 290, 82, "#dbeafe", "#1d4ed8", rx=10, sw=2.2))
    p.append('<text x="973" y="84" text-anchor="middle" class="btitle" fill="#1e3a8a">NUCLEO-L432KC</text>')
    p.append('<text x="973" y="104" text-anchor="middle" class="smb">Entrada +5V (Pin CN4-4)</text>')
    p.append('<text x="973" y="124" text-anchor="middle" class="sm" fill="#b91c1c">Pin +3V3 (CN4-14) desconectado (NC)</text>')

    # Branch B: LDO AMS1117-3.3 -> +3.3V peripherals
    p.append(box(524, 152, 250, 82, "#ccfbf1", "#0f766e", rx=8, sw=2.0))
    p.append('<text x="649" y="178" text-anchor="middle" class="btitle" font-size="13.5">LDO U1: AMS1117-3.3</text>')
    p.append('<text x="649" y="198" text-anchor="middle" class="sm">SOT-223 (B.Cu) · 1 A · TAB ampliado</text>')
    p.append('<text x="649" y="218" text-anchor="middle" class="sm">C4=100 µF + C5=100 nF + LED2 (470 Ω)</text>')

    p.append(box(828, 152, 290, 82, "#f0fdfa", "#0f766e", rx=10, sw=1.8))
    p.append('<text x="973" y="178" text-anchor="middle" class="btitle" font-size="14">Riel +3,3 V Dedicado</text>')
    p.append('<text x="973" y="198" text-anchor="middle" class="sm">USR-ES1 (W5500, C11=100 µF)</text>')
    p.append('<text x="973" y="218" text-anchor="middle" class="sm">microSD · ADS1115 · MAX3485 · J_OLED</text>')

    # Branch C: +-12V -> GTP-SG & J_EXP_PWR
    p.append(box(524, 248, 594, 52, "#f1f5f9", "#475569", rx=8, sw=1.6))
    p.append('<text x="821" y="272" text-anchor="middle" class="smb">Rieles ±12 V Directos: +12 V → 2× Transmisores Greisinger GTP-SG (J_TMOD / J_TAMB)</text>')
    p.append('<text x="821" y="290" text-anchor="middle" class="sm">+12 V / GND / −12 V → Bornera de expansión bipolar J_EXP_PWR</text>')

    # Power arrows
    p.append('<line x1="266" y1="105" x2="310" y2="105" stroke="#c2410c" stroke-width="2.4" marker-end="url(#arr-orange)"/>')
    p.append(badge(288, 88, 36, 18, "+5V", "#fff7ed", "#c2410c", "#9a3412", 10.5))
    p.append('<line x1="474" y1="96" x2="520" y2="96" stroke="#b45309" stroke-width="2.2" marker-end="url(#arr-orange)"/>')
    p.append('<path d="M 474 118 L 498 118 L 498 193 L 520 193" fill="none" stroke="#0f766e" stroke-width="2.2" marker-end="url(#arr-teal)"/>')
    p.append('<line x1="774" y1="96" x2="824" y2="96" stroke="#1d4ed8" stroke-width="2.2" marker-end="url(#arr-blue)"/>')
    p.append('<line x1="774" y1="193" x2="824" y2="193" stroke="#0f766e" stroke-width="2.4" marker-end="url(#arr-teal)"/>')
    p.append(badge(800, 176, 42, 18, "+3,3V", "#f0fdfa", "#0f766e", "#115e59", 10.0))
    p.append('<path d="M 266 274 L 520 274" fill="none" stroke="#475569" stroke-width="2.2" marker-end="url(#arr-slate)"/>')
    p.append(badge(394, 274, 62, 20, "±12 V", "#ffffff", "#475569", "#0f172a", 11))

    # BOTTOM SECTION: Clock Tree & Hardware Protection (STM32L432KC)
    p.append('<text x="24" y="346" class="ztitle" fill="#0f766e">Sección 2: Árbol de Reloj a 80 MHz (MSI + PLL + LSE) y Supervisión de Tensión en STM32L432KC</text>')
    p.append(box(20, 356, 1120, 244, "#f0fdfa", "#0f766e", rx=12, sw=1.8, dash="6,4"))

    # LSE 32.768 kHz
    p.append(box(42, 384, 224, 96, "#ffffff", "#0f766e", rx=10, sw=2.0))
    p.append('<text x="154" y="414" text-anchor="middle" class="btitle" font-size="14">Cristal LSE (NUCLEO)</text>')
    p.append('<text x="154" y="436" text-anchor="middle" class="pin">32,768 kHz (PC14 / PC15)</text>')
    p.append('<text x="154" y="458" text-anchor="middle" class="sm">Integrado en placa NUCLEO</text>')

    # LSI backup
    p.append(box(42, 502, 224, 72, "#f8fafc", "#64748b", rx=8, sw=1.6, dash="4,3"))
    p.append('<text x="154" y="530" text-anchor="middle" class="smb">Oscilador Interno LSI (32 kHz)</text>')
    p.append('<text x="154" y="552" text-anchor="middle" class="sm">Reloj IWDG + respaldo RTC</text>')

    # MSI + MSIPLLEN
    p.append(box(318, 384, 220, 96, "#dbeafe", "#1d4ed8", rx=10, sw=2.0))
    p.append('<text x="428" y="414" text-anchor="middle" class="btitle" font-size="14">Oscilador MSI Interno</text>')
    p.append('<text x="428" y="436" text-anchor="middle" class="pin">4,000 MHz (Sin HSE)</text>')
    p.append('<text x="428" y="458" text-anchor="middle" class="sm">Autocalibración MSIPLLEN</text>')

    # PLL
    p.append(box(588, 384, 224, 96, "#dbeafe", "#1d4ed8", rx=10, sw=2.0))
    p.append('<text x="700" y="414" text-anchor="middle" class="btitle" font-size="14">PLL Principal</text>')
    p.append('<text x="700" y="436" text-anchor="middle" class="pin">M = /1 · N = ×40 · R = /2</text>')
    p.append('<text x="700" y="458" text-anchor="middle" class="sm">4 MHz × 40 / 2 = 80 MHz</text>')

    # SYSCLK
    p.append(box(862, 384, 256, 96, "#1e3a8a", "#1e3a8a", rx=10, sw=2.0))
    p.append('<text x="990" y="414" text-anchor="middle" font-family="Segoe UI, Arial" font-size="16" font-weight="bold" fill="#ffffff">SYSCLK = 80 MHz</text>')
    p.append('<text x="990" y="438" text-anchor="middle" font-family="Segoe UI, Arial" font-size="12.5" fill="#dbeafe">HCLK / APB1 / APB2 = 80 MHz</text>')
    p.append('<text x="990" y="458" text-anchor="middle" font-family="Segoe UI, Arial" font-size="12" fill="#93c5fd">Flash Latency = 4 Wait States</text>')

    # RTC & PVD/BOR boxes
    p.append(box(318, 502, 384, 72, "#ffffff", "#0f766e", rx=8, sw=1.8))
    p.append('<text x="510" y="530" text-anchor="middle" class="btitle" font-size="13.5">RTC Nativo + Sincronización SNTP</text>')
    p.append('<text x="510" y="552" text-anchor="middle" class="sm">Base de tiempo UTC−4 (Bolivia) · respaldo automático a LSI</text>')

    p.append(box(728, 502, 390, 72, "#fef2f2", "#b91c1c", rx=8, sw=1.8))
    p.append('<text x="923" y="530" text-anchor="middle" class="btitle" font-size="13.5" fill="#991b1b">Protección de Tensión en 2 Niveles</text>')
    p.append('<text x="923" y="552" text-anchor="middle" class="sm">PVD (~2,9 V: pausa microSD) + BOR Nivel 4 (~2,8 V: reset limpio)</text>')

    # Clock arrows
    p.append('<line x1="266" y1="432" x2="314" y2="432" stroke="#0f766e" stroke-width="2.2" marker-end="url(#arr-teal)"/>')
    p.append('<path d="M 266 456 L 292 456 L 292 526 L 314 526" fill="none" stroke="#0f766e" stroke-width="2.0" marker-end="url(#arr-teal)"/>')
    p.append('<line x1="266" y1="546" x2="314" y2="546" stroke="#64748b" stroke-width="1.8" stroke-dasharray="4,2" marker-end="url(#arr-slate)"/>')
    p.append('<line x1="538" y1="432" x2="584" y2="432" stroke="#1d4ed8" stroke-width="2.4" marker-end="url(#arr-blue)"/>')
    p.append('<line x1="812" y1="432" x2="858" y2="432" stroke="#1d4ed8" stroke-width="2.4" marker-end="url(#arr-blue)"/>')

    p.append('</svg>')
    return "\n".join(p), W, H


def svg_fig24():
    """Figura 24: Conexión Diferencial del Piranómetro SP Lite2, Divisores GTP-SG y ADS1115 hacia NUCLEO-L432KC."""
    W, H = 1280, 480
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', COMMON_DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']

    zones = [
        (16,  34, 260, 424, "#fff7ed", "#c2410c", "1. Sensores de Campo"),
        (294, 34, 412, 424, "#f0fdfa", "#0f766e", "2. Acondicionamiento y ADC 16 bits"),
        (724, 34, 248, 424, "#faf5ff", "#7e22ce", "3. Bus I2C1 (3,3 V)"),
        (990, 34, 274, 424, "#eff6ff", "#1d4ed8", "4. Microcontrolador"),
    ]
    for x, y, w, h, fl, st, title in zones:
        p.append(f'<text x="{x + w/2}" y="{y - 10}" text-anchor="middle" class="ztitle" fill="{st}">{title}</text>')
        p.append(box(x, y, w, h, fl, st, rx=12, sw=1.8, dash="6,4"))

    # Sensor 1: SP Lite2
    p.append(box(34, 62, 224, 152, "#ffedd5", "#c2410c", rx=10, sw=2.0))
    p.append('<text x="146" y="106" text-anchor="middle" class="btitle">Piranómetro</text>')
    p.append('<text x="146" y="128" text-anchor="middle" class="btitle" fill="#9a3412">SP Lite2</text>')
    p.append('<text x="146" y="152" text-anchor="middle" class="sm">(Kipp &amp; Zonen)</text>')
    p.append('<text x="146" y="174" text-anchor="middle" class="sm">Bornera J_PIRA (5,08 mm)</text>')
    p.append('<text x="146" y="194" text-anchor="middle" class="sm">Sensib. ~60–100 µV/(W/m²)</text>')

    # Sensor 2: 2x GTP-SG
    p.append(box(34, 250, 224, 184, "#ffedd5", "#c2410c", rx=10, sw=2.0))
    p.append('<text x="146" y="294" text-anchor="middle" class="btitle">2× Transmisores</text>')
    p.append('<text x="146" y="316" text-anchor="middle" class="btitle" fill="#9a3412">Greisinger GTP-SG</text>')
    p.append('<text x="146" y="340" text-anchor="middle" class="sm">Pt100 3 hilos (−50...+150 °C)</text>')
    p.append('<text x="146" y="362" text-anchor="middle" class="smb">Salida: 0...4,00 V (S+)</text>')
    p.append('<text x="146" y="384" text-anchor="middle" class="sm">J_TMOD y J_TAMB (+12 V)</text>')
    p.append('<text x="146" y="408" text-anchor="middle" class="sm">Bornes: −Uv | S+ | +Uv</text>')

    # Conditioning blocks inside Zone 2 left
    p.append(box(312, 124, 148, 62, "#ffffff", "#0f766e", rx=8, sw=1.6))
    p.append('<text x="386" y="148" text-anchor="middle" class="smb">Filtro RF C14</text>')
    p.append('<text x="386" y="166" text-anchor="middle" class="sm">100 nF (1206 B.Cu)</text>')
    p.append('<text x="386" y="180" text-anchor="middle" class="sm">SP− unido a GND</text>')

    p.append(box(312, 276, 148, 128, "#ffffff", "#0f766e", rx=8, sw=1.6))
    p.append('<text x="386" y="302" text-anchor="middle" class="smb">Divisores SMD 1 %</text>')
    p.append('<text x="386" y="322" text-anchor="middle" class="pin">R_ser = 3,3 kΩ</text>')
    p.append('<text x="386" y="340" text-anchor="middle" class="pin">R_gnd = 10 kΩ</text>')
    p.append('<text x="386" y="362" text-anchor="middle" class="sm">G = 0,75188</text>')
    p.append('<text x="386" y="382" text-anchor="middle" class="smb" fill="#15803d">0...3,0075 V</text>')
    p.append('<text x="386" y="396" text-anchor="middle" class="sm">(4,6 V falla → 3,46 V)</text>')

    # ADS1115 block inside Zone 2 right
    p.append(box(496, 86, 194, 336, "#ccfbf1", "#0f766e", rx=10, sw=2.2))
    p.append('<text x="593" y="210" text-anchor="middle" font-family="Segoe UI, Arial" font-size="18" font-weight="bold" fill="#0f172a">ADS1115</text>')
    p.append('<text x="593" y="232" text-anchor="middle" class="bsub">Módulo ADC ΔΣ 16 bits</text>')
    p.append('<text x="593" y="254" text-anchor="middle" class="pin">Dir. I2C: 0x48</text>')
    p.append('<text x="593" y="276" text-anchor="middle" class="sm">PGA ±0,256 V (G_POA)</text>')
    p.append('<text x="593" y="294" text-anchor="middle" class="sm">PGA ±4,096 V (Temp.)</text>')
    p.append('<text x="593" y="376" text-anchor="middle" class="smb" fill="#0f766e">Pull-ups I2C integradas</text>')
    p.append('<text x="593" y="392" text-anchor="middle" class="sm">(4,7 kΩ / 10 kΩ a VDD)</text>')
    p.append('<text x="593" y="106" text-anchor="middle" class="pin" fill="#b91c1c">VDD (+3,3 V)</text>')
    p.append('<text x="593" y="414" text-anchor="middle" class="pin">ADDR → GND</text>')
    # Left pins of ADS1115
    for py, plbl in [(136, "AIN1"), (168, "AIN0"), (316, "AIN2"), (358, "AIN3")]:
        p.append(f'<text x="504" y="{py+4}" class="pin" font-size="11.5">{plbl}</text>')
    # Right pins of ADS1115
    p.append('<text x="682" y="200" text-anchor="end" class="pin" font-size="11.5">SCL</text>')
    p.append('<text x="682" y="274" text-anchor="end" class="pin" font-size="11.5">SDA</text>')

    # Wiring Zone 1 -> Zone 2
    p.append('<path d="M 258 100 L 478 100 L 478 132 L 496 132" fill="none" stroke="#dc2626" stroke-width="2.2"/>')
    p.append(badge(386, 98, 178, 20, "SP+ (Rojo) → AIN1 (POL=−1)", "#ffffff", "#dc2626", "#b91c1c", 10.5))
    p.append('<line x1="258" y1="156" x2="312" y2="156" stroke="#1d4ed8" stroke-width="2.2"/>')
    p.append('<line x1="460" y1="164" x2="496" y2="164" stroke="#1d4ed8" stroke-width="2.2"/>')
    p.append(badge(285, 146, 36, 17, "SP−", "#ffffff", "#1d4ed8", "#1d4ed8", 10.0))
    p.append('<line x1="258" y1="202" x2="386" y2="202" stroke="#64748b" stroke-width="1.8" stroke-dasharray="5,3"/>')
    p.append(badge(386, 218, 134, 18, "Malla (Shield) → GND", "#ffffff", "#94a3b8", "#334155", 10.2))

    p.append('<line x1="258" y1="312" x2="312" y2="312" stroke="#ea580c" stroke-width="2.2"/>')
    p.append('<line x1="460" y1="312" x2="496" y2="312" stroke="#ea580c" stroke-width="2.2"/>')
    p.append('<line x1="258" y1="354" x2="312" y2="354" stroke="#ea580c" stroke-width="2.2"/>')
    p.append('<line x1="460" y1="354" x2="496" y2="354" stroke="#ea580c" stroke-width="2.2"/>')
    p.append(badge(285, 298, 46, 17, "T_mod", "#ffffff", "#ea580c", "#9a3412", 9.8))
    p.append(badge(285, 340, 46, 17, "T_amb", "#ffffff", "#ea580c", "#9a3412", 9.8))

    # Zone 3: Direct I2C1 bus (pull-ups already integrated in ADS1115 & OLED modules!) + J_OLED provision
    p.append(box(740, 74, 216, 78, "#ffffff", "#7e22ce", rx=8, sw=1.5, dash="4,3"))
    p.append('<text x="848" y="100" text-anchor="middle" class="smb" fill="#581c87">Sin pull-ups externas en PCB</text>')
    p.append('<text x="848" y="119" text-anchor="middle" class="sm">Pull-ups integradas en módulos</text>')
    p.append('<text x="848" y="137" text-anchor="middle" class="sm">ADS1115 y OLED (R_eq ≈ 2,4–5 kΩ)</text>')

    # J_OLED hardware provision box
    p.append(box(740, 326, 216, 102, "#f3e8ff", "#7e22ce", rx=8, sw=1.6, dash="4,3"))
    p.append('<text x="848" y="352" text-anchor="middle" class="smb">Provisión HW: J_OLED (0x3C)</text>')
    p.append('<text x="848" y="372" text-anchor="middle" class="sm">Bornera 1×4 (tapa IP65)</text>')
    p.append('<text x="848" y="392" text-anchor="middle" class="pin" font-size="11">VCC · GND · SCL · SDA</text>')
    p.append('<text x="848" y="412" text-anchor="middle" class="sm" fill="#581c87">Integra pull-ups 4,7–10 kΩ</text>')
    p.append('<circle cx="778" cy="196" r="3.5" fill="#7e22ce"/><circle cx="918" cy="270" r="3.5" fill="#7e22ce"/>')
    p.append('<line x1="778" y1="196" x2="778" y2="326" stroke="#7e22ce" stroke-width="1.5" stroke-dasharray="3,3"/>')
    p.append('<line x1="918" y1="270" x2="918" y2="326" stroke="#7e22ce" stroke-width="1.5" stroke-dasharray="3,3"/>')

    # Zone 4: NUCLEO-L432KC
    p.append(box(1012, 112, 232, 260, "#dbeafe", "#1d4ed8", rx=12, sw=2.2))
    p.append('<text x="1128" y="150" text-anchor="middle" font-family="Segoe UI, Arial" font-size="17" font-weight="bold" fill="#0f172a">NUCLEO-L432KC</text>')
    p.append('<text x="1128" y="170" text-anchor="middle" class="smb" fill="#1d4ed8">STM32L432KCU6</text>')
    p.append('<text x="1024" y="200" class="pin" font-size="11.5">PA9  (D1 · SCL)</text>')
    p.append('<text x="1024" y="274" class="pin" font-size="11.5">PA10 (D0 · SDA)</text>')
    p.append('<text x="1128" y="324" text-anchor="middle" class="sm">Periférico I2C1 (100 kHz)</text>')
    p.append('<text x="1128" y="344" text-anchor="middle" class="sm">Recuperación 9 pulsos</text>')

    # I2C bus horizontal lines (drawn BEFORE badges so white badges sit cleanly on top!)
    p.append('<line x1="690" y1="196" x2="1008" y2="196" stroke="#7e22ce" stroke-width="2.2" marker-start="url(#arr-purple)" marker-end="url(#arr-purple)"/>')
    p.append('<line x1="690" y1="270" x2="1008" y2="270" stroke="#7e22ce" stroke-width="2.2" marker-start="url(#arr-purple)" marker-end="url(#arr-purple)"/>')
    p.append(badge(848, 196, 98, 22, "I2C1_SCL", "#ffffff", "#7e22ce", "#0f172a", 11.2))
    p.append(badge(848, 270, 98, 22, "I2C1_SDA", "#ffffff", "#7e22ce", "#0f172a", 11.2))

    p.append('</svg>')
    return "\n".join(p), W, H


def svg_fig25():
    """Figura 25: Conexión SPI1 entre NUCLEO-L432KC, módulo Ethernet USR-ES1 (W5500) y microSD."""
    W, H = 1320, 480
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', COMMON_DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']

    zones = [
        (16,  34, 274, 424, "#eff6ff", "#1d4ed8", "1. Maestro SPI1 (MCU)"),
        (308, 34, 316, 424, "#faf5ff", "#7e22ce", "2. Bus SPI1 Compartido (10 MHz)"),
        (642, 34, 368, 424, "#f0fdfa", "#0f766e", "3. Esclavos SPI (3,3 V)"),
        (1028,34, 276, 424, "#f0fdf4", "#15803d", "4. Interfaz Física / Red"),
    ]
    for x, y, w, h, fl, st, title in zones:
        p.append(f'<text x="{x + w/2}" y="{y - 10}" text-anchor="middle" class="ztitle" fill="{st}">{title}</text>')
        p.append(box(x, y, w, h, fl, st, rx=12, sw=1.8, dash="6,4"))

    # MCU block (title cleanly in left column, pins cleanly in right column — ZERO overlap!)
    p.append(box(32, 68, 242, 364, "#dbeafe", "#1d4ed8", rx=12, sw=2.2))
    p.append('<line x1="186" y1="78" x2="186" y2="422" stroke="#93c5fd" stroke-width="1.2" stroke-dasharray="3,3"/>')
    p.append('<text x="109" y="182" text-anchor="middle" font-family="Segoe UI, Arial" font-size="15.5" font-weight="bold" fill="#0f172a">NUCLEO-L432KC</text>')
    p.append('<text x="109" y="204" text-anchor="middle" class="smb" fill="#1d4ed8">STM32L432KCU6</text>')
    p.append('<text x="109" y="232" text-anchor="middle" class="sm">SPI1 · Modo 0</text>')
    p.append('<text x="109" y="250" text-anchor="middle" class="sm">(CPOL=0, CPHA=0)</text>')
    p.append('<text x="109" y="278" text-anchor="middle" class="smb" fill="#0f766e">Mutex: xSPIMutex</text>')

    # USR-ES1 (W5500) block (pins cleanly in left column, title cleanly in right column!)
    p.append(box(660, 66, 332, 224, "#ccfbf1", "#0f766e", rx=12, sw=2.2))
    p.append('<line x1="744" y1="76" x2="744" y2="280" stroke="#5eead4" stroke-width="1.2" stroke-dasharray="3,3"/>')
    p.append('<text x="868" y="132" text-anchor="middle" font-family="Segoe UI, Arial" font-size="16.5" font-weight="bold" fill="#0f172a">USR-ES1 (W5500)</text>')
    p.append('<text x="868" y="154" text-anchor="middle" class="bsub">Controlador TCP/IP HW</text>')
    p.append('<text x="868" y="178" text-anchor="middle" class="sm">Cristal 25 MHz · 32 KB SRAM</text>')
    p.append('<text x="868" y="198" text-anchor="middle" class="sm">C11 = 100 µF (+3,3 V LDO)</text>')
    p.append('<text x="868" y="218" text-anchor="middle" class="sm">Headers 2×(1×6), sep. 20,32 mm</text>')

    # microSD block
    p.append(box(660, 316, 332, 118, "#e0f2fe", "#0369a1", rx=12, sw=2.0))
    p.append('<line x1="722" y1="324" x2="722" y2="426" stroke="#7dd3fc" stroke-width="1.2" stroke-dasharray="3,3"/>')
    p.append('<text x="857" y="356" text-anchor="middle" class="btitle">Lector microSD SPI (3,3 V)</text>')
    p.append('<text x="857" y="378" text-anchor="middle" class="bsub">FatFs R0.15a · Respaldo CSV</text>')
    p.append('<text x="857" y="400" text-anchor="middle" class="sm">312,5 kHz (init) / 10 MHz (RW)</text>')

    # RJ45 / Network block
    p.append(box(1048, 96, 236, 166, "#dcfce7", "#15803d", rx=12, sw=2.0))
    p.append('<text x="1166" y="150" text-anchor="middle" class="btitle">Magnetics y</text>')
    p.append('<text x="1166" y="172" text-anchor="middle" class="btitle">Conector RJ45</text>')
    p.append('<text x="1166" y="196" text-anchor="middle" class="bsub">Ethernet 10/100 Mbps</text>')
    p.append('<text x="1166" y="218" text-anchor="middle" class="sm">Modbus TCP :502 · SNTP :123</text>')
    p.append('<text x="1166" y="238" text-anchor="middle" class="sm">Salida directa prensaestopas</text>')

    # Pins & signal lines
    sigs = [
        (104, "PA4 (A3)",  "W5500_CS (SCSn)", "J1-5 SCSn", "out", "#1d4ed8", "arr-blue"),
        (146, "PA1 (A1)",  "SPI1_SCK (10 MHz)", "J1-4 SCLK", "out", "#0f766e", "arr-teal"),
        (188, "PB4 (D12)", "SPI1_MISO", "J2-6 MISO", "in",  "#c2410c", "arr-orange"),
        (230, "PB5 (D11)", "SPI1_MOSI", "J1-3 MOSI", "out", "#7e22ce", "arr-purple"),
        (268, "PB1 (D6)",  "W5500_RST (Reset HW)", "J2-5 RSTn", "out", "#9f1239", "arr-crimson"),
        (396, "PB0 (D3)",  "SD_CS (Chip Select SD)", "CS", "out", "#0369a1", "arr-blue"),
    ]
    for y, mpin, mid, spin, dr, col, mk in sigs:
        p.append(f'<text x="266" y="{y+4}" text-anchor="end" class="pin" font-size="11">{mpin}</text>')
        if dr == "out":
            p.append(f'<line x1="274" y1="{y}" x2="656" y2="{y}" stroke="{col}" stroke-width="2.1" marker-end="url(#{mk})"/>')
        else:
            p.append(f'<line x1="278" y1="{y}" x2="660" y2="{y}" stroke="{col}" stroke-width="2.1" marker-start="url(#{mk})"/>')
        p.append(badge(446, y, 168, 22, mid, "#ffffff", col, "#0f172a", 11))
        p.append(f'<text x="668" y="{y+4}" class="pin" font-size="10.5">{spin}</text>')

    # Shared SCK/MISO/MOSI branches down to microSD
    for bx, sy, dy, col, mk, lbl in [
        (564, 146, 338, "#0f766e", "arr-teal", "SCK"),
        (584, 188, 356, "#c2410c", "arr-orange", "MISO"),
        (604, 230, 374, "#7e22ce", "arr-purple", "MOSI"),
    ]:
        p.append(f'<circle cx="{bx}" cy="{sy}" r="3.2" fill="{col}"/>')
        p.append(f'<path d="M {bx} {sy} L {bx} {dy} L 656 {dy}" fill="none" stroke="{col}" stroke-width="1.7" marker-end="url(#{mk})"/>')
        p.append(f'<text x="668" y="{dy+4}" class="pin" font-size="10.5">{lbl}</text>')

    # PHY TX/RX to RJ45
    p.append('<line x1="992" y1="146" x2="1044" y2="146" stroke="#15803d" stroke-width="2.2" marker-end="url(#arr-green)"/>')
    p.append(badge(1018, 134, 34, 17, "TX±", "#ffffff", "#15803d", "#15803d", 10.2))
    p.append('<line x1="996" y1="210" x2="1048" y2="210" stroke="#15803d" stroke-width="2.2" marker-start="url(#arr-green)"/>')
    p.append(badge(1018, 198, 34, 17, "RX±", "#ffffff", "#15803d", "#15803d", 10.2))

    p.append('</svg>')
    return "\n".join(p), W, H


def svg_fig26():
    """Figura 26: Conexión del módulo transceptor RS-485 semidúplex MAX3485 a NUCLEO-L432KC (reemplaza el viejo STM32F103!)."""
    W, H = 1320, 440
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">', COMMON_DEFS,
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']

    zones = [
        (16,  34, 272, 384, "#eff6ff", "#1d4ed8", "1. Microcontrolador"),
        (306, 34, 238, 384, "#fff1f2", "#9f1239", "2. Control Semidúplex (3,3 V)"),
        (562, 34, 296, 384, "#faf5ff", "#7e22ce", "3. Módulo Transceptor 3,3 V"),
        (876, 34, 428, 384, "#fff7ed", "#c2410c", "4. Bus Diferencial RS-485"),
    ]
    for x, y, w, h, fl, st, title in zones:
        p.append(f'<text x="{x + w/2}" y="{y - 10}" text-anchor="middle" class="ztitle" fill="{st}">{title}</text>')
        p.append(box(x, y, w, h, fl, st, rx=12, sw=1.8, dash="6,4"))

    # Zone 1: NUCLEO-L432KC (title top/center cleanly away from right pin strip!)
    p.append(box(32, 68, 240, 322, "#dbeafe", "#1d4ed8", rx=12, sw=2.2))
    p.append('<text x="152" y="102" text-anchor="middle" font-family="Segoe UI, Arial" font-size="16.5" font-weight="bold" fill="#0f172a">NUCLEO-L432KC</text>')
    p.append('<text x="152" y="122" text-anchor="middle" class="smb" fill="#1d4ed8">STM32L432KCU6</text>')
    p.append('<text x="152" y="352" text-anchor="middle" class="bsub">USART1 (9600 8N1)</text>')
    p.append('<text x="152" y="372" text-anchor="middle" class="sm">Maestro Modbus RTU</text>')
    p.append('<text x="262" y="160" text-anchor="end" class="pin" font-size="11.5">PB6 (D5 · TX)</text>')
    p.append('<text x="262" y="220" text-anchor="end" class="pin" font-size="11.5">PB7 (D4 · RX)</text>')
    p.append('<text x="262" y="294" text-anchor="end" class="pin" font-size="11.5">PA8 (D9 · DE/RE)</text>')

    # Zone 3: MAX3485 Blue Module (44x14 mm) — clean center column between left/right pins!
    p.append(box(580, 68, 260, 322, "#f3e8ff", "#7e22ce", rx=12, sw=2.2))
    p.append('<text x="710" y="104" text-anchor="middle" font-family="Segoe UI, Arial" font-size="16.5" font-weight="bold" fill="#0f172a">Módulo MAX3485</text>')
    p.append('<text x="710" y="124" text-anchor="middle" class="bsub">Transceptor RS-485 3,3 V</text>')
    p.append('<text x="710" y="196" text-anchor="middle" class="sm">Formato 44×14 mm</text>')
    p.append('<text x="710" y="216" text-anchor="middle" class="sm">Integra R7 = 120 Ω,</text>')
    p.append('<text x="710" y="234" text-anchor="middle" class="sm">fail-safe 20 kΩ y C1</text>')
    p.append('<text x="590" y="160" class="pin" font-size="11.5">DI</text>')
    p.append('<text x="590" y="220" class="pin" font-size="11.5">RO</text>')
    p.append('<text x="590" y="280" class="pin" font-size="11.5">DE</text>')
    p.append('<text x="590" y="324" class="pin" font-size="11.5">/RE</text>')
    p.append('<text x="830" y="156" text-anchor="end" class="pin" font-size="11.5">A (+)</text>')
    p.append('<text x="830" y="266" text-anchor="end" class="pin" font-size="11.5">B (−)</text>')
    p.append('<text x="830" y="340" text-anchor="end" class="pin" font-size="11.5">GND</text>')

    # Zone 2: Signals TX, RX, DE/RE
    p.append('<line x1="272" y1="156" x2="576" y2="156" stroke="#1d4ed8" stroke-width="2.2" marker-end="url(#arr-blue)"/>')
    p.append(badge(424, 156, 152, 24, "TX (Datos → Bus)", "#ffffff", "#1d4ed8", "#0f172a", 11.5))

    p.append('<line x1="276" y1="216" x2="580" y2="216" stroke="#0f766e" stroke-width="2.2" marker-start="url(#arr-teal)"/>')
    p.append(badge(424, 216, 152, 24, "RX (Bus → MCU)", "#ffffff", "#0f766e", "#0f172a", 11.5))

    p.append('<line x1="272" y1="290" x2="510" y2="290" stroke="#9f1239" stroke-width="2.2"/>')
    p.append('<circle cx="510" cy="290" r="3.5" fill="#9f1239"/>')
    p.append('<path d="M 510 290 L 510 276 L 576 276" fill="none" stroke="#9f1239" stroke-width="2.2" marker-end="url(#arr-crimson)"/>')
    p.append('<path d="M 510 290 L 510 320 L 572 320" fill="none" stroke="#9f1239" stroke-width="2.2"/>')
    p.append('<circle cx="576" cy="320" r="4" fill="#ffffff" stroke="#9f1239" stroke-width="2"/>')
    p.append(badge(402, 290, 168, 24, "PA8 (HIGH=TX / LOW=RX)", "#ffffff", "#9f1239", "#0f172a", 10.8))

    # Zone 4: TVS + J_RS485 + Huawei SUN2000-L1
    p.append(box(910, 184, 96, 52, "#ffffff", "#c2410c", rx=6, sw=1.8))
    p.append('<text x="958" y="206" text-anchor="middle" class="smb" font-size="11">TVS Bidir.</text>')
    p.append('<text x="958" y="222" text-anchor="middle" class="sm" font-size="10.5">P6KE6.8CA</text>')
    p.append('<line x1="958" y1="152" x2="958" y2="184" stroke="#c2410c" stroke-width="2"/>')
    p.append('<line x1="958" y1="236" x2="958" y2="262" stroke="#7e22ce" stroke-width="2"/>')
    p.append('<circle cx="958" cy="152" r="3.5" fill="#c2410c"/><circle cx="958" cy="262" r="3.5" fill="#7e22ce"/>')

    p.append(box(1036, 120, 90, 244, "#dcfce7", "#15803d", rx=8, sw=2.0))
    p.append('<text x="1081" y="106" text-anchor="middle" class="smb" fill="#15803d">J_RS485</text>')
    p.append('<text x="1081" y="156" text-anchor="middle" class="pin">1: 485A</text>')
    p.append('<text x="1081" y="266" text-anchor="middle" class="pin">2: 485B</text>')
    p.append('<text x="1081" y="340" text-anchor="middle" class="pin">3: GND</text>')

    p.append(box(1166, 148, 122, 184, "#ffedd5", "#c2410c", rx=10, sw=2.0))
    p.append('<text x="1227" y="202" text-anchor="middle" class="btitle" font-size="14">Inversor</text>')
    p.append('<text x="1227" y="224" text-anchor="middle" class="btitle" font-size="14" fill="#9a3412">Huawei</text>')
    p.append('<text x="1227" y="246" text-anchor="middle" class="smb">SUN2000-L1</text>')
    p.append('<text x="1227" y="270" text-anchor="middle" class="sm">Modbus RTU</text>')
    p.append('<text x="1227" y="288" text-anchor="middle" class="sm">Esclavo ID=1</text>')

    p.append('<line x1="840" y1="152" x2="1036" y2="152" stroke="#c2410c" stroke-width="2.4"/>')
    p.append(badge(938, 134, 82, 18, "Línea A (+)", "#ffffff", "#c2410c", "#c2410c", 10.5))
    p.append('<line x1="840" y1="262" x2="1036" y2="262" stroke="#7e22ce" stroke-width="2.4"/>')
    p.append(badge(938, 280, 82, 18, "Línea B (−)", "#ffffff", "#7e22ce", "#7e22ce", 10.5))
    p.append('<line x1="840" y1="336" x2="1036" y2="336" stroke="#475569" stroke-width="1.8" stroke-dasharray="5,3"/>')
    p.append(badge(954, 358, 148, 18, "Referencia / Malla (1 ext.)", "#ffffff", "#94a3b8", "#334155", 10.0))

    p.append('<line x1="1126" y1="196" x2="1162" y2="196" stroke="#c2410c" stroke-width="2.2" marker-start="url(#arr-orange)" marker-end="url(#arr-orange)"/>')
    p.append('<line x1="1126" y1="262" x2="1162" y2="262" stroke="#7e22ce" stroke-width="2.2" marker-start="url(#arr-purple)" marker-end="url(#arr-purple)"/>')
    p.append('<line x1="1126" y1="312" x2="1162" y2="312" stroke="#475569" stroke-width="1.8" stroke-dasharray="4,3"/>')

    p.append('</svg>')
    return "\n".join(p), W, H


def main():
    builders = [
        ("Fig21_Arquitectura_Capas.png",       svg_fig21),
        ("Fig22_Conexiones_NUCLEO_L432KC.png", svg_fig22),
        ("Fig23_Reloj_Alimentacion_NUCLEO.png",svg_fig23),
        ("Fig24_Conexion_SPLite2_ADS1115.png", svg_fig24),
        ("Fig25_SPI1_W5500_microSD.png",       svg_fig25),
        ("Fig26_RS485_MAX3485_NUCLEO.png",     svg_fig26),
    ]
    with tempfile.TemporaryDirectory() as tmp_dir:
        for fname, fn in builders:
            print(f"Rendering {fname} ...")
            svg_s, w, h = fn()
            render_svg_to_png(svg_s, os.path.join(FIG_DIR, fname), w, h, tmp_dir)
    print("\nALL 6 NUCLEO-L432KC VECTOR DIAGRAMS GENERATED!")


if __name__ == "__main__":
    main()

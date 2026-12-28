#!/usr/bin/env python3
"""
Generate publication-grade high-resolution PNG figures for 'informe de grado v4'
directly from the live KiCad v3.0 project and real Greisinger GTP-SG lab photos.

Outputs (saved in outputs/figuras_informe/):
  1. Esquematico_Nodo_PV_A3.png      (Complete KiCad v3.0 schematic, cropped cleanly)
  2. PCB_Vistas_Top_Bottom.png       (2-panel 3D orthographic: F.Cu THT + B.Cu SMD)
  3. PCB_Dimensiones_Mecanicas.png   (Mechanical drawing 125x90 mm + 4x M3 115x80 mm)
  4. PCB_Capas_Cobre_NonPTH.png      (2-panel monochrome 1:1 B.Cu & F.Cu Non-PTH copper)
  5. GTP_SG_Real_Placa_Bornes.png    (2-panel real Greisinger GTP-SG nameplate & terminals)
"""

import os
import subprocess
import tempfile
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJ_DIR = os.path.dirname(SCRIPT_DIR)
OUT_DIR = os.path.join(PROJ_DIR, "outputs")
FIG_DIR = os.path.join(OUT_DIR, "figuras_informe")
os.makedirs(FIG_DIR, exist_ok=True)

SCH_PATH = os.path.join(PROJ_DIR, "nodo_pv_carrier.kicad_sch")
PCB_PATH = os.path.join(PROJ_DIR, "nodo_pv_carrier.kicad_pcb")

KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

PHOTO_DIR = os.environ.get("PHOTO_DIR", "./photos")
GTP_NAMEPLATE = os.path.join(PHOTO_DIR, "media_1797188535328_27f705d8.jpg")
GTP_TERMINALS = os.path.join(PHOTO_DIR, "media_1797188543534_2f1fdd43.jpg")


def load_font(size, bold=False):
    names = ["segoeuib.ttf", "arialbd.ttf"] if bold else ["segoeui.ttf", "arial.ttf"]
    for n in names:
        p = os.path.join(r"C:\Windows\Fonts", n)
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def run_cmd(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{res.stdout}\n{res.stderr}")
    return res


def trim_white(img, pad=20, threshold=248):
    rgb = img.convert("RGB")
    gray = rgb.convert("L")
    # Mask pixels darker than threshold
    mask = gray.point(lambda p: 255 if p < threshold else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgb
    x0, y0, x1, y1 = bbox
    cropped = rgb.crop((x0, y0, x1, y1))
    out = Image.new("RGB", (cropped.width + 2 * pad, cropped.height + 2 * pad), (255, 255, 255))
    out.paste(cropped, (pad, pad))
    return out


def svg_to_png_chrome(svg_path, out_png, win_w=2400, win_h=1700, scale=2):
    """Render an SVG cleanly to high-DPI PNG via headless Chrome."""
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        html_path = tf.name
        svg_url = "file:///" + svg_path.replace("\\", "/")
        tf.write(f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
html, body {{ margin: 0; padding: 0; width: 100%; height: 100%; background: #ffffff; overflow: hidden; display: flex; align-items: center; justify-content: center; }}
img {{ max-width: 98vw; max-height: 98vh; object-fit: contain; }}
</style></head><body><img src="{svg_url}"/></body></html>""")
    try:
        file_url = "file:///" + html_path.replace("\\", "/")
        run_cmd([
            CHROME_EXE,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={win_w},{win_h}",
            f"--force-device-scale-factor={scale}",
            f"--screenshot={out_png}",
            file_url,
        ])
    finally:
        if os.path.exists(html_path):
            os.remove(html_path)


def make_schematic_png(tmp_dir):
    print("[1/5] Generating Esquematico_Nodo_PV_A3.png ...")
    sch_svg_dir = os.path.join(tmp_dir, "sch_svg")
    os.makedirs(sch_svg_dir, exist_ok=True)
    run_cmd([KICAD_CLI, "sch", "export", "svg", "-o", sch_svg_dir, SCH_PATH])
    svgs = [os.path.join(sch_svg_dir, f) for f in os.listdir(sch_svg_dir) if f.lower().endswith(".svg")]
    assert svgs, "No schematic SVG generated"
    raw_png = os.path.join(tmp_dir, "sch_raw.png")
    svg_to_png_chrome(svgs[0], raw_png, win_w=2200, win_h=1560, scale=2)
    im = trim_white(Image.open(raw_png), pad=24)
    # Resize smoothly to crisp 2600 px width for Word/PDF embedding (~300+ DPI at 15.5 cm)
    if im.width > 2600:
        nh = int(round(im.height * 2600 / im.width))
        im = im.resize((2600, nh), Image.LANCZOS)
    out_p = os.path.join(FIG_DIR, "Esquematico_Nodo_PV_A3.png")
    im.save(out_p, dpi=(300, 300))
    print(f"  -> {out_p} {im.size}")


def make_top_bottom_panel():
    print("[2/5] Generating PCB_Vistas_Top_Bottom.png ...")
    im_top = Image.open(os.path.join(OUT_DIR, "PCB_Preview_Top.png")).convert("RGB")
    im_bot = Image.open(os.path.join(OUT_DIR, "PCB_Preview_Bottom.png")).convert("RGB")

    # Crop outer gray margin uniformly so both boards fill their frames cleanly
    def trim_bg(im, pad=18):
        bg = im.getpixel((5, 5))
        bg_im = Image.new("RGB", im.size, bg)
        diff = ImageChops.difference(im, bg_im).convert("L")
        mask = diff.point(lambda p: 255 if p > 8 else 0)
        bbox = mask.getbbox()
        if not bbox:
            return im
        c = im.crop(bbox)
        res = Image.new("RGB", (c.width + 2 * pad, c.height + 2 * pad), (245, 247, 250))
        res.paste(c, (pad, pad))
        return res

    t = trim_bg(im_top, pad=18)
    b = trim_bg(im_bot, pad=18)
    # Match heights
    target_h = 920
    t = t.resize((int(round(t.width * target_h / t.height)), target_h), Image.LANCZOS)
    b = b.resize((int(round(b.width * target_h / b.height)), target_h), Image.LANCZOS)

    gap = 40
    margin = 20
    header_h = 18
    footer_h = 52
    W = margin * 2 + t.width + b.width + gap
    H = header_h + target_h + footer_h

    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    f_sub = load_font(22, True)

    x1 = margin
    x2 = margin + t.width + gap
    y0 = header_h
    canvas.paste(t, (x1, y0))
    canvas.paste(b, (x2, y0))
    d.rectangle([x1, y0, x1 + t.width, y0 + target_h], outline="#94a3b8", width=2)
    d.rectangle([x2, y0, x2 + b.width, y0 + target_h], outline="#94a3b8", width=2)

    d.text((x1 + t.width // 2, y0 + target_h + 26), "(a) Cara superior (F.Cu)", font=f_sub, fill="#1e293b", anchor="mm")
    d.text((x2 + b.width // 2, y0 + target_h + 26), "(b) Cara inferior (B.Cu)", font=f_sub, fill="#1e293b", anchor="mm")

    out_p = os.path.join(FIG_DIR, "PCB_Vistas_Top_Bottom.png")
    canvas.save(out_p, dpi=(300, 300))
    print(f"  -> {out_p} {canvas.size}")


def make_mech_dims_png(tmp_dir):
    print("[3/5] Generating PCB_Dimensiones_Mecanicas.png ...")
    svg_p = os.path.join(tmp_dir, "mech_dims.svg")
    run_cmd([
        KICAD_CLI, "pcb", "export", "svg",
        "--layers", "Edge.Cuts,Dwgs.User,F.Fab",
        "--black-and-white",
        "--exclude-drawing-sheet",
        "--page-size-mode", "0",
        "--drill-shape-opt", "2",
        "-o", svg_p, PCB_PATH
    ])
    raw_png = os.path.join(tmp_dir, "mech_raw.png")
    svg_to_png_chrome(svg_p, raw_png, win_w=2400, win_h=1700, scale=2)
    im = trim_white(Image.open(raw_png), pad=36)
    # Remove bottom title text line from Dwgs.User ("PLACA CARRIER NUCLEO-L432KC | ...") so only the dimensioned drawing remains
    im = trim_white(im.crop((0, 0, im.width, int(im.height * 0.905))), pad=32)
    if im.width > 2200:
        nh = int(round(im.height * 2200 / im.width))
        im = im.resize((2200, nh), Image.LANCZOS)
    out_p = os.path.join(FIG_DIR, "PCB_Dimensiones_Mecanicas.png")
    im.save(out_p, dpi=(300, 300))
    print(f"  -> {out_p} {im.size}")


def make_copper_layers_panel(tmp_dir):
    print("[4/5] Generating PCB_Capas_Cobre_NonPTH.png ...")
    bcu_svg = os.path.join(tmp_dir, "bcu.svg")
    fcu_svg = os.path.join(tmp_dir, "fcu.svg")
    run_cmd([
        KICAD_CLI, "pcb", "export", "svg",
        "--layers", "B.Cu,Edge.Cuts",
        "--black-and-white",
        "--exclude-drawing-sheet",
        "--page-size-mode", "2",
        "--drill-shape-opt", "2",
        "-o", bcu_svg, PCB_PATH
    ])
    run_cmd([
        KICAD_CLI, "pcb", "export", "svg",
        "--layers", "F.Cu,Edge.Cuts",
        "--black-and-white",
        "--exclude-drawing-sheet",
        "--page-size-mode", "2",
        "--drill-shape-opt", "2",
        "-o", fcu_svg, PCB_PATH
    ])
    b_raw = os.path.join(tmp_dir, "bcu_raw.png")
    f_raw = os.path.join(tmp_dir, "fcu_raw.png")
    svg_to_png_chrome(bcu_svg, b_raw, win_w=1400, win_h=1050, scale=2)
    svg_to_png_chrome(fcu_svg, f_raw, win_w=1400, win_h=1050, scale=2)

    ib = trim_white(Image.open(b_raw), pad=22)
    if_ = trim_white(Image.open(f_raw), pad=22)

    target_h = 880
    ib = ib.resize((int(round(ib.width * target_h / ib.height)), target_h), Image.LANCZOS)
    if_ = if_.resize((int(round(if_.width * target_h / if_.height)), target_h), Image.LANCZOS)

    gap = 46
    margin = 20
    header_h = 18
    footer_h = 52
    W = margin * 2 + ib.width + if_.width + gap
    H = header_h + target_h + footer_h

    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    f_sub = load_font(22, True)

    x1 = margin
    x2 = margin + ib.width + gap
    y0 = header_h
    canvas.paste(ib, (x1, y0))
    canvas.paste(if_, (x2, y0))
    d.rectangle([x1, y0, x1 + ib.width, y0 + target_h], outline="#94a3b8", width=2)
    d.rectangle([x2, y0, x2 + if_.width, y0 + target_h], outline="#94a3b8", width=2)

    d.text((x1 + ib.width // 2, y0 + target_h + 26), "(a) Capa inferior (B.Cu)", font=f_sub, fill="#0f172a", anchor="mm")
    d.text((x2 + if_.width // 2, y0 + target_h + 26), "(b) Capa superior (F.Cu)", font=f_sub, fill="#0f172a", anchor="mm")

    out_p = os.path.join(FIG_DIR, "PCB_Capas_Cobre_NonPTH.png")
    canvas.save(out_p, dpi=(300, 300))
    print(f"  -> {out_p} {canvas.size}")


def make_gtp_sg_real_panel():
    print("[5/5] Generating GTP_SG_Real_Placa_Bornes.png ...")
    im1 = Image.open(GTP_NAMEPLATE).convert("RGB")  # 1024x574: white DIN unit centered x=230..705, y=10..515
    im2 = Image.open(GTP_TERMINALS).convert("RGB")  # 1024x574: terminal strip horizontal x=175..735, y=200..395

    # Crop tightly around the Greisinger GTP-SG body & nameplate
    c1 = im1.crop((225, 8, 705, 515))
    # Crop tightly around the side terminal diagram and rotate 90° CW so text '+Uv / S+ / -Uv' & 'Pt100 3-Leiter / 0...4 V' reads upright!
    c2_raw = im2.crop((170, 200, 725, 395))
    c2 = c2_raw.rotate(-90, expand=True)

    # Subtle contrast polish for crisp readability in printed PDF
    c1 = ImageOps.autocontrast(c1, cutoff=1)
    c2 = ImageOps.autocontrast(c2, cutoff=1)

    target_h = 760
    c1 = c1.resize((int(round(c1.width * target_h / c1.height)), target_h), Image.LANCZOS)
    c2 = c2.resize((int(round(c2.width * target_h / c2.height)), target_h), Image.LANCZOS)

    # Add neat schematic legend box beside c2 explaining exact carrier wiring
    legend_w = 500
    gap = 34
    margin = 20
    header_h = 18
    footer_h = 50
    W = margin * 2 + c1.width + gap + c2.width + gap + legend_w
    H = header_h + target_h + footer_h

    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(canvas)
    f_sub = load_font(20, True)
    f_txt = load_font(19, False)
    f_txb = load_font(20, True)

    x1 = margin
    x2 = x1 + c1.width + gap
    x3 = x2 + c2.width + gap
    y0 = header_h

    canvas.paste(c1, (x1, y0))
    canvas.paste(c2, (x2, y0))
    d.rectangle([x1, y0, x1 + c1.width, y0 + target_h], outline="#94a3b8", width=2)
    d.rectangle([x2, y0, x2 + c2.width, y0 + target_h], outline="#94a3b8", width=2)

    # Clean technical summary card on panel (c)
    d.rounded_rectangle([x3, y0, x3 + legend_w, y0 + target_h], radius=10, fill="#f8fafc", outline="#334155", width=2)
    d.rectangle([x3, y0, x3 + legend_w, y0 + 54], fill="#1f4e79")
    d.text((x3 + legend_w // 2, y0 + 27), "Acoplamiento SMD 1206", font=f_txb, fill="#ffffff", anchor="mm")

    lines = [
        ("Especificación verificada:", True, "#0f172a"),
        ("• Rango: -50 °C a +150 °C (200 °C)", False, "#1e293b"),
        ("• Salida: 0...4,00 V (tensión, sin shunt)", False, "#1e293b"),
        ("• Sonda: Pt100 a 3 hilos (DIN IEC 751)", False, "#1e293b"),
        ("", False, "#1e293b"),
        ("Conexión a bornera J_TMOD / J_TAMB:", True, "#0f172a"),
        ("• Borne +Uv  →  Pin 1 (+12V TRACO)", False, "#b91c1c"),
        ("• Borne  S+  →  Pin 2 (SIG 0...4 V)", False, "#d97706"),
        ("• Borne -Uv  →  Pin 3 (GND común)", False, "#1e293b"),
        ("", False, "#1e293b"),
        ("Divisor SMD 1206 (1 %) en cara B.Cu:", True, "#0f172a"),
        ("• R_ser = 3,3 kΩ  |  R_gnd = 10 kΩ", False, "#1d4ed8"),
        ("• Ganancia: G = 10 / 13,3 = 0,75188", False, "#1e293b"),
        ("• Rango AIN2/AIN3: 0...3,0075 V", False, "#15803d"),
        ("• Falla sonda abierta (4,6 V): 3,46 V", False, "#15803d"),
        ("  (< 3,60 V máx. absoluto ADS1115)", False, "#475569"),
        ("• Resolución: 0,0083 °C/LSB (PGA ±4,096 V)", False, "#1e293b"),
        ("• config.h: GTP_SG_VMAX_V = 3.0075f", True, "#1f4e79"),
    ]
    yy = y0 + 76
    for txt, is_b, col in lines:
        if not txt:
            yy += 12
            continue
        d.text((x3 + 22, yy), txt, font=(f_txb if is_b else f_txt), fill=col)
        yy += 34

    d.text((x1 + c1.width // 2, y0 + target_h + 24), "(a) Placa de características", font=f_sub, fill="#1e293b", anchor="mm")
    d.text((x2 + c2.width // 2, y0 + target_h + 24), "(b) Esquema de bornes", font=f_sub, fill="#1e293b", anchor="mm")
    d.text((x3 + legend_w // 2, y0 + target_h + 24), "(c) Acoplamiento al ADS1115", font=f_sub, fill="#1e293b", anchor="mm")

    out_p = os.path.join(FIG_DIR, "GTP_SG_Real_Placa_Bornes.png")
    canvas.save(out_p, dpi=(300, 300))
    print(f"  -> {out_p} {canvas.size}")


def main():
    with tempfile.TemporaryDirectory() as tmp_dir:
        make_schematic_png(tmp_dir)
        make_top_bottom_panel()
        make_mech_dims_png(tmp_dir)
        make_copper_layers_panel(tmp_dir)
        make_gtp_sg_real_panel()
    print("\nALL 5 THESIS FIGURES GENERATED SUCCESSFULLY!")


if __name__ == "__main__":
    main()

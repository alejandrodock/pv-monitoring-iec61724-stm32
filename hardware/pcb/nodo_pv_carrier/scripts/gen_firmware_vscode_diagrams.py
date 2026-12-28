#!/usr/bin/env python3
"""
Generate 5 crisp, title-free vector SVG -> high-DPI PNG diagrams matching the
ACTUAL FreeRTOS V11.3.2 firmware, official Huawei SUN2000MA V3.0 Modbus manual
(2025-06-12), and VS Code + CMake + Ninja + GCC ARM build environment:

  1. Fig27_Flujo_FreeRTOS.png            (replaces obsolete superloop Fig. 27)
  2. Fig28_Tarea_Inversor_RTU_FreeRTOS.png (replaces obsolete bare-metal FSM Fig. 28)
  3. Fig31_Mapa_Registros_Huawei.png     (replaces buggy/incomplete Fig. 31)
  4. Fig40_Entorno_VSCode_CMake.png      (replaces STM32CubeMX screenshot Fig. 40)
  5. Fig41_Estructura_Firmware_VSCode.png (replaces STM32CubeIDE tree Fig. 41)

Zero top title banners (captions live in Word). Rendered at 2x DPI via headless
Chrome + trimmed cleanly with PIL.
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
      .ztitle { font: bold 13.5px "Segoe UI", Arial, sans-serif; }
      .btitle { font: bold 14px "Segoe UI", Arial, sans-serif; fill: #0f172a; }
      .bsub   { font: 11.8px "Segoe UI", Arial, sans-serif; fill: #334155; }
      .code   { font: bold 11.5px "Consolas", "Courier New", monospace; fill: #0f172a; }
      .codew  { font: 11.5px "Consolas", "Courier New", monospace; fill: #e2e8f0; }
      .codeb  { font: bold 11.5px "Consolas", "Courier New", monospace; fill: #93c5fd; }
      .codeg  { font: 11.2px "Consolas", "Courier New", monospace; fill: #86efac; }
      .codey  { font: 11.2px "Consolas", "Courier New", monospace; fill: #fde68a; }
      .codec  { font: 11.0px "Consolas", "Courier New", monospace; fill: #94a3b8; }
      .sm     { font: 11.2px "Segoe UI", Arial, sans-serif; fill: #334155; }
      .smb    { font: bold 11.2px "Segoe UI", Arial, sans-serif; fill: #1e293b; }
      .pill   { font: bold 12px "Segoe UI", Arial, sans-serif; fill: #ffffff; }
      .th     { font: bold 11.5px "Segoe UI", Arial, sans-serif; fill: #ffffff; }
      .td     { font: 11.2px "Segoe UI", Arial, sans-serif; fill: #1e293b; }
      .tdc    { font: bold 11.2px "Consolas", monospace; fill: #0f172a; }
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
      <path d="M 0 1.2 L 9.5 5 L 0 8.8 z" fill="#be123c"/>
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
    subprocess.run([
        CHROME_EXE, "--headless=new", "--disable-gpu", "--no-sandbox",
        "--force-device-scale-factor=2", f"--window-size={w},{h}",
        f"--screenshot={raw_p}", "file:///" + html_p.replace("\\", "/")
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    im = Image.open(raw_p)
    trimmed = trim_white(im, pad=16)
    trimmed.save(out_png, dpi=(300, 300))
    print(f"Saved {os.path.basename(out_png)}: {trimmed.size}")


# =============================================================================
# FIGURA 27: Arquitectura concurrente real en FreeRTOS V11.3.2 (6 tareas)
# =============================================================================
def svg_fig27():
    w, h = 1140, 620
    # 6 task cards: x positions
    tasks = [
        ("P5 · Crítica", "#be123c", "#fff1f2", "Task_WatchdogManager", "Periodo: 1 s",
         ["• Verifica pulsos de vida", "  de todas las tareas", "• Vigila stack y heap", "• Refresca IWDG (3,2 s)", "• Registra causa de reset"]),
        ("P4 · Alta", "#0f766e", "#f0fdfa", "vTaskSensors", "Periodo: 1 s",
         ["• ADS1115 (I2C1 100 kHz):", "  G_POA, T_mod, T_amb", "• Filtro mediana-3 + UV", "• Publica regs [1..4]", "• Promedia ventana 60 s"]),
        ("P3 · Media-Alta", "#1d4ed8", "#eff6ff", "vTaskModbus", "Periodo: 10 ms",
         ["• Supervisa W5500 (SPI1):", "  VERSIONR, SIPR, PHY", "• 3 sockets TCP :502", "• Sirve FC03 / FC06", "• Reset HW PB1 si falla"]),
        ("P2 · Media", "#c2410c", "#fff7ed", "vTaskInverter", "2 s/bloque (8 s)",
         ["• Maestro Modbus RTU", "  9600 8N1 (USART1)", "• 4 bloques SUN2000-L1", "• ISR TXE/TC + RTO", "• Publica regs [5..26]"]),
        ("P2 · Media", "#7e22ce", "#faf5ff", "vTaskStorage", "1 s / Log 60 s",
         ["• Drena cola SRAM2", "  (818 reg. NOLOAD)", "• FatFs microSD (SPI1)", "  archivo PVYYMMDD.CSV", "• SNTP UDP :123 (1 h)"]),
        ("P1 · Baja", "#475569", "#f8fafc", "tarea_latido", "Periodo: 500 ms",
         ["• Parpadeo LED LD3", "  (1 Hz, estado vivo)", "• Diagnóstico serial", "  USART2 VCP cada 10 s", "• Reporta heap y pila"]),
    ]

    task_svg = []
    start_x = 30
    card_w = 172
    gap = 10
    card_y = 228
    card_h = 228
    for idx, (prio, col, bg, name, per, lines) in enumerate(tasks):
        cx = start_x + idx * (card_w + gap)
        mx = cx + card_w / 2
        # vertical arrow from scheduler bus (y=198) to card top
        task_svg.append(f'<line x1="{mx}" y1="198" x2="{mx}" y2="{card_y - 4}" stroke="{col}" stroke-width="2" marker-end="url(#arr-slate)"/>')
        # card body
        task_svg.append(f'<rect x="{cx}" y="{card_y}" width="{card_w}" height="{card_h}" rx="10" fill="{bg}" stroke="{col}" stroke-width="2"/>')
        task_svg.append(f'<rect x="{cx}" y="{card_y}" width="{card_w}" height="28" rx="10" fill="{col}"/>')
        task_svg.append(f'<rect x="{cx}" y="{card_y + 16}" width="{card_w}" height="12" fill="{col}"/>')
        task_svg.append(f'<text x="{mx}" y="{card_y + 19}" text-anchor="middle" class="pill">{prio}</text>')
        task_svg.append(f'<text x="{mx}" y="{card_y + 49}" text-anchor="middle" style="font:bold 11.2px Consolas,monospace;fill:#0f172a">{name}</text>')
        task_svg.append(f'<rect x="{cx + 22}" y="{card_y + 57}" width="{card_w - 44}" height="19" rx="9" fill="#ffffff" stroke="{col}" stroke-width="1"/>')
        task_svg.append(f'<text x="{mx}" y="{card_y + 70}" text-anchor="middle" style="font:bold 10.5px Segoe UI,Arial;fill:{col}">{per}</text>')
        for li, ln in enumerate(lines):
            ly = card_y + 96 + li * 23
            task_svg.append(f'<text x="{cx + 9}" y="{ly}" style="font:10.8px Segoe UI,Arial;fill:#1e293b">{ln}</text>')
        # vertical arrow down to shared resources layer (y=490)
        task_svg.append(f'<line x1="{mx}" y1="{card_y + card_h}" x2="{mx}" y2="486" stroke="#64748b" stroke-width="1.6" stroke-dasharray="4,3" marker-end="url(#arr-slate)"/>')

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  {COMMON_DEFS}
  <rect width="{w}" height="{h}" fill="#ffffff"/>

  <!-- FASE 1: ARRANQUE PRE-SCHEDULER -->
  <rect x="20" y="16" width="1100" height="124" rx="12" fill="#f8fafc" stroke="#1e40af" stroke-width="2" stroke-dasharray="7,4"/>
  <text x="36" y="38" class="ztitle" fill="#1e3a8a">FASE 1 · SECUENCIA DE ARRANQUE PRE-SCHEDULER — main() en src/main/main.c</text>

  <!-- Step 1 -->
  <rect x="34" y="50" width="248" height="76" rx="9" fill="#eff6ff" stroke="#2563eb" stroke-width="1.8"/>
  <text x="158" y="70" text-anchor="middle" class="smb" fill="#1e3a8a">1. Reloj y Energía (80 MHz)</text>
  <text x="158" y="88" text-anchor="middle" class="sm">MSI 4 MHz + PLL (M=1, N=40, R=2)</text>
  <text x="158" y="105" text-anchor="middle" class="sm">LSE 32,768 kHz + MSIPLLEN + CSS</text>
  <text x="158" y="120" text-anchor="middle" class="sm">(respaldo automático LSI)</text>

  <line x1="282" y1="88" x2="304" y2="88" stroke="#1d4ed8" stroke-width="2.2" marker-end="url(#arr-blue)"/>

  <!-- Step 2 -->
  <rect x="308" y="50" width="256" height="76" rx="9" fill="#f0fdfa" stroke="#0f766e" stroke-width="1.8"/>
  <text x="436" y="70" text-anchor="middle" class="smb" fill="#115e59">2. Periféricos HAL Explícitos</text>
  <text x="436" y="88" text-anchor="middle" class="sm">GPIO, USART2 (115200), RTC, SPI1</text>
  <text x="436" y="105" text-anchor="middle" class="sm">I2C1 (con recuperación 9 pulsos)</text>
  <text x="436" y="120" text-anchor="middle" class="sm">ADC1 (calibrado) y USART1 (RS-485)</text>

  <line x1="564" y1="88" x2="586" y2="88" stroke="#0f766e" stroke-width="2.2" marker-end="url(#arr-teal)"/>

  <!-- Step 3 -->
  <rect x="590" y="50" width="260" height="76" rx="9" fill="#fff1f2" stroke="#be123c" stroke-width="1.8"/>
  <text x="720" y="70" text-anchor="middle" class="smb" fill="#881337">3. Seguridad y Resiliencia HW</text>
  <text x="720" y="88" text-anchor="middle" class="sm">Causa de reset (RCC-&gt;CSR)</text>
  <text x="720" y="105" text-anchor="middle" class="sm">BOR nivel 4 (~2,8 V) y PVD (~2,9 V)</text>
  <text x="720" y="120" text-anchor="middle" class="sm">Valida cola SRAM2 + inicia IWDG 3,2 s</text>

  <line x1="850" y1="88" x2="872" y2="88" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-crimson)"/>

  <!-- Step 4 -->
  <rect x="876" y="50" width="230" height="76" rx="9" fill="#fefce8" stroke="#b45309" stroke-width="1.8"/>
  <text x="991" y="70" text-anchor="middle" class="smb" fill="#78350f">4. Sincronización y Kernel</text>
  <text x="991" y="88" text-anchor="middle" class="sm">Crea xSPIMutex y mutex_red</text>
  <text x="991" y="105" text-anchor="middle" class="sm">Crea las 6 tareas (heap 20 KB)</text>
  <text x="991" y="120" text-anchor="middle" class="code" fill="#92400e">vTaskStartScheduler()</text>

  <!-- Arrow from Phase 1 to Scheduler Bar -->
  <line x1="570" y1="140" x2="570" y2="160" stroke="#0f172a" stroke-width="2.5" marker-end="url(#arr-slate)"/>

  <!-- SCHEDULER BAR -->
  <rect x="30" y="164" width="1080" height="34" rx="8" fill="#0f172a"/>
  <text x="570" y="186" text-anchor="middle" style="font:bold 13.5px Segoe UI,Arial;fill:#ffffff">FASE 2 · PLANIFICADOR PREEMPTIVO FreeRTOS V11.3.2 (Tick 1 kHz en SysTick · HAL Timebase en TIM6)</text>

  <!-- 6 CONCURRENT TASKS -->
  {"".join(task_svg)}

  <!-- SHARED RESOURCES & RESILIENCE BAR -->
  <rect x="20" y="490" width="1100" height="114" rx="12" fill="#f1f5f9" stroke="#334155" stroke-width="2"/>
  <text x="36" y="512" class="ztitle" fill="#0f172a">RECURSOS COMPARTIDOS, ARBITRAJE DE BUSES Y CAPA DE PERSISTENCIA</text>

  <rect x="34" y="523" width="256" height="68" rx="8" fill="#ffffff" stroke="#1d4ed8" stroke-width="1.6"/>
  <text x="162" y="542" text-anchor="middle" class="code" fill="#1e3a8a">xSPIMutex (plazo 500 ms)</text>
  <text x="162" y="560" text-anchor="middle" class="sm">Arbitra SPI1 entre W5500 (10 MHz)</text>
  <text x="162" y="576" text-anchor="middle" class="sm">y microSD (312,5 kHz init / 10 MHz)</text>

  <rect x="304" y="523" width="256" height="68" rx="8" fill="#ffffff" stroke="#0f766e" stroke-width="1.6"/>
  <text x="432" y="542" text-anchor="middle" class="code" fill="#115e59">mutex_red (W5500)</text>
  <text x="432" y="560" text-anchor="middle" class="sm">Serializa acceso entre Servidor Modbus</text>
  <text x="432" y="576" text-anchor="middle" class="sm">TCP (sockets 0..2) y SNTP (socket 3)</text>

  <rect x="574" y="523" width="260" height="68" rx="8" fill="#ffffff" stroke="#c2410c" stroke-width="1.6"/>
  <text x="704" y="542" text-anchor="middle" class="code" fill="#9a3412">modbus_holding_regs[100]</text>
  <text x="704" y="560" text-anchor="middle" class="sm">Instantánea atómica en sección crítica</text>
  <text x="704" y="576" text-anchor="middle" class="sm">Sensores + Inversor + Diagnóstico + PR</text>

  <rect x="848" y="523" width="258" height="68" rx="8" fill="#ffffff" stroke="#7e22ce" stroke-width="1.6"/>
  <text x="977" y="542" text-anchor="middle" class="code" fill="#581c87">Cola SRAM2 (16 KB NOLOAD)</text>
  <text x="977" y="560" text-anchor="middle" class="sm">818 registros (13,6 h) con paridad HW</text>
  <text x="977" y="576" text-anchor="middle" class="sm">PVD &lt; 2,9 V pausa escrituras microSD</text>
</svg>"""
    return svg, w, h


# =============================================================================
# FIGURA 28: Arquitectura orientada a eventos en FreeRTOS (vTaskInverter + ISR)
# =============================================================================
def svg_fig28():
    w, h = 1120, 650
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  {COMMON_DEFS}
  <rect width="{w}" height="{h}" fill="#ffffff"/>

  <!-- UPPER PLANE: FREERTOS TASK CONTEXT -->
  <rect x="20" y="16" width="1080" height="278" rx="12" fill="#eff6ff" stroke="#1d4ed8" stroke-width="2"/>
  <rect x="20" y="16" width="1080" height="32" rx="12" fill="#1e3a8a"/>
  <rect x="20" y="34" width="1080" height="14" fill="#1e3a8a"/>
  <text x="38" y="37" class="pill">PLANO DE TAREA FreeRTOS · vTaskInverter (Prioridad 2 · src/modbus/huawei_sun2000.c)</text>

  <!-- Return loop routed cleanly ALONG THE TOP of the 4 boxes (zero crossings with ISR arrows!) -->
  <path d="M 949 124 L 949 74 L 147 74 L 147 120" fill="none" stroke="#1e40af" stroke-width="2" marker-end="url(#arr-blue)"/>
  <rect x="330" y="59" width="440" height="30" rx="15" fill="#dbeafe" stroke="#2563eb" stroke-width="1.5"/>
  <text x="550" y="78" text-anchor="middle" class="code" fill="#1e3a8a">vTaskDelayUntil(&amp;ultimo, 2000 ms) · bloque = (bloque + 1) % 4</text>

  <!-- Box 1: 4-block selector -->
  <rect x="38" y="124" width="218" height="146" rx="10" fill="#ffffff" stroke="#2563eb" stroke-width="2"/>
  <text x="147" y="145" text-anchor="middle" class="smb" fill="#1e3a8a">1. Selección de Bloque (0..3)</text>
  <line x1="48" y1="152" x2="246" y2="152" stroke="#cbd5e1" stroke-width="1"/>
  <text x="50" y="172" class="code" fill="#be123c">B0: 32008 (2) Alarmas 1–2</text>
  <text x="50" y="192" class="code" fill="#0f766e">B1: 32016 (4) PV1 / PV2</text>
  <text x="50" y="212" class="code" fill="#1d4ed8">B2: 32064 (26) AC/DC/Est.</text>
  <text x="50" y="232" class="code" fill="#7e22ce">B3: 32106 (10) Energías</text>
  <text x="147" y="256" text-anchor="middle" class="sm">1 bloque c/2 s → ciclo 8 s</text>

  <line x1="256" y1="196" x2="286" y2="196" stroke="#1d4ed8" stroke-width="2.2" marker-end="url(#arr-blue)"/>

  <!-- Box 2: Build FC03 + Trigger TX -->
  <rect x="290" y="124" width="234" height="146" rx="10" fill="#ffffff" stroke="#c2410c" stroke-width="2"/>
  <text x="407" y="145" text-anchor="middle" class="smb" fill="#9a3412">2. Armado FC03 y Disparo TX</text>
  <line x1="300" y1="152" x2="514" y2="152" stroke="#cbd5e1" stroke-width="1"/>
  <text x="302" y="173" class="sm">• Trama 8 B (ID, 0x03, Dir, Qty, CRC16)</text>
  <text x="302" y="193" class="sm">• Eleva PA8 (DE/RE = HIGH)</text>
  <text x="302" y="213" class="sm">• Activa USART1-&gt;CR1 |= TXEIE</text>
  <text x="302" y="234" class="code" fill="#c2410c">ulTaskNotifyTake(100 ms)</text>
  <text x="407" y="256" text-anchor="middle" class="sm">(tarea bloqueada: 0 % CPU)</text>

  <line x1="524" y1="196" x2="554" y2="196" stroke="#0f766e" stroke-width="2.2" marker-end="url(#arr-teal)"/>

  <!-- Box 3: Wait RTO Event -->
  <rect x="558" y="124" width="224" height="146" rx="10" fill="#ffffff" stroke="#0f766e" stroke-width="2"/>
  <text x="670" y="145" text-anchor="middle" class="smb" fill="#115e59">3. Espera Evento RX (RTO)</text>
  <line x1="568" y1="152" x2="772" y2="152" stroke="#cbd5e1" stroke-width="1"/>
  <text x="570" y="174" class="sm">• PA8 ya bajado en ISR (TC)</text>
  <text x="570" y="194" class="sm">• Escucha pasiva por IRQ RXNE</text>
  <text x="570" y="215" class="code" fill="#0f766e">ulTaskNotifyTake(600 ms)</text>
  <text x="570" y="236" class="sm">• Despierta por silencio hardware</text>
  <text x="570" y="254" class="sm">  RTOF = 60 bits (~6,25 ms &gt; t3.5)</text>

  <line x1="782" y1="196" x2="812" y2="196" stroke="#15803d" stroke-width="2.2" marker-end="url(#arr-green)"/>

  <!-- Box 4: Validate & Publish -->
  <rect x="816" y="124" width="266" height="146" rx="10" fill="#ffffff" stroke="#15803d" stroke-width="2"/>
  <text x="949" y="145" text-anchor="middle" class="smb" fill="#166534">4. Validación CRC16 y Gestión</text>
  <line x1="826" y1="152" x2="1072" y2="152" stroke="#cbd5e1" stroke-width="1"/>
  <text x="828" y="172" class="smb" fill="#15803d">✓ OK:</text>
  <text x="868" y="172" class="sm">Decodifica Big-Endian → regs [5..26]</text>
  <text x="828" y="193" class="smb" fill="#b45309">⚠ 0x06 Busy:</text>
  <text x="908" y="193" class="sm">Backoff 3 s (sin contar fallo)</text>
  <text x="828" y="214" class="smb" fill="#be123c">✗ Timeout/CRC:</text>
  <text x="920" y="214" class="sm">fallos++; ≥6 → OFFLINE</text>
  <text x="828" y="234" class="sm">  y publica centinelas (0xFFFF / 0x8000)</text>
  <text x="828" y="255" class="sm">• Reporta pulso al Task_WatchdogManager</text>

  <!-- LOWER PLANE: HARDWARE ISR CONTEXT (header bar at bottom-free clean top channel!) -->
  <rect x="20" y="380" width="1080" height="214" rx="12" fill="#fff7ed" stroke="#c2410c" stroke-width="2"/>
  <rect x="20" y="562" width="1080" height="32" rx="12" fill="#9a3412"/>
  <rect x="20" y="562" width="1080" height="14" fill="#9a3412"/>
  <text x="560" y="583" text-anchor="middle" class="pill">PLANO DE INTERRUPCIÓN HARDWARE · USART1_IRQHandler (Prioridad NVIC 6 · 9600 bps 8N1)</text>

  <!-- ISR 1: TXE -->
  <rect x="38" y="398" width="234" height="148" rx="10" fill="#ffffff" stroke="#ea580c" stroke-width="1.8"/>
  <text x="155" y="419" text-anchor="middle" class="smb" fill="#9a3412">IRQ 1 · TXE (Registro vacío)</text>
  <line x1="48" y1="426" x2="262" y2="426" stroke="#fed7aa" stroke-width="1"/>
  <text x="50" y="446" class="sm">• Carga byte a byte en hardware:</text>
  <text x="50" y="466" class="code">USART1-&gt;TDR = tx_buf[pos++]</text>
  <text x="50" y="488" class="sm">• Al enviar el 8.º byte:</text>
  <text x="50" y="507" class="sm">  desactiva TXEIE y habilita</text>
  <text x="50" y="527" class="code" fill="#c2410c">TCIE (Transmisión Completa)</text>

  <line x1="272" y1="472" x2="300" y2="472" stroke="#c2410c" stroke-width="2" marker-end="url(#arr-orange)"/>

  <!-- ISR 2: TC -->
  <rect x="304" y="398" width="252" height="148" rx="10" fill="#ffffff" stroke="#be123c" stroke-width="1.8"/>
  <text x="430" y="419" text-anchor="middle" class="smb" fill="#9f1239">IRQ 2 · TC (Último bit en cable)</text>
  <line x1="314" y1="426" x2="546" y2="426" stroke="#fecdd3" stroke-width="1"/>
  <text x="316" y="446" class="smb" fill="#be123c">• Baja PA8 = LOW en &lt; 2 µs</text>
  <text x="316" y="466" class="sm">  (evita perder el 1.er byte RX)</text>
  <text x="316" y="486" class="sm">• Limpia flags ORE/FE/NE/RTO</text>
  <text x="316" y="506" class="sm">• Habilita RXNEIE | RTOIE</text>
  <text x="316" y="528" class="code" fill="#be123c">vTaskNotifyGiveFromISR()</text>

  <line x1="556" y1="472" x2="584" y2="472" stroke="#0f766e" stroke-width="2" marker-end="url(#arr-teal)"/>

  <!-- ISR 3: RXNE -->
  <rect x="588" y="398" width="234" height="148" rx="10" fill="#ffffff" stroke="#0f766e" stroke-width="1.8"/>
  <text x="705" y="419" text-anchor="middle" class="smb" fill="#115e59">IRQ 3 · RXNE (Byte recibido)</text>
  <line x1="598" y1="426" x2="812" y2="426" stroke="#99f6e4" stroke-width="1"/>
  <text x="600" y="446" class="sm">• Lee dato desde USART1-&gt;RDR</text>
  <text x="600" y="466" class="sm">• Guarda en búfer circular:</text>
  <text x="600" y="486" class="code">rx_ring[rx_head] = dato</text>
  <text x="600" y="507" class="sm">• Barrera de memoria __DMB()</text>
  <text x="600" y="527" class="sm">• Limpia errores de línea si hay</text>

  <line x1="822" y1="472" x2="850" y2="472" stroke="#15803d" stroke-width="2" marker-end="url(#arr-green)"/>

  <!-- ISR 4: RTOF -->
  <rect x="854" y="398" width="228" height="148" rx="10" fill="#ffffff" stroke="#15803d" stroke-width="1.8"/>
  <text x="968" y="419" text-anchor="middle" class="smb" fill="#166534">IRQ 4 · RTOF (Silencio &gt; t3.5)</text>
  <line x1="864" y1="426" x2="1072" y2="426" stroke="#bbf7d0" stroke-width="1"/>
  <text x="866" y="446" class="sm">• Hardware detecta 60 bits</text>
  <text x="866" y="465" class="sm">  sin actividad (~6,25 ms)</text>
  <text x="866" y="486" class="sm">• Fin exacto de trama RTU</text>
  <text x="866" y="508" class="code" fill="#15803d">vTaskNotifyGiveFromISR()</text>
  <text x="866" y="528" class="code" fill="#15803d">portYIELD_FROM_ISR()</text>

  <!-- CLEAN INTER-PLANE ARROWS IN DEDICATED WHITE CHANNEL (y=294..380) — ZERO CROSSINGS! -->
  <!-- Task 2 -> ISR 1 (enable TXEIE) -->
  <path d="M 350 270 L 350 326 L 155 326 L 155 394" fill="none" stroke="#ea580c" stroke-width="2.2" stroke-dasharray="6,3" marker-end="url(#arr-orange)"/>
  <rect x="164" y="313" width="176" height="24" rx="6" fill="#fff7ed" stroke="#ea580c" stroke-width="1.3"/>
  <text x="252" y="329" text-anchor="middle" style="font:bold 10.8px Segoe UI,Arial;fill:#9a3412">Habilita TXEIE (PA8=HIGH)</text>

  <!-- ISR 2 -> Task 2 (TX complete notify) -->
  <line x1="448" y1="398" x2="448" y2="274" stroke="#be123c" stroke-width="2.2" marker-end="url(#arr-crimson)"/>
  <rect x="372" y="325" width="152" height="24" rx="6" fill="#fff1f2" stroke="#be123c" stroke-width="1.3"/>
  <text x="448" y="341" text-anchor="middle" style="font:bold 10.8px Segoe UI,Arial;fill:#9f1239">Notifica fin TX (PA8=0)</text>

  <!-- ISR 4 -> Task 3 (RTO frame complete notify) -->
  <path d="M 968 398 L 968 336 L 670 336 L 670 274" fill="none" stroke="#15803d" stroke-width="2.3" marker-end="url(#arr-green)"/>
  <rect x="706" y="323" width="228" height="25" rx="6" fill="#f0fdf4" stroke="#15803d" stroke-width="1.4"/>
  <text x="820" y="339" text-anchor="middle" style="font:bold 10.8px Segoe UI,Arial;fill:#166534">Notifica trama completa (RTO &gt; t3.5)</text>

  <!-- Clean footer bar -->
  <rect x="20" y="606" width="1080" height="30" rx="7" fill="#f8fafc" stroke="#94a3b8" stroke-width="1"/>
  <text x="560" y="625" text-anchor="middle" style="font:11.2px Segoe UI,Arial;fill:#1e3a8a">Mientras vTaskInverter permanece bloqueada en ulTaskNotifyTake() o vTaskDelayUntil(), el kernel ejecuta libremente vTaskSensors (P4), vTaskModbus (P3) y vTaskStorage (P2).</text>
</svg>"""
    return svg, w, h


# =============================================================================
# FIGURA 31: Mapa de registros Modbus del Huawei SUN2000 (Manual V3.0, 2025)
# =============================================================================
def svg_fig31():
    w, h = 1120, 610
    rows = [
        # (block_label, color, bg, regs_list)
        # Each reg: (addr, name, dtype, qty, gain, unit, notes)
        ("Bloque 0 · Alarmas (32008, Qty 2)", "#be123c", "#fff1f2", [
            ("32008", "Alarm 1", "Bitfield16 (U16)", "1", "1", "Máscara", "Bit 7: Pérdida red (2032) · Bit 8: Subtensión (2033) · Bit 9: Sobretensión (2034)"),
            ("32009", "Alarm 2", "Bitfield16 (U16)", "1", "1", "Máscara", "Bit 2: Bajo aislamiento (2062) · Bit 3: Sobretemp. (2063) · Bit 4: Falla disp. (2064)"),
        ]),
        ("Bloque 1 · Cadenas FV (32016, Qty 4)", "#0f766e", "#f0fdfa", [
            ("32016 / 32017", "PV1 Voltaje / Corriente", "I16 / I16", "1 + 1", "10 / 100", "V / A", "Cadena FV 1 (MPPT 1) — formato Big-Endian con signo"),
            ("32018 / 32019", "PV2 Voltaje / Corriente", "I16 / I16", "1 + 1", "10 / 100", "V / A", "Cadena FV 2 (MPPT 2) — formato Big-Endian con signo"),
        ]),
        ("Bloque 2 · Operación DC/AC y Estado (32064..32089, Qty 26)", "#1d4ed8", "#eff6ff", [
            ("32064", "Potencia entrada DC (P_DC)", "I32", "2", "1000", "kW (W)", "Entero bruto directo en vatios (W); ÷ 1000 para kW"),
            ("32066 / 32069", "Tensión de red AC (V_AC)", "U16", "1", "10", "V", "32066: Tensión red L/N en V3.0 (32069: Fase A / firmware legado L1)"),
            ("32072", "Corriente de red AC (I_AC)", "I32", "2", "1000", "A", "Corriente Fase A; en salida monofásica L/N es corriente de red"),
            ("32080", "Potencia activa AC (P_AC)", "I32", "2", "1000", "kW (W)", "Potencia inyectada a red (base para cálculo de Performance Ratio)"),
            ("32085", "Frecuencia de red", "U16", "1", "100", "Hz", "Nominal 50,00 Hz en red eléctrica boliviana"),
            ("32087", "Temperatura interna", "I16", "1", "10", "°C", "Sensor térmico interno del inversor SUN2000"),
            ("32089", "Estado del dispositivo", "U16 (E16)", "1", "1", "Código", "0x0000 Standby · 0x0200 On-grid · 0x0300 Shutdown: fault"),
        ]),
        ("Bloque 3 · Energía Acumulada (32106..32115, Qty 10)", "#7e22ce", "#faf5ff", [
            ("32106", "Energía total acumulada", "U32", "2", "100", "kWh", "Contador histórico no volátil de generación acumulada (E_total)"),
            ("32114", "Energía diaria generada", "U32", "2", "100", "kWh", "Energía generada durante la jornada en curso (E_today)"),
        ]),
    ]

    # Columns x positions: total width 1080 (from x=20 to 1100)
    col_x = [20, 145, 345, 470, 530, 610, 685, 1100]
    headers = ["Dirección", "Señal / Variable", "Tipo", "Cant.", "Ganancia", "Unidad", "Descripción y Notas (Manual Huawei V3.0, 2025)"]

    parts = []
    # Table header
    y = 18
    parts.append(f'<rect x="20" y="{y}" width="1080" height="34" rx="6" fill="#1e3a8a"/>')
    for ci, title in enumerate(headers):
        cx = (col_x[ci] + col_x[ci + 1]) / 2 if ci in (0, 2, 3, 4, 5) else col_x[ci] + 10
        anchor = "middle" if ci in (0, 2, 3, 4, 5) else "start"
        parts.append(f'<text x="{cx}" y="{y + 22}" text-anchor="{anchor}" class="th">{title}</text>')
    y += 38

    for blabel, col, bg, rlist in rows:
        # Block subheader band
        parts.append(f'<rect x="20" y="{y}" width="1080" height="25" rx="4" fill="{col}"/>')
        parts.append(f'<text x="32" y="{y + 17}" style="font:bold 11.8px Segoe UI,Arial;fill:#ffffff">{blabel} — Lectura FC03 (Read Holding Registers)</text>')
        y += 27
        for ri, (addr, name, dtype, qty, gain, unit, note) in enumerate(rlist):
            row_h = 31
            fill = bg if ri % 2 == 0 else "#ffffff"
            parts.append(f'<rect x="20" y="{y}" width="1080" height="{row_h}" fill="{fill}" stroke="#cbd5e1" stroke-width="0.8"/>')
            vals = [addr, name, dtype, qty, gain, unit, note]
            for ci, val in enumerate(vals):
                if ci in (0, 2, 3, 4, 5):
                    cx = (col_x[ci] + col_x[ci + 1]) / 2
                    anchor = "middle"
                else:
                    cx = col_x[ci] + 8
                    anchor = "start"
                cls = "tdc" if ci == 0 else "td"
                parts.append(f'<text x="{cx}" y="{y + 20}" text-anchor="{anchor}" class="{cls}">{val}</text>')
            # subtle vertical dividers
            for vx in col_x[1:-1]:
                parts.append(f'<line x1="{vx}" y1="{y}" x2="{vx}" y2="{y + row_h}" stroke="#e2e8f0" stroke-width="0.8"/>')
            y += row_h
        y += 6

    # Bottom verification footer note inside diagram frame
    parts.append(f'<rect x="20" y="{y}" width="1080" height="28" rx="6" fill="#f8fafc" stroke="#94a3b8" stroke-width="1"/>')
    parts.append(f'<text x="560" y="{y + 18}" text-anchor="middle" style="font:11px Segoe UI,Arial;fill:#334155">Protocolo RS-485 Modbus RTU (9600 bps, 8N1, Big-Endian) · Sondeo rotativo de 4 bloques cada 2 s (ciclo completo = 8 s) · Sin sobrecargar el bus del inversor</text>')
    h = y + 40

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  {COMMON_DEFS}
  <rect width="{w}" height="{h}" fill="#ffffff"/>
  {"".join(parts)}
</svg>"""
    return svg, w, h


# =============================================================================
# FIGURA 40: Entorno VS Code + CMake + Ninja + GCC ARM (reemplaza STM32CubeMX)
# =============================================================================
def svg_fig40():
    w, h = 1140, 500
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  {COMMON_DEFS}
  <rect width="{w}" height="{h}" fill="#ffffff"/>

  <!-- Outer VS Code Workspace Frame -->
  <rect x="18" y="16" width="1104" height="468" rx="12" fill="#f8fafc" stroke="#1e293b" stroke-width="2"/>
  <rect x="18" y="16" width="1104" height="36" rx="12" fill="#1e293b"/>
  <rect x="18" y="38" width="1104" height="14" fill="#1e293b"/>
  <circle cx="40" cy="34" r="6" fill="#ef4444"/>
  <circle cx="58" cy="34" r="6" fill="#f59e0b"/>
  <circle cx="76" cy="34" r="6" fill="#22c55e"/>
  <text x="100" y="39" style="font:bold 12.5px Segoe UI,Arial;fill:#f8fafc">Visual Studio Code · proy-grado-umsa/firmware — Flujo de Compilación CMake + Ninja + GCC ARM (Sin STM32CubeMX)</text>

  <!-- COLUMN 1: CONFIGURATION & PRESETS -->
  <rect x="36" y="70" width="332" height="332" rx="10" fill="#0f172a" stroke="#334155" stroke-width="1.8"/>
  <rect x="36" y="70" width="332" height="30" rx="10" fill="#1d4ed8"/>
  <rect x="36" y="88" width="332" height="12" fill="#1d4ed8"/>
  <text x="202" y="90" text-anchor="middle" class="pill">1. Presets y Toolchain (CMake)</text>

  <text x="50" y="122" class="codeb">CMakePresets.json</text>
  <text x="50" y="142" class="codew">• generator: <tspan fill="#86efac">"Ninja"</tspan></text>
  <text x="50" y="160" class="codew">• toolchain: <tspan fill="#fde68a">gcc-arm-none-eabi.cmake</tspan></text>
  <text x="50" y="178" class="codew">• perfiles:  <tspan fill="#93c5fd">Debug (-Og -g3)</tspan> / <tspan fill="#86efac">Release (-Os)</tspan></text>

  <line x1="48" y1="194" x2="356" y2="194" stroke="#334155" stroke-width="1"/>
  <text x="50" y="214" class="codeb">CMakeLists.txt (C11 · arm-none-eabi-gcc 14.3)</text>
  <text x="50" y="234" class="codeg">-mcpu=cortex-m4 -mthumb</text>
  <text x="50" y="252" class="codeg">-mfpu=fpv4-sp-d16 -mfloat-abi=hard</text>
  <text x="50" y="270" class="codew">-Wall -Wextra -ffunction-sections</text>
  <text x="50" y="288" class="codew">-DSTM32L432xx -DUSE_HAL_DRIVER</text>

  <line x1="48" y1="304" x2="356" y2="304" stroke="#334155" stroke-width="1"/>
  <text x="50" y="324" class="codeb">STM32L432KCUX_FLASH.ld</text>
  <text x="50" y="344" class="codew">FLASH : 256 KB @ 0x08000000</text>
  <text x="50" y="362" class="codew">SRAM1 :  48 KB @ 0x20000000 (heap 20 KB)</text>
  <text x="50" y="380" class="codey">SRAM2 :  16 KB @ 0x10000000 (NOLOAD)</text>

  <!-- Arrow 1 -> 2 -->
  <line x1="368" y1="236" x2="400" y2="236" stroke="#1d4ed8" stroke-width="2.5" marker-end="url(#arr-blue)"/>

  <!-- COLUMN 2: EXPLICIT HAL / MSP CODE -->
  <rect x="404" y="70" width="342" height="332" rx="10" fill="#ffffff" stroke="#0f766e" stroke-width="2"/>
  <rect x="404" y="70" width="342" height="30" rx="10" fill="#0f766e"/>
  <rect x="404" y="88" width="342" height="12" fill="#0f766e"/>
  <text x="575" y="90" text-anchor="middle" class="pill">2. Configuración Explícita HAL / MSP</text>

  <rect x="418" y="114" width="314" height="60" rx="8" fill="#f0fdfa" stroke="#0f766e" stroke-width="1.3"/>
  <text x="430" y="133" class="code" fill="#115e59">src/main/main.c</text>
  <text x="430" y="150" class="sm">SystemClock_Config() → 80 MHz (MSI+PLL+LSE)</text>
  <text x="430" y="166" class="sm">MX_GPIO / I2C1 / SPI1 / USART1 / ADC1 / IWDG</text>

  <rect x="418" y="184" width="314" height="60" rx="8" fill="#eff6ff" stroke="#2563eb" stroke-width="1.3"/>
  <text x="430" y="203" class="code" fill="#1e3a8a">src/main/stm32l4xx_hal_msp.c</text>
  <text x="430" y="220" class="sm">AF4: I2C1 (PA9/PA10) · AF5: SPI1 (PA1/PB4/PB5)</text>
  <text x="430" y="236" class="sm">AF7: USART1 (PB6/PB7) y USART2 · NVIC Prio 6</text>

  <rect x="418" y="254" width="314" height="60" rx="8" fill="#fff7ed" stroke="#c2410c" stroke-width="1.3"/>
  <text x="430" y="273" class="code" fill="#9a3412">include/config.h · FreeRTOSConfig.h</text>
  <text x="430" y="290" class="sm">Constantes metrológicas (S=65,3 µV, GTP-SG 3,0075 V)</text>
  <text x="430" y="306" class="sm">Red estática, Modbus TCP :502, RTU ID 1, prioridades</text>

  <rect x="418" y="324" width="314" height="64" rx="8" fill="#faf5ff" stroke="#7e22ce" stroke-width="1.3"/>
  <text x="430" y="343" class="code" fill="#581c87">Bibliotecas enlazadas (lib/)</text>
  <text x="430" y="360" class="sm">STM32L4 HAL · CMSIS · FreeRTOS V11.3.2</text>
  <text x="430" y="376" class="sm">WIZnet ioLibrary_Driver · ChaN FatFs R0.15a</text>

  <!-- Arrow 2 -> 3 -->
  <line x1="746" y1="236" x2="778" y2="236" stroke="#0f766e" stroke-width="2.5" marker-end="url(#arr-teal)"/>

  <!-- COLUMN 3: ARTIFACTS, FLASH & DEBUG -->
  <rect x="782" y="70" width="322" height="332" rx="10" fill="#ffffff" stroke="#7e22ce" stroke-width="2"/>
  <rect x="782" y="70" width="322" height="30" rx="10" fill="#7e22ce"/>
  <rect x="782" y="88" width="322" height="12" fill="#7e22ce"/>
  <text x="943" y="90" text-anchor="middle" class="pill">3. Binarios, Flash SWD y Depuración</text>

  <rect x="796" y="114" width="294" height="92" rx="8" fill="#f0fdf4" stroke="#15803d" stroke-width="1.5"/>
  <text x="808" y="133" class="code" fill="#166534">build/Release/nodo_pv.{{elf,hex,bin}}</text>
  <text x="808" y="152" class="sm">• Compilación limpia: 0 errores / 0 advertencias</text>
  <text x="808" y="170" class="smb" fill="#166534">• Flash: 56,9 KB / 256 KB (21,7 %)</text>
  <text x="808" y="188" class="smb" fill="#166534">• SRAM1: 25,6 KB / 48 KB (52,2 %) + 16 KB SRAM2</text>

  <rect x="796" y="218" width="294" height="80" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.4"/>
  <text x="808" y="237" class="code" fill="#1e3a8a">.vscode/launch.json (Cortex-Debug)</text>
  <text x="808" y="256" class="sm">• Grabación SWD vía OpenOCD + ST-LINK/V2-1</text>
  <text x="808" y="274" class="sm">• Breakpoints HW, registros periféricos SVD</text>
  <text x="808" y="290" class="sm">• IWDG congelado en Debug (__HAL_DBGMCU)</text>

  <rect x="796" y="310" width="294" height="78" rx="8" fill="#fff7ed" stroke="#c2410c" stroke-width="1.4"/>
  <text x="808" y="329" class="code" fill="#9a3412">Consola y Pruebas Unitarias</text>
  <text x="808" y="348" class="sm">• Telemetría serie USART2 VCP (115200 bps)</text>
  <text x="808" y="366" class="sm">• Módulo processing.c puro (tests en PC)</text>
  <text x="808" y="381" class="sm">• Control de versiones reproducible en Git</text>

  <!-- Bottom CLI command strip -->
  <rect x="36" y="418" width="1068" height="48" rx="8" fill="#0f172a"/>
  <text x="54" y="438" class="codec">$ Comandos reproducibles en terminal integrada de VS Code:</text>
  <text x="54" y="456" class="codeg">cmake --preset Release &amp;&amp; cmake --build --preset Release   |   openocd -f interface/stlink.cfg -f target/stm32l4x.cfg -c "program build/Release/nodo_pv.elf verify reset exit"</text>
</svg>"""
    return svg, w, h


# =============================================================================
# FIGURA 41: Estructura modular real del repositorio firmware/ en VS Code
# =============================================================================
def svg_fig41():
    w, h = 1180, 588
    left_lines = [
        ("folder", 0, "firmware/", "Raíz del proyecto embebido (VS Code + CMake)"),
        ("file",   1, "CMakeLists.txt", "Targets, flags C11 y enlaces HAL/RTOS"),
        ("file",   1, "CMakePresets.json", "Perfiles Ninja Debug / Release"),
        ("file",   1, "STM32L432KCUX_FLASH.ld", "Linker: Flash 256 KB, SRAM1 48 KB, SRAM2 16 KB"),
        ("folder", 1, ".vscode/", "Entorno del editor y depuración SWD"),
        ("file",   2, "launch.json / settings.json", "Cortex-Debug + OpenOCD + ST-LINK"),
        ("folder", 1, "cmake/", "Toolchain cruzado"),
        ("file",   2, "gcc-arm-none-eabi.cmake", "Compilador arm-none-eabi-gcc 14.3"),
        ("folder", 1, "include/", "Cabeceras y parámetros centralizados"),
        ("file",   2, "config.h", "Pines, IP, constantes SP Lite2 y GTP-SG"),
        ("file",   2, "FreeRTOSConfig.h", "Tick 1 kHz, heap 20 KB, 6 prioridades"),
        ("file",   2, "ffconf.h / stm32l4xx_hal_conf.h", "Configuración FatFs y drivers HAL"),
        ("file",   2, "*.h (ads1115, huawei_sun2000...)", "Interfaces públicas de los 9 módulos"),
        ("folder", 1, "lib/", "Bibliotecas de terceros versionadas"),
        ("file",   2, "FreeRTOS/ (V11.3.2)", "Kernel RTOS (puerto Cortex-M4F)"),
        ("file",   2, "ioLibrary_Driver/", "Driver WIZnet W5500 (TCP/UDP)"),
        ("file",   2, "fatfs/ (R0.15a)", "Sistema de archivos FAT para microSD"),
        ("file",   2, "stm32l4xx-hal-driver/ + cmsis/", "HAL oficial ST y núcleos CMSIS"),
        ("folder", 1, "docs/", "CONEXIONES, TAREAS, RESILIENCIA"),
    ]

    right_lines = [
        ("folder", 0, "src/", "Código fuente modular en C11 (9 dominios)"),
        ("folder", 1, "main/", "Arranque, reloj 80 MHz, HAL/MSP e IRQ"),
        ("file",   2, "main.c", "SystemClock_Config, MX_*_Init, tareas"),
        ("file",   2, "stm32l4xx_hal_msp.c / _it.c", "Pines AF, relojes periféricos y vectores IRQ"),
        ("file",   2, "stm32l4xx_hal_timebase_tim.c", "Base de tiempo HAL en TIM6 (libera SysTick)"),
        ("folder", 1, "sensors/", "Adquisición analógica de campo"),
        ("file",   2, "ads1115.c / sensors.c", "vTaskSensors (1 s): G_POA, T_mod, T_amb, UV"),
        ("folder", 1, "processing/", "Matemática metrológica pura (sin HAL)"),
        ("file",   2, "processing.c", "GTP-SG 0..3,0075 V, Callendar-Van Dusen, PR"),
        ("folder", 1, "modbus/", "Pasarela Modbus RTU maestro + TCP servidor"),
        ("file",   2, "huawei_sun2000.c", "vTaskInverter (4 bloques) + ISR TXE/TC/RTO"),
        ("file",   2, "modbus_server.c", "Servidor TCP :502 (3 sockets, 100 regs)"),
        ("folder", 1, "network/", "Supervisión y autocuración Ethernet"),
        ("file",   2, "network.c", "vTaskModbus: W5500, MAC desde UID, reset PB1"),
        ("folder", 1, "datalogger/", "Almacenamiento local tolerante a cortes"),
        ("file",   2, "cola_sram2.c, sd_logger.c, sd_spi.c", "Cola SRAM2 (818) + FatFs PVYYMMDD.CSV"),
        ("folder", 1, "resilience/  y  timesync/", "Supervisión 24/7 y hora local UTC−4"),
        ("file",   2, "resilience.c / rtc_sntp.c", "IWDG 3,2 s, BOR4, PVD 2,9 V y cliente SNTP"),
        ("folder", 1, "utils/", "spi1_bus.c (xSPIMutex), estado_sistema, log"),
    ]

    def render_col(items, x0, y0, col_w):
        out = []
        y = y0
        for kind, indent, name, desc in items:
            ix = x0 + 14 + indent * 16
            if kind == "folder":
                out.append(f'<rect x="{ix}" y="{y - 10}" width="13" height="10" rx="2" fill="#f59e0b"/>')
                out.append(f'<rect x="{ix}" y="{y - 12}" width="6" height="3" rx="1" fill="#d97706"/>')
                out.append(f'<text x="{ix + 18}" y="{y}" style="font:bold 11.6px Consolas,monospace;fill:#fde68a">{name}</text>')
            else:
                out.append(f'<rect x="{ix + 2}" y="{y - 10}" width="9" height="11" rx="1.5" fill="#60a5fa"/>')
                out.append(f'<text x="{ix + 16}" y="{y}" style="font:11.1px Consolas,monospace;fill:#e2e8f0">{name}</text>')
            out.append(f'<text x="{x0 + col_w - 12}" y="{y}" text-anchor="end" style="font:10.5px Segoe UI,Arial;fill:#94a3b8">{desc}</text>')
            y += 24
        return "".join(out)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  {COMMON_DEFS}
  <rect width="{w}" height="{h}" fill="#ffffff"/>

  <!-- Dark VS Code Explorer Card -->
  <rect x="16" y="14" width="1148" height="560" rx="12" fill="#0f172a" stroke="#334155" stroke-width="2"/>
  <rect x="16" y="14" width="1148" height="34" rx="12" fill="#1e293b"/>
  <rect x="16" y="36" width="1148" height="12" fill="#1e293b"/>
  <circle cx="38" cy="31" r="5.5" fill="#ef4444"/>
  <circle cx="55" cy="31" r="5.5" fill="#f59e0b"/>
  <circle cx="72" cy="31" r="5.5" fill="#22c55e"/>
  <text x="94" y="36" style="font:bold 12.2px Segoe UI,Arial;fill:#f8fafc">EXPLORADOR · PROY-GRADO-UMSA / FIRMWARE (Estructura modular real en VS Code)</text>

  <!-- Left panel: Build, Include, Lib -->
  <rect x="30" y="60" width="552" height="500" rx="8" fill="#111827" stroke="#334155" stroke-width="1.2"/>
  <rect x="30" y="60" width="552" height="24" rx="8" fill="#1e3a8a"/>
  <rect x="30" y="74" width="552" height="10" fill="#1e3a8a"/>
  <text x="44" y="77" style="font:bold 11px Segoe UI,Arial;fill:#ffffff">CONFIGURACIÓN CMake, CABECERAS (include/) Y BIBLIOTECAS (lib/)</text>
  {render_col(left_lines, 30, 104, 552)}

  <!-- Right panel: src/ modules -->
  <rect x="598" y="60" width="552" height="500" rx="8" fill="#111827" stroke="#334155" stroke-width="1.2"/>
  <rect x="598" y="60" width="552" height="24" rx="8" fill="#0f766e"/>
  <rect x="598" y="74" width="552" height="10" fill="#0f766e"/>
  <text x="612" y="77" style="font:bold 11px Segoe UI,Arial;fill:#ffffff">CÓDIGO FUENTE MODULAR POR DOMINIO FUNCIONAL (src/)</text>
  {render_col(right_lines, 598, 104, 552)}
</svg>"""
    return svg, w, h


def main():
    jobs = [
        ("Fig27_Flujo_FreeRTOS.png", svg_fig27),
        ("Fig28_Tarea_Inversor_RTU_FreeRTOS.png", svg_fig28),
        ("Fig31_Mapa_Registros_Huawei.png", svg_fig31),
        ("Fig40_Entorno_VSCode_CMake.png", svg_fig40),
        ("Fig41_Estructura_Firmware_VSCode.png", svg_fig41),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        for fname, fn in jobs:
            svg_str, w, h = fn()
            render_svg_to_png(svg_str, os.path.join(FIG_DIR, fname), w, h, tmp)
    print("ALL 5 FreeRTOS / Huawei / VS Code diagrams generated successfully!")


if __name__ == "__main__":
    main()

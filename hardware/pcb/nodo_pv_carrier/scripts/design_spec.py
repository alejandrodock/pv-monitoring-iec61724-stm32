#!/usr/bin/env python3
"""
Master Design Specification (Single Source of Truth for Schematic, PCB, DRC, and BOM)
Nodo Embebido de Monitoreo Fotovoltaico Industrial — Carrier Board (NUCLEO-L432KC)
Rev 3.0 — Compacta Hibrida SMD/THT Industrial IP65 (125.0 x 85.0 mm)
  - 11 componentes pasivos/activos en SMD en stock en La Paz (Sawers/EPY/Patzitec/Ardunel):
    AMS1117-3.3 (SOT-223), SS14/SS34 (SMA), 7x resistencias 1206 1%, 2x capacitores 100nF 1206
    montados en cara inferior B.Cu (cero perforaciones, cero vias extra, holgura inter-pad >= 1.10 mm).
  - Calibrada exactamente al transmisor real Greisinger GTP-SG (0...4 V, -50...+150 C, 3 hilos):
    divisor SMD 1206 1% de 3.3 kOhm / 10 kOhm (0..4.0 V -> 0..3.0075 V; seguro ante sonda abierta >4.5 V).
"""

from dataclasses import dataclass
from typing import Dict, List

BOARD_W = 125.0
BOARD_H = 90.0
BOARD_ORIGIN_X = 50.0  # Centered nicely on A4 landscape (297 x 210 mm)
BOARD_ORIGIN_Y = 50.0

POWER_NETS = {
    "GND",
    "+5V", "+5V_SCHOTTKY", "+5V_MCU",
    "+3.3V",
    "+12V",
    "-12V",
}

SIGNAL_TRACK_WIDTH = 1.0
POWER_TRACK_WIDTH = 1.35   # Strictly within 1.2 mm - 1.5 mm requirement
GND_TRACK_WIDTH = 1.4      # Strictly within 1.2 mm - 1.5 mm requirement
MIN_CLEARANCE = 1.0        # Strictly >= 1.0 mm (only intra-footprint 2.54mm THT pads 0.54mm)
VIA_OD = 2.0
VIA_DRILL = 0.7


@dataclass
class Component:
    ref: str
    symbol: str           # symbol name inside pv_node.kicad_sym
    value: str
    footprint: str        # footprint name inside pv_node.pretty
    pins: Dict[str, str]  # pin_number -> net_name ("NC" for explicit no-connect)
    block: str            # functional block for schematic & BOM grouping
    bom_desc: str
    bom_spec: str
    in_bom: bool = True
    dnp: bool = False


def get_components() -> List[Component]:
    comps: List[Component] = [
        # ---------------- POWER SUPPLY (TRACO TMP 15512C + LDO AMS1117-3.3 SMD) ----------------
        Component(
            "J_PWR_IN", "Conn_01x05", "TMP15512C_IN", "TermBlock_1x05_P5.08mm_THT_2mm",
            {"1": "-12V", "2": "GND", "3": "+12V", "4": "GND", "5": "+5V"},
            "POWER", "Bornera tornillo 5 pines paso 5.08 mm THT",
            "Entrada DC TRACO TMP 15512C (OCP y filtrado internos): 1:-12V | 2:GND | 3:+12V | 4:GND | 5:+5V"
        ),
        Component(
            "C1", "C_Polarized", "470uF/16V", "CP_Radial_D8.0mm_P3.50mm_THT_2mm",
            {"1": "+5V", "2": "GND"},
            "POWER", "Capacitor electrolitico 470 uF / 16 V radial THT",
            "Entrada LDO U1 + reserva hold-up PVD STM32 en +5V (diam. 8 mm, paso 3.5 mm, stock Murillo)"
        ),
        Component(
            "D1", "D_Schottky", "SS14", "D_SMA_SMD_BCu",
            {"1": "+5V_SCHOTTKY", "2": "+5V"},
            "POWER", "Diodo Schottky SMD SS14 (o SS34) encapsulado SMA (DO-214AC)",
            "Aislamiento +5V hacia NUCLEO CN4-4 anti-retorno USB (40V 1A/3A, stock Sawers/EPY La Paz)"
        ),
        Component(
            "J_5V_MCU", "Conn_01x02", "JUMPER_5V_MCU", "PinHeader_1x02_P2.54mm_THT_2mm",
            {"1": "+5V_SCHOTTKY", "2": "+5V_MCU"},
            "POWER", "Header macho 1x2 paso 2.54 mm + shunt THT",
            "RETIRAR al programar por USB ST-LINK; INSTALAR en operacion campo"
        ),
        Component(
            "U1", "LD1117V33", "AMS1117-3.3", "SOT-223-3_AMS1117_BCu",
            {"1": "GND", "2": "+3.3V", "3": "+5V"},
            "POWER", "Regulador lineal LDO SMD AMS1117-3.3 (800 mA, SOT-223)",
            "Pin1=GND, Pin2/TAB=+3.3V (pad termico ampliado B.Cu), Pin3=+5V; stock Patzitec/Sawers/EPY/Ardunel"
        ),
        Component(
            "C4", "C_Polarized", "100uF/16V", "CP_Radial_D8.0mm_P3.50mm_THT_2mm",
            {"1": "+3.3V", "2": "GND"},
            "POWER", "Capacitor electrolitico 100 uF / 16 V radial THT",
            "Salida LDO U1 (+3.3V, obligatorio por estabilidad AMS1117), diam. 8 mm, paso 3.5 mm"
        ),
        Component(
            "C5", "C", "100nF", "C_1206_SMD_BCu",
            {"1": "+3.3V", "2": "GND"},
            "POWER", "Capacitor ceramico SMD 1206 100 nF / 50 V X7R",
            "Desacoplo HF salida LDO U1 (+3.3V), cara inferior B.Cu (stock Sawers/EPY La Paz)"
        ),
        Component(
            "R_LED2", "R", "470R", "R_1206_SMD_BCu",
            {"1": "+3.3V", "2": "LED2_A"},
            "POWER", "Resistencia SMD 1206 470 Ohm 1% 1/4 W",
            "Limitadora LED indicador +3.3V (~3 mA), cara inferior B.Cu (stock Sawers/EPY/Ardunel)"
        ),
        Component(
            "LED2", "LED", "PWR_3V3", "LED_D5.0mm_Green_THT_2mm",
            {"1": "GND", "2": "LED2_A"},
            "POWER", "LED 5 mm Verde THT (visible al abrir gabinete IP65)",
            "Indicador presencia riel +3.3V del LDO externo (Pin1=K a GND)"
        ),

        # ---------------- MCU: NUCLEO-L432KC ----------------
        Component(
            "U2", "NUCLEO-L432KC", "NUCLEO-L432KC", "Module_NUCLEO_L432KC_THT_2mm",
            {
                # CN4 (left column, 1 bottom -> 15 top)
                "1": "NC",           # VIN
                "2": "GND",          # GND
                "3": "NC",           # NRST
                "4": "+5V_MCU",      # +5V via D1 + J_5V_MCU
                "5": "NC",           # PA2 VCP TX
                "6": "GPIO_PA7",     # PA7 -> EXP GPIO
                "7": "NC",           # PA6 NC OBLIGATORIO (SB16->PB7)
                "8": "NC",           # PA5 NC OBLIGATORIO (SB18->PB6)
                "9": "W5500_CS",     # PA4 -> USR-ES1 J1-5 SCSn
                "10": "GPIO_PA3",    # PA3 -> EXP GPIO
                "11": "SPI1_SCK",    # PA1 -> USR-ES1 J1-4 + microSD SCK
                "12": "ADC_UV_PA0",  # PA0 -> UV/Aux ADC1_IN5
                "13": "NC",          # AREF
                "14": "NC",          # +3V3 NC OBLIGATORIO (aislado de LDO)
                "15": "NC",          # PB3 LD3 interno
                # CN3 (right column, 16=CN3-1 bottom -> 30=CN3-15 top)
                "16": "I2C1_SCL",    # PA9 (D1)
                "17": "I2C1_SDA",    # PA10 (D0)
                "18": "NC",          # NRST
                "19": "GND",         # GND
                "20": "GPIO_PA12",   # PA12 (D2) -> EXP GPIO
                "21": "SD_CS",       # PB0 (D3) -> microSD CS
                "22": "USART1_RX",   # PB7 (D4) -> MAX3485 RO
                "23": "USART1_TX",   # PB6 (D5) -> MAX3485 DI
                "24": "W5500_RST",   # PB1 (D6) -> USR-ES1 J2-5 RSTn
                "25": "NC",          # PC14 (D7) LSE NC OBLIGATORIO
                "26": "NC",          # PC15 (D8) LSE NC OBLIGATORIO
                "27": "RS485_DE_RE", # PA8 (D9) -> MAX3485 DE + /RE
                "28": "GPIO_PA11",   # PA11 (D10) -> EXP GPIO
                "29": "SPI1_MOSI",   # PB5 (D11) -> USR-ES1 J1-3 + microSD MOSI
                "30": "SPI1_MISO",   # PB4 (D12) -> USR-ES1 J2-6 + microSD MISO
            },
            "MCU", "2x Headers hembra 1x15 paso 2.54 mm (sep. 15.24 mm) THT",
            "Zocalo para ST NUCLEO-L432KC (UM1956); PA5/PA6/PC14/PC15/+3V3 NC"
        ),

        # ---------------- OLED BORNERA (TAPA IP65 — Pull-ups I2C1 integradas en ADS1115 y OLED) ----------------
        Component(
            "J_OLED", "OLED_096_SSD1306", "OLED_EXT_1x4", "TermBlock_1x04_P5.08mm_THT_2mm",
            {"1": "+3.3V", "2": "GND", "3": "I2C1_SCL", "4": "I2C1_SDA"},
            "I2C_OLED", "Bornera tornillo 4 pines paso 5.08 mm THT (cable a OLED tapa IP65)",
            "ORDEN VERIFICADO: 1:VCC(+3.3V) | 2:GND | 3:SCL(PA9) | 4:SDA(PA10), OLED 0.96 in 0x3C (pull-ups integradas en ADS1115 y OLED)"
        ),

        # ---------------- ETHERNET USR-ES1 (W5500) ----------------
        Component(
            "U5", "USR-ES1_W5500", "USR-ES1_W5500", "Module_USR_ES1_W5500_THT_2mm",
            {
                # J1 (left row, pin 1 front near RJ45 -> pin 6 rear)
                "1": "GND",        # J1-1 GND
                "2": "GND",        # J1-2 GND
                "3": "SPI1_MOSI",  # J1-3 MOSI (PB5)
                "4": "SPI1_SCK",   # J1-4 SCLK (PA1)
                "5": "W5500_CS",   # J1-5 SCSn (PA4)
                "6": "NC",         # J1-6 INTn NC
                # J2 (right row, pin 7=J2-1 front near RJ45 -> pin 12=J2-6 rear)
                "7": "GND",        # J2-1 GND
                "8": "+3.3V",      # J2-2 3.3V
                "9": "+3.3V",      # J2-3 3.3V
                "10": "NC",        # J2-4 NC
                "11": "W5500_RST", # J2-5 RSTn (PB1)
                "12": "SPI1_MISO", # J2-6 MISO (PB4)
            },
            "ETHERNET", "2x Headers hembra 1x6 paso 2.54 mm (sep. 20.32 mm) THT",
            "Zocalo modulo USR-ES1 (W5500, WIZ820io); boca RJ45 orientada al borde inferior"
        ),
        Component(
            "C11", "C_Polarized", "100uF/16V", "CP_Radial_D8.0mm_P3.50mm_THT_2mm",
            {"1": "+3.3V", "2": "GND"},
            "ETHERNET", "Capacitor electrolitico 100 uF / 16 V radial THT",
            "Reserva local de picos TX (>200 mA) junto a USR-ES1 J2-2/J2-3"
        ),

        # ---------------- microSD SPI 3.3V ----------------
        Component(
            "J_SD", "microSD_SPI_3V3", "microSD_SPI_3V3", "Module_microSD_1x06_THT_2mm",
            {
                "1": "SD_CS",      # PB0
                "2": "SPI1_SCK",   # PA1
                "3": "SPI1_MOSI",  # PB5
                "4": "SPI1_MISO",  # PB4
                "5": "+3.3V",
                "6": "GND",
            },
            "STORAGE", "Header hembra 1x6 paso 2.54 mm THT (para lector microSD 3.3V)",
            "1:CS(PB0) 2:SCK 3:MOSI 4:MISO 5:3V3 6:GND; ranura hacia borde superior"
        ),

        # ---------------- ANALOG FRONT-END & ADS1115 (GTP-SG 0...4 V -> 0...3.0075 V) ----------------
        Component(
            "U3", "ADS1115_MOD", "ADS1115_0x48", "Module_ADS1115_1x10_THT_2mm",
            {
                "1": "+3.3V",       # VDD
                "2": "GND",         # GND
                "3": "I2C1_SCL",    # SCL
                "4": "I2C1_SDA",    # SDA
                "5": "GND",         # ADDR -> GND (0x48)
                "6": "NC",          # ALRT
                "7": "GND",         # A0 <- SP Lite2 (-) referenciado directo a GND
                "8": "AIN1_PIRA_P", # A1 <- SP Lite2 (+)
                "9": "AIN2_TMOD",   # A2 <- GTP-SG T_mod (escalado 0..4V -> 0..3.0075V)
                "10": "AIN3_TAMB",  # A3 <- GTP-SG T_amb (escalado 0..4V -> 0..3.0075V)
            },
            "ANALOG", "Header hembra 1x10 paso 2.54 mm THT (para modulo ADS1115)",
            "ADC 16 bits I2C dir. 0x48 (ADDR=GND, A0=GND ref SP-); VDD=+3.3V"
        ),
        Component(
            "J_PIRA", "Conn_01x03", "SP_Lite2", "TermBlock_1x03_P5.08mm_THT_2mm",
            {"1": "AIN1_PIRA_P", "2": "GND", "3": "GND"},
            "ANALOG", "Bornera tornillo 3 pines paso 5.08 mm THT",
            "Piranometro Kipp & Zonen SP Lite2: 1:SP+(AIN1) | 2:SP-(A0/GND) | 3:SHIELD(GND)"
        ),
        Component(
            "C14", "C", "100nF", "C_1206_SMD_BCu",
            {"1": "AIN1_PIRA_P", "2": "GND"},
            "ANALOG", "Capacitor ceramico SMD 1206 100 nF / 50 V X7R",
            "Filtro RF diferencial en entrada de microvoltios SP+ (AIN1) vs SP- (GND), B.Cu"
        ),
        # T_mod: Greisinger GTP-SG real (0...4 V, -50...+150 C, 3 hilos +Uv|S+|-Uv) -> divisor SMD 1206 3.3k/10k
        Component(
            "J_TMOD", "Conn_01x03", "GTP-SG_Tmod", "TermBlock_1x03_P5.08mm_THT_2mm",
            {"1": "+12V", "2": "TMOD_RAW", "3": "GND"},
            "ANALOG", "Bornera tornillo 3 pines paso 5.08 mm THT",
            "Transmisor Greisinger GTP-SG (0..4V): 1:+Uv(+12V) | 2:S+(0..4V) | 3:-Uv(GND)"
        ),
        Component(
            "R_TMOD_1", "R", "3.3k 1%", "R_1206_SMD_BCu",
            {"1": "TMOD_RAW", "2": "AIN2_TMOD"},
            "ANALOG", "Resistencia SMD 1206 3.3 kOhm 1% 1/4 W (rama superior divisor)",
            "Escala GTP-SG 0..4.00V -> 0..3.0075V en AIN2 (protege ADS1115 aun a 4.6V falla, stock La Paz)"
        ),
        Component(
            "R_TMOD_2", "R", "10k 1%", "R_1206_SMD_BCu",
            {"1": "AIN2_TMOD", "2": "GND"},
            "ANALOG", "Resistencia SMD 1206 10 kOhm 1% 1/4 W (rama inferior divisor)",
            "Divisor 10k/(10k+3.3k) = 0.751880 calibrado con GTP_SG_VMAX_V=3.0075f (stock Sawers/EPY/Ardunel)"
        ),
        # T_amb: Greisinger GTP-SG real (0...4 V, -50...+150 C, 3 hilos +Uv|S+|-Uv) -> divisor SMD 1206 3.3k/10k
        Component(
            "J_TAMB", "Conn_01x03", "GTP-SG_Tamb", "TermBlock_1x03_P5.08mm_THT_2mm",
            {"1": "+12V", "2": "TAMB_RAW", "3": "GND"},
            "ANALOG", "Bornera tornillo 3 pines paso 5.08 mm THT",
            "Transmisor Greisinger GTP-SG (0..4V): 1:+Uv(+12V) | 2:S+(0..4V) | 3:-Uv(GND)"
        ),
        Component(
            "R_TAMB_1", "R", "3.3k 1%", "R_1206_SMD_BCu",
            {"1": "TAMB_RAW", "2": "AIN3_TAMB"},
            "ANALOG", "Resistencia SMD 1206 3.3 kOhm 1% 1/4 W (rama superior divisor)",
            "Escala GTP-SG 0..4.00V -> 0..3.0075V en AIN3 (protege ADS1115 aun a 4.6V falla, stock La Paz)"
        ),
        Component(
            "R_TAMB_2", "R", "10k 1%", "R_1206_SMD_BCu",
            {"1": "AIN3_TAMB", "2": "GND"},
            "ANALOG", "Resistencia SMD 1206 10 kOhm 1% 1/4 W (rama inferior divisor)",
            "Divisor 10k/(10k+3.3k) = 0.751880 calibrado con GTP_SG_VMAX_V=3.0075f (stock Sawers/EPY/Ardunel)"
        ),
        # UV / Auxiliary Analog Input (PA0)
        Component(
            "J_UV", "Conn_01x02", "UV_AUX_IN", "TermBlock_1x02_P5.08mm_THT_2mm",
            {"1": "ADC_UV_PA0", "2": "GND"},
            "ANALOG", "Bornera tornillo 2 pines paso 5.08 mm THT",
            "Entrada analogica auxiliar / UV (PA0 / ADC1_IN5): 1:UV_IN | 2:GND"
        ),
        Component(
            "R_UV_PD", "R", "10k", "R_1206_SMD_BCu",
            {"1": "ADC_UV_PA0", "2": "GND"},
            "ANALOG", "Resistencia SMD 1206 10 kOhm 1% 1/4 W",
            "Pull-down entrada UV/Aux (evita lectura flotante en PA0), B.Cu (stock Sawers/EPY/Ardunel)"
        ),

        # ---------------- RS-485 (HUAWEI SUN2000-L1 — MODULO MAX3485 BREAKOUT 44x14mm) ----------------
        Component(
            "U4", "MAX3485_MOD", "MAX3485_MOD", "Module_MAX3485_Breakout_THT_2mm",
            {
                # Left 1x4 header (RO, RE, DE, DI)
                "1": "USART1_RX",   # RO -> PB7
                "2": "RS485_DE_RE", # /RE -> PA8
                "3": "RS485_DE_RE", # DE -> PA8
                "4": "USART1_TX",   # DI -> PB6
                # Right 1x4 header (VCC, B, A, GND)
                "5": "+3.3V",       # VCC (+3.3V)
                "6": "RS485_B",     # B -> 485B
                "7": "RS485_A",     # A -> 485A
                "8": "GND",         # GND
            },
            "RS485", "2x Headers hembra 1x4 paso 2.54 mm (sep. 40.64 mm) THT + modulo MAX3485",
            "Modulo TTL-RS485 azul 44x14 mm (ya integra C1, R1-R4, R5/R6=20k y R7=120R)"
        ),
        Component(
            "D_485_TVS", "D_TVS_Bidir", "P6KE6.8CA", "Diode_DO15_P12.70mm_THT_2mm",
            {"1": "RS485_A", "2": "RS485_B"},
            "RS485", "Diodo TVS bidireccional P6KE6.8CA DO-15 THT (opcional si no hay stock)",
            "Proteccion transitorios en cable exterior RS-485 (600 W); la placa opera igual si se deja DNP"
        ),
        Component(
            "J_RS485", "Conn_01x03", "RS485_SUN2000", "TermBlock_1x03_P5.08mm_THT_2mm",
            {"1": "RS485_A", "2": "RS485_B", "3": "GND"},
            "RS485", "Bornera tornillo 3 pines paso 5.08 mm THT",
            "Bus RS-485 inversor Huawei SUN2000-L1: 1:485A | 2:485B | 3:GND_REF"
        ),

        # ---------------- FUTURE EXPANSION BLOCK ----------------
        Component(
            "J_EXP_GPIO", "Conn_01x07", "EXP_GPIO", "PinHeader_1x07_P2.54mm_THT_2mm",
            {
                "1": "GPIO_PA3",
                "2": "GPIO_PA7",
                "3": "GPIO_PA11",
                "4": "GPIO_PA12",
                "5": "+3.3V",
                "6": "+5V",
                "7": "GND",
            },
            "EXPANSION", "Header macho/hembra 1x7 paso 2.54 mm THT",
            "Expansion GPIO: 1:PA3 | 2:PA7 | 3:PA11 | 4:PA12 | 5:3V3 | 6:5V | 7:GND"
        ),
        Component(
            "J_EXP_I2C", "Conn_01x04", "EXP_I2C", "PinHeader_1x04_P2.54mm_THT_2mm",
            {"1": "+3.3V", "2": "GND", "3": "I2C1_SCL", "4": "I2C1_SDA"},
            "EXPANSION", "Header macho/hembra 1x4 paso 2.54 mm THT",
            "Expansion I2C1: 1:3V3 | 2:GND | 3:SCL(PA9) | 4:SDA(PA10)"
        ),
        Component(
            "J_EXP_PWR", "Conn_01x03", "EXP_PWR_+-12V", "TermBlock_1x03_P5.08mm_THT_2mm",
            {"1": "+12V", "2": "GND", "3": "-12V"},
            "EXPANSION", "Bornera tornillo 3 pines paso 5.08 mm THT",
            "Expansion alimentacion bipolar: 1:+12V | 2:GND | 3:-12V"
        ),

        # ---------------- MECHANICAL MOUNTING HOLES (4x M3) ----------------
        Component("H1", "MountingHole_M3", "M3_3.2mm", "MountingHole_3.2mm_M3_NPTH", {}, "MECH", "Taladro montaje M3", "3.2 mm NPTH esquina sup-izq", in_bom=False),
        Component("H2", "MountingHole_M3", "M3_3.2mm", "MountingHole_3.2mm_M3_NPTH", {}, "MECH", "Taladro montaje M3", "3.2 mm NPTH esquina sup-der", in_bom=False),
        Component("H3", "MountingHole_M3", "M3_3.2mm", "MountingHole_3.2mm_M3_NPTH", {}, "MECH", "Taladro montaje M3", "3.2 mm NPTH esquina inf-izq", in_bom=False),
        Component("H4", "MountingHole_M3", "M3_3.2mm", "MountingHole_3.2mm_M3_NPTH", {}, "MECH", "Taladro montaje M3", "3.2 mm NPTH esquina inf-der", in_bom=False),
    ]
    return comps


def get_net_list(comps: List[Component]) -> List[str]:
    nets = set()
    for c in comps:
        for net in c.pins.values():
            if net and net != "NC":
                nets.add(net)
    return sorted(nets)


if __name__ == "__main__":
    cs = get_components()
    ns = get_net_list(cs)
    bom_cnt = sum(1 for c in cs if c.in_bom)
    smd_cnt = sum(1 for c in cs if "_SMD_" in c.footprint or "_BCu" in c.footprint)
    print(f"Total footprints: {len(cs)} (BOM: {bom_cnt}, SMD: {smd_cnt}), Unique nets: {len(ns)}")
    print("Nets:", ns)

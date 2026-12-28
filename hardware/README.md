# Hardware Design — Carrier PCB v3.0 & IP65 Enclosure

## Carrier Board (`pcb/nodo_pv_carrier/`)
- **Tool:** KiCad 8/9 (`ERC = 0` schematic + 125 × 90 mm hybrid Non-PTH + SMD PCB).
- **Power Stage:** Industrial `TRACO POWER TMP 15512C` (`+5 V / ±12 V`) feeding linear `AMS1117-3.3` SMD LDO (`+3.3 V`).
- **Interfaces:** `NUCLEO-L432KC` headers, `ADS1115` 16-bit ADC (`I2C1`), `MAX3485` RS-485 transceiver with `P6KE6.8CA` TVS surge protection, `USR-ES1` (`W5500`) Ethernet module, MicroSD slot (`SPI1`), and `SSD1306` OLED header.
- **Outputs:** 3D isometric/top/bottom renders, fabrication PDFs, and unified BOM (`bom/bom.csv`).

## Enclosure (`enclosure/`)
- `255 × 200 × 100 mm` IP65 industrial cabinet with 7 bottom cable glands for AC mains, RS-485 inverter bus, pyranometer, dual PT100 probes, and Ethernet uplink (`enclosure_layout_IP65.png`).

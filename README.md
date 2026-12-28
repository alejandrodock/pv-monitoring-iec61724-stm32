# Industrial Photovoltaic Monitoring Platform (IEC 61724-1 Class B)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![MCU: STM32L432KC + FreeRTOS](https://img.shields.io/badge/MCU-STM32L432KC%20%7C%20FreeRTOS%2011-03234B.svg)](https://www.st.com/)
[![Standard: IEC 61724-1:2021](https://img.shields.io/badge/Standard-IEC%2061724--1%20Class%20B-orange.svg)]()
[![Stack: Docker · Zabbix · Grafana · FastAPI](https://img.shields.io/badge/Server-Docker%20%7C%20Zabbix%20%7C%20Grafana%20%7C%20FastAPI-2496ED.svg)]()
[![ECAD: KiCad Carrier PCB v3.0](https://img.shields.io/badge/Hardware-KiCad%20Carrier%20PCB%20v3.0-314CB0.svg)](https://www.kicad.org/)

An end-to-end embedded and industrial telemetry platform for **high-altitude photovoltaic (PV) performance monitoring**, metrological traceability, and FCAPS network supervision — engineered for the Andean Altiplano (**La Paz, Bolivia**, 3,250–4,100 m a.s.l., ~2,299.5 kWh/m²/year GHI) in alignment with **IEC 61724-1:2021 Class B** and **ITU-T M.3400**. *(Developed as a B.Sc. Electronic Engineering Capstone Project at UMSA.)*

---

## Live Operation & Hardware Captures

### On-Premise Supervision (Grafana & Zabbix FCAPS)

| Live Grafana v4 PV Overview | Performance Ratio, Meteo & FCAPS |
| :---: | :---: |
| ![Grafana v4 Dashboard](server/docs/screenshots/cap1_grafana_v4_top.png) | ![Grafana Performance Ratio & Meteo](server/docs/screenshots/cap2a_grafana_v4_pr_meteo_fcaps.png) |

| Zabbix Live Modbus Telemetry | Zabbix FCAPS Alarm Triggers (`T1–T11`) |
| :---: | :---: |
| ![Zabbix Latest Data](server/docs/screenshots/cap3_zabbix_latest_data.png) | ![Zabbix FCAPS Triggers](server/docs/screenshots/cap4_zabbix_triggers_t1_t11.png) |

### Custom Hardware (KiCad v3.0 Carrier PCB & IP65 Industrial Cabinet)

| 3D Carrier PCB Render (`NUCLEO-L432KC` + `W5500` + `RS-485`) | IP65 Enclosure Integration Layout |
| :---: | :---: |
| ![3D Carrier PCB](hardware/pcb/nodo_pv_carrier/outputs/PCB_Preview_3D_Iso.png) | ![IP65 Enclosure Layout](hardware/enclosure/enclosure_layout_IP65.png) |

---

## System Architecture

```mermaid
flowchart LR
  subgraph Field["Field Acquisition Node (IP65 Enclosure)"]
    PYR["SP Lite2 Pyranometer + 2x PT100"] --> ADC["ADS1115 (I2C1)"]
    INV["Huawei SUN2000-L1 Inverter"] -->|Modbus RTU RS-485| MCU["STM32L432KC + FreeRTOS V11"]
    ADC --> MCU
    MCU --> SD["SRAM2 Queue + MicroSD FatFs"]
    MCU --> OLED["SSD1306 OLED"]
    MCU --> W5500["W5500 Ethernet TCP/IP"]
  end
  subgraph Server["On-Premise Server (Docker Compose)"]
    W5500 -->|Modbus TCP :502| ZBX["Zabbix 6.4 Server + Agent 2"]
    ZBX --> PG["PostgreSQL 15"]
    PG --> GRAF["Grafana PR & Telemetry Dashboards"]
    API["FastAPI modbus-writer (FC06 Reset)"] -->|Authenticated FC06| W5500
  end
```

---

## Key Engineering Highlights

- **STM32L432KC + FreeRTOS Real-Time Firmware**: Modular C firmware compiled with `CMake + Ninja + arm-none-eabi-gcc`, polling irradiance (`SP Lite2`) and dual `PT100` probes via `ADS1115`, querying **Huawei SUN2000-L1** over RS-485 (`MAX3485` + `P6KE6.8CA` TVS), serving **Modbus TCP :502** via `W5500`, synchronizing time via SNTP/LSE RTC, buffering in `SRAM2` + MicroSD (`FatFs`), and implementing zero-touch self-healing (`IWDG`, `BOR`, `PVD`, `HardFault`).
- **Custom Carrier PCB v3.0 (`hardware/`)**: Full KiCad 8/9 schematic (`ERC = 0`), 125 × 90 mm hybrid Non-PTH + SMD PCB, `TRACO POWER TMP 15512C` (`+5 V / ±12 V`) + `AMS1117-3.3` power stage, unified BOM, and 255 × 200 × 100 mm IP65 enclosure layout.
- **6-Container Supervision Stack (`server/`)**: Docker Compose deployment combining **PostgreSQL 15**, **Zabbix 6.4** (native Modbus plugin + FCAPS template), **Grafana**, an authenticated **FastAPI `modbus-writer`** microservice (`FC06`), **Chrony NTP**, and a hardware-free Python PV simulator (`server/scripts/simulador_nodo_pv.py`).

---

## Quick Start

```powershell
# 1. Build STM32L4 firmware (CMake + Ninja + arm-none-eabi-gcc)
cd firmware
cmake --preset Release
cmake --build --preset Release

# 2. Launch on-premise Docker supervision stack
cd ../server/docker
cp .env.example .env
# Populate strong unique secrets in .env (never commit .env)
docker compose up -d
```

See sub-guides in [`firmware/README.md`](firmware/README.md), [`hardware/README.md`](hardware/README.md), and [`server/README.md`](server/README.md).

---

## Author & License

Developed by **Ivan Alejandro Mendoza Mendoza** (`iamendoza@ieee.org`). Licensed under the [MIT License](LICENSE).

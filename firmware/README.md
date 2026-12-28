# Firmware Architecture — STM32L432KC + FreeRTOS Photovoltaic Node

## Overview
Modular bare-metal / FreeRTOS V11.3.2 firmware compiled with `CMake`, `Ninja`, and `arm-none-eabi-gcc` targeting an unmodified **`NUCLEO-L432KC`** mounted on Carrier PCB v3.0.

## FreeRTOS Task Architecture
- **`vTaskSensors`**: Samples irradiance (`Kipp & Zonen SP Lite2`) and dual `PT100` temperatures (`Greisinger GTP-SG` 0–4 V) via `ADS1115` (`I2C1`), plus internal MCU voltage/temperature diagnostics.
- **`vTaskInverter`**: Polls **Huawei SUN2000-L1** registers over **Modbus RTU / RS-485** (`USART1` + `MAX3485` + `P6KE6.8CA` TVS).
- **`vTaskModbus`**: Initializes and supervises the hardware TCP/IP **W5500** (`SPI1`), serves **Modbus TCP (Port 502)** holding registers, and accepts authenticated remote reset (`FC06`, PDU `0x0064 = 0xDEAD`).
- **`vTaskTimeSync`**: Synchronizes internal LSE RTC via SNTP (`UTC-4`).
- **`vTaskDatalogger`**: Persists measurement frames through a resilient `SRAM2` ring queue into MicroSD CSV files (`FatFs`).
- **`vTaskDisplay` & Resilience**: Updates `SSD1306` OLED live telemetry and supervises `IWDG`, `BOR`, `PVD`, and fault recovery.

## Build Instructions
```powershell
cmake --preset Release
cmake --build --preset Release
```

# Firmware — Librerías de Terceros

Código oficial de terceros, **sin modificar**. El código propio va en `src/` e `include/`.

| Carpeta | Origen | Versión | Uso |
|---|---|---|---|
| `stm32l4xx-hal-driver/` | STMicroelectronics | — | HAL del STM32L4 |
| `cmsis-core/`, `cmsis-device-l4/` | ARM / ST | — | Cabeceras CMSIS del Cortex-M4 y del STM32L432 |
| `FreeRTOS/` | FreeRTOS | V11.3.2 | Kernel (puerto GCC/ARM_CM4F, heap_4) |
| `fatfs/` | ChaN, <http://elm-chan.org/fsw/ff/> | R0.15a | Sistema de archivos FAT de la microSD |
| `ioLibrary_Driver/` | WIZnet, <https://github.com/Wiznet/ioLibrary_Driver> | commit `e1791974` (2026-10-08) | Driver del W5500 (`Ethernet/`: `socket.c`, `wizchip_conf.c`, `W5500/`) |

## Archivos que se omiten a propósito

- **FatFs**: `ffconf.h` y `diskio.c` son plantillas que el usuario debe adaptar. La configuración
  está en `include/ffconf.h` y la capa de disco en `src/datalogger/diskio.c`. `ffsystem.c` y
  `ffunicode.c` no se usan (`FF_FS_REENTRANT = 0`, `FF_USE_LFN = 0`).
- **ioLibrary_Driver**: solo se copia el driver del W5500. El chip se selecciona con la definición
  `_WIZCHIP_=W5500` en `CMakeLists.txt`, sin tocar `wizchip_conf.h`.

cmake_minimum_required(VERSION 3.22)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)

# Base de datos de compilación para clangd
set(CMAKE_EXPORT_COMPILE_COMMANDS TRUE)

set(CMAKE_PROJECT_NAME nodo_pv)

include("cmake/gcc-arm-none-eabi.cmake")

project(${CMAKE_PROJECT_NAME})
enable_language(C ASM)

message("Build type: " ${CMAKE_BUILD_TYPE})

add_executable(${CMAKE_PROJECT_NAME})

set(HAL_DIR ${CMAKE_SOURCE_DIR}/lib/stm32l4xx-hal-driver)
set(RTOS_DIR ${CMAKE_SOURCE_DIR}/lib/FreeRTOS)
set(FATFS_DIR ${CMAKE_SOURCE_DIR}/lib/fatfs)
set(WIZ_DIR ${CMAKE_SOURCE_DIR}/lib/ioLibrary_Driver/Ethernet)

target_sources(${CMAKE_PROJECT_NAME} PRIVATE
    # Arranque, sistema e interrupciones
    src/main/startup_stm32l432xx.s
    src/main/main.c
    src/main/stm32l4xx_hal_msp.c
    src/main/stm32l4xx_it.c
    src/main/stm32l4xx_hal_timebase_tim.c
    src/main/system_stm32l4xx.c
    src/main/syscalls.c

    # Módulos propios
    src/utils/estado_sistema.c
    src/utils/log.c
    src/utils/spi1_bus.c
    src/sensors/ads1115.c
    src/sensors/sensors.c
    src/display/oled_ssd1306.c
    src/modbus/huawei_sun2000.c
    src/modbus/modbus_server.c
    src/processing/processing.c
    src/network/network.c
    src/timesync/rtc_sntp.c
    src/resilience/resilience.c
    src/datalogger/cola_sram2.c
    src/datalogger/sd_spi.c
    src/datalogger/diskio.c
    src/datalogger/sd_logger.c

    # FatFs (sistema de archivos FAT de la microSD)
    ${FATFS_DIR}/ff.c

    # ioLibrary_Driver de WIZnet (W5500)
    ${WIZ_DIR}/socket.c
    ${WIZ_DIR}/wizchip_conf.c
    ${WIZ_DIR}/W5500/w5500.c

    # FreeRTOS: kernel, puerto Cortex-M4F y gestor de memoria heap_4
    ${RTOS_DIR}/tasks.c
    ${RTOS_DIR}/queue.c
    ${RTOS_DIR}/list.c
    ${RTOS_DIR}/timers.c
    ${RTOS_DIR}/event_groups.c
    ${RTOS_DIR}/stream_buffer.c
    ${RTOS_DIR}/portable/GCC/ARM_CM4F/port.c
    ${RTOS_DIR}/portable/MemMang/heap_4.c

    # HAL: solo los módulos habilitados en stm32l4xx_hal_conf.h
    ${HAL_DIR}/Src/stm32l4xx_hal.c
    ${HAL_DIR}/Src/stm32l4xx_hal_adc.c
    ${HAL_DIR}/Src/stm32l4xx_hal_adc_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_cortex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_dma.c
    ${HAL_DIR}/Src/stm32l4xx_hal_dma_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_exti.c
    ${HAL_DIR}/Src/stm32l4xx_hal_flash.c
    ${HAL_DIR}/Src/stm32l4xx_hal_flash_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_flash_ramfunc.c
    ${HAL_DIR}/Src/stm32l4xx_hal_gpio.c
    ${HAL_DIR}/Src/stm32l4xx_hal_i2c.c
    ${HAL_DIR}/Src/stm32l4xx_hal_i2c_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_iwdg.c
    ${HAL_DIR}/Src/stm32l4xx_hal_pwr.c
    ${HAL_DIR}/Src/stm32l4xx_hal_pwr_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_rcc.c
    ${HAL_DIR}/Src/stm32l4xx_hal_rcc_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_rtc.c
    ${HAL_DIR}/Src/stm32l4xx_hal_rtc_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_spi.c
    ${HAL_DIR}/Src/stm32l4xx_hal_spi_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_tim.c
    ${HAL_DIR}/Src/stm32l4xx_hal_tim_ex.c
    ${HAL_DIR}/Src/stm32l4xx_hal_uart.c
    ${HAL_DIR}/Src/stm32l4xx_hal_uart_ex.c
)

target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE
    include
    ${HAL_DIR}/Inc
    lib/cmsis-device-l4/Include
    lib/cmsis-core/Include
    ${RTOS_DIR}/include
    ${RTOS_DIR}/portable/GCC/ARM_CM4F
    ${FATFS_DIR}
    ${WIZ_DIR}
    ${WIZ_DIR}/W5500
)

target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE
    USE_HAL_DRIVER
    STM32L432xx
    _WIZCHIP_=W5500
    $<$<CONFIG:Debug>:DEBUG>
)

# Genera .hex y .bin junto al .elf
add_custom_command(TARGET ${CMAKE_PROJECT_NAME} POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O ihex $<TARGET_FILE:${CMAKE_PROJECT_NAME}> ${CMAKE_PROJECT_NAME}.hex
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${CMAKE_PROJECT_NAME}> ${CMAKE_PROJECT_NAME}.bin
)

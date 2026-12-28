/*
 * Driver ligero para pantalla OLED I2C 0.96" 128x64 Amarillo-Azul (controlador SSD1306, dir. 0x3C).
 *
 * Comparte el bus I2C1 (PA9 SCL, PA10 SDA) con el ADS1115 (0x48), por lo que debe llamarse
 * exclusivamente desde vTaskSensors (único propietario de hi2c1) sin requerir mutex adicional
 * ni pila extra de FreeRTOS.
 *
 * Tolerancia a fallos y conexión en caliente:
 *   - Si la OLED no está conectada o se desconecta, nunca bloquea la adquisición del ADS1115
 *     ni degrada health_status; reintenta detección automáticamente cada 10 s.
 *   - Aprovecha las dos zonas físicas de color:
 *       * Franja superior AMARILLA (16 px): reloj RTC local + estado ETH / INV / SD.
 *       * Área inferior AZUL (48 px): alterna entre telemetría solar/PR y diagnóstico CA/IP/SRAM2.
 */
#ifndef OLED_SSD1306_H
#define OLED_SSD1306_H

#include "stm32l4xx_hal.h"
#include "sensors.h"

/* Llamar periódicamente (cada 1 s) al final del ciclo de vTaskSensors.
 * Gestiona internamente la autodetección, refresco cada OLED_PERIODO_S y alternancia de pantallas. */
void oled_ssd1306_actualizar(I2C_HandleTypeDef *hi2c, const Medicion_t *medicion);

#endif /* OLED_SSD1306_H */

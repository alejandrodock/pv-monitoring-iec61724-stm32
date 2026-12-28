/*
 * Bus SPI1 compartido entre el W5500 (ioLibrary_Driver) y la microSD (FatFs).
 * Toda transacción física debe ir entre spi1_bus_tomar() y spi1_bus_liberar(),
 * que encapsulan xSemaphoreTake/xSemaphoreGive sobre xSPIMutex y ajustan la velocidad
 * del reloj SPI al dispositivo que va a usar el bus.
 */
#ifndef SPI1_BUS_H
#define SPI1_BUS_H

#include <stdbool.h>
#include <stdint.h>
#include "FreeRTOS.h"
#include "semphr.h"

/* Mutex de exclusión mutua del bus SPI1 (con herencia de prioridad).
 * Se define y se crea en main.c antes de crear las tareas. */
extern SemaphoreHandle_t xSPIMutex;

typedef enum
{
    SPI1_DISP_W5500,        /* 10 MHz */
    SPI1_DISP_SD_LENTO,     /* 312.5 kHz: inicialización de la tarjeta (<= 400 kHz) */
    SPI1_DISP_SD_RAPIDO     /* 10 MHz: transferencia de datos */
} Spi1Dispositivo_t;

/* Toma el bus (como mucho 500 ms de espera) y fija la velocidad del dispositivo.
 * Devuelve false si el bus no quedó libre a tiempo: la operación debe abandonarse. */
bool spi1_bus_tomar(Spi1Dispositivo_t dispositivo);
void spi1_bus_liberar(void);

/* true si la tarea que llama es la dueña actual de xSPIMutex */
bool spi1_bus_soy_dueno(void);

/* Cambia la velocidad sin soltar el bus (la microSD pasa de lento a rápido tras inicializar) */
void spi1_bus_velocidad(Spi1Dispositivo_t dispositivo);

/* Transferencias con el bus ya tomado. Devuelven false (sin tocar el bus) si la tarea no es la
 * dueña, o si la HAL informa error o timeout; en ese caso SPI1 se reinicia. */
bool spi1_intercambiar(const uint8_t *tx, uint8_t *rx, uint16_t longitud);
bool spi1_enviar(const uint8_t *tx, uint16_t longitud);
bool spi1_recibir(uint8_t *rx, uint16_t longitud);  /* envía 0xFF mientras recibe */
uint8_t spi1_byte(uint8_t tx);                      /* 0xFF si hay error */

/* Diagnóstico: errores de la HAL en SPI1 y esperas de xSPIMutex que vencieron */
uint32_t spi1_errores(void);
uint32_t spi1_timeouts_mutex(void);

#endif /* SPI1_BUS_H */

/*
 * Reloj de tiempo real nativo (RTC del STM32L432, dominio de respaldo, cristal LSE de 32.768 kHz)
 * y cliente SNTP (RFC 4330) sobre UDP con el W5500.
 * El RTC guarda la hora LOCAL (ZONA_HORARIA_S respecto de UTC); el SNTP entrega UTC y se convierte.
 */
#ifndef RTC_SNTP_H
#define RTC_SNTP_H

#include <stdbool.h>
#include <stdint.h>

typedef struct
{
    uint16_t anio;      /* 2000..2099 */
    uint8_t mes;        /* 1..12 */
    uint8_t dia;        /* 1..31 */
    uint8_t hora;       /* 0..23 */
    uint8_t minuto;     /* 0..59 */
    uint8_t segundo;    /* 0..59 */
} FechaHora_t;

typedef enum
{
    SNTP_OK = 0,
    SNTP_SIN_RED,           /* W5500 sin respuesta o enlace caído */
    SNTP_ERROR_SOCKET,      /* socket() o sendto() fallaron */
    SNTP_TIMEOUT,           /* el servidor no respondió en SNTP_TIMEOUT_MS */
    SNTP_RESPUESTA_INVALIDA,/* modo, estrato, LI o marca de origen incorrectos */
    SNTP_ERROR_RTC          /* la HAL no pudo escribir el RTC */
} SntpResultado_t;

/* Crea el mutex del RTC y comprueba si la hora se conservó tras el reset (registro de respaldo).
 * Llamar antes de crear las tareas, con hrtc ya inicializado. */
void rtc_sntp_iniciar(void);

bool rtc_obtener(FechaHora_t *fecha);
bool rtc_establecer(const FechaHora_t *fecha);

/* true si el RTC se puso en hora alguna vez (SNTP) desde el último fallo de alimentación total */
bool rtc_hora_valida(void);

/* Consulta al servidor SNTP y ajusta el RTC. Bloquea a la tarea como mucho SNTP_TIMEOUT_MS. */
SntpResultado_t rtc_sntp_sincronizar(void);

#endif /* RTC_SNTP_H */

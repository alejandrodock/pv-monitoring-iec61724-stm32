/*
 * Cola circular (ring buffer) de registros de 1 minuto en la SRAM2 (16 KB) del STM32L432.
 *
 * Todos los registros pasan por la cola antes de llegar a la microSD: si la tarjeta falta,
 * falla o hay energía baja (PVD), los registros esperan aquí y se vuelcan en orden cronológico
 * cuando vuelve a estar disponible. Con 511 registros de 32 bytes cubre ~8.5 h sin tarjeta
 * (incluyendo variables CA completas, PF, energía diaria y % de completitud IEC 61724-1); si
 * se llena, se sobrescribe el más antiguo (y se cuenta como perdido).
 *
 * La SRAM2 está en una sección NOLOAD: su contenido sobrevive a los resets por software,
 * watchdog y pin. La cabecera se valida en el arranque y cada registro lleva una suma de
 * comprobación, así un reset a mitad de una escritura solo invalida ese registro.
 * Solo la tarea de almacenamiento modifica la cola.
 */
#ifndef COLA_SRAM2_H
#define COLA_SRAM2_H

#include <stdbool.h>
#include <stdint.h>
#include "rtc_sntp.h"

/* Bits de RegistroCola_t.validez */
#define COLA_VALIDA_G           (1U << 0)
#define COLA_VALIDA_T_MOD       (1U << 1)
#define COLA_VALIDA_T_AMB       (1U << 2)
#define COLA_VALIDO_INVERSOR    (1U << 3)

/* Registro de 1 minuto en punto fijo (32 bytes exactos, alineación natural sin relleno) */
typedef struct
{
    uint32_t fecha;         /* empaquetada con cola_empaquetar_fecha() */
    int16_t g_x10;          /* W/m2 x10 */
    int16_t t_mod_x100;     /* °C x100 */
    int16_t t_amb_x100;     /* °C x100 */
    uint16_t v_pv1_x10;     /* V x10 */
    uint16_t i_pv1_x100;    /* A x100 */
    uint16_t p_ac_w;        /* W */
    uint16_t v_ac_x10;      /* V x10 */
    uint16_t i_ac_x100;     /* A x100 */
    int16_t pf_x1000;       /* factor de potencia x1000 */
    uint16_t e_today_x100;  /* kWh x100 */
    int16_t t_inv_x10;      /* °C x10 */
    uint16_t inv_status;    /* estado operativo Huawei (hex) */
    uint16_t valid_pct_x100;/* completitud de muestras 1 min (0..10000 = 0..100.00 %) */
    uint8_t validez;
    uint8_t suma;           /* suma de comprobación (la calcula la cola) */
} RegistroCola_t;

typedef enum
{
    COLA_OK = 0,
    COLA_CORRUPTO,          /* suma de comprobación incorrecta: descartar */
    COLA_FUERA_DE_RANGO     /* no hay tantos registros pendientes */
} ColaLectura_t;

/* Valida la cola de SRAM2 o la reinicia. Con arranque_en_frio = true (encendido, reset por
 * option bytes o NMI) se borra la SRAM2 entera sin leerla: su contenido no es fiable.
 * Devuelve true si quedan registros pendientes. */
bool cola_iniciar(bool arranque_en_frio);

/* Añade un registro; si la cola está llena sobrescribe el más antiguo */
void cola_insertar(RegistroCola_t *registro);

/* Lee el registro k-ésimo desde el más antiguo (0 = el más antiguo) sin sacarlo */
ColaLectura_t cola_leer(uint16_t k, RegistroCola_t *registro);

/* Saca los n registros más antiguos (ya volcados a la microSD) */
void cola_descartar(uint16_t n);

uint16_t cola_pendientes(void);
uint32_t cola_perdidos(void);

uint32_t cola_empaquetar_fecha(const FechaHora_t *fecha);
void cola_desempaquetar_fecha(uint32_t empaquetada, FechaHora_t *fecha);

#endif /* COLA_SRAM2_H */

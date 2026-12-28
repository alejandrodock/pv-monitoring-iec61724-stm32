/*
 * Capa de resiliencia y autocuración ("zero-touch") del nodo:
 *  - IWDG de 3.2 s refrescado solo por Task_WatchdogManager cuando todas las tareas supervisadas
 *    registraron su pulso de vida (g_task_alive_flags) dentro de su plazo.
 *  - Diagnóstico de la causa del último reset (RCC->CSR) persistido en los registros de respaldo.
 *  - HardFault_Handler que guarda PC/LR/CFSR del marco de pila y reinicia.
 *  - Hooks de FreeRTOS (desbordamiento de pila, heap agotado) que registran la falla y reinician.
 *  - BOR nivel 4 (~2.8 V) en option bytes y PVD nivel 6 (~2.9 V) con aviso de energía baja.
 *  - Recuperación del bus I2C1 bloqueado (SDA retenida en bajo por el esclavo).
 *
 * Registros de respaldo del RTC (dominio de respaldo: sobreviven a cualquier reset salvo la
 * pérdida total de alimentación, porque en la NUCLEO VBAT está unido a VDD):
 *   BKP0R   causa del último reset (CausaReset_t)
 *   BKP1R   PC de la última HardFault
 *   BKP2R   LR de la última HardFault
 *   BKP3R   SCB->CFSR de la última HardFault
 *   BKP4R   motivo del reinicio por software en curso (se consume en el arranque)
 *   BKP5R..BKP8R  nombre de la tarea que desbordó su pila (16 caracteres)
 *   BKP9R   contador de reinicios no planificados (IWDG, BOR, HardFault, pila, heap, error)
 *   BKP10R  máscara de tareas sin pulso cuando se dejó de refrescar el IWDG
 *   BKP11R  SCB->HFSR de la última HardFault
 *   BKP31R  marca de "hora del RTC válida" (rtc_sntp.c)
 */
#ifndef RESILIENCE_H
#define RESILIENCE_H

#include <stdbool.h>
#include <stdint.h>

/* Índices de los registros de respaldo (RTC->BKPxR) */
#define BKP_CAUSA_RESET         0U
#define BKP_FALLA_PC            1U
#define BKP_FALLA_LR            2U
#define BKP_FALLA_CFSR          3U
#define BKP_MOTIVO_SOFTWARE     4U
#define BKP_TAREA_PILA          5U      /* 5..8 */
#define BKP_CONTADOR_REINICIOS  9U
#define BKP_TAREAS_SIN_PULSO    10U
#define BKP_FALLA_HFSR          11U
#define BKP_HORA_VALIDA         31U

/* Causa del último reset, tal como se publica en Modbus (registro 21) */
typedef enum
{
    CAUSA_DESCONOCIDA = 0,
    CAUSA_ENCENDIDO = 1,            /* POR: arranque en frío (dominio de respaldo perdido) */
    CAUSA_BROWNOUT = 2,             /* BOR: caída de VDD por debajo de ~2.8 V */
    CAUSA_PIN_NRST = 3,             /* botón RESET o ST-LINK */
    CAUSA_IWDG = 4,                 /* watchdog independiente: alguna tarea se colgó */
    CAUSA_WWDG = 5,
    CAUSA_BAJO_CONSUMO = 6,
    CAUSA_OPTION_BYTES = 7,         /* recarga de option bytes (p. ej. tras fijar el BOR) */
    CAUSA_FIREWALL = 8,
    CAUSA_SW_MODBUS = 9,            /* orden remota 0xDEAD por Modbus FC06 */
    CAUSA_SW_HARDFAULT = 10,
    CAUSA_SW_DESBORDE_PILA = 11,
    CAUSA_SW_HEAP_AGOTADO = 12,
    CAUSA_SW_ERROR_HANDLER = 13,    /* también configASSERT de FreeRTOS */
    CAUSA_SW_OTRO = 14,             /* NVIC_SystemReset() sin motivo registrado (p. ej. depurador) */
    CAUSA_SW_NMI = 15               /* NMI: error de paridad de SRAM2 o doble error ECC de la Flash */
} CausaReset_t;

/* Tareas supervisadas por Task_WatchdogManager (un bit de g_task_alive_flags cada una) */
typedef enum
{
    TAREA_SENSORES = 0,
    TAREA_MODBUS,
    TAREA_INVERSOR,
    TAREA_ALMACENAMIENTO,
    TAREA_LATIDO,
    TAREA_NUM_SUPERVISADAS
} TareaSupervisada_t;

/* Pulsos de vida del ciclo en curso: bit n = tarea n. Se modifica en sección crítica. */
extern volatile uint32_t g_task_alive_flags;

/* --- Arranque (llamar en este orden desde main) ------------------------------------------- */

/* Copia RCC->CSR antes de que nada lo modifique. Primera línea de main(). */
void resilience_capturar_causa_reset(void);

/* Con el RTC ya inicializado: decide la causa, la guarda en BKP0R, actualiza el contador,
 * la informa por consola y limpia las banderas (__HAL_RCC_CLEAR_RESET_FLAGS) */
void resilience_registrar_causa_reset(void);

/* Programa el BOR a nivel 4 y la paridad hardware de SRAM2 (sin borrarla en reset) si no
 * coinciden en FLASH->OPTR. Si los programa, recarga los option bytes (reinicia una sola vez). */
void resilience_configurar_bor(void);

/* PVD a ~2.9 V con interrupción en ambos flancos (entrada y salida de la zona de riesgo) */
void resilience_configurar_pvd(void);

/* --- Funcionamiento ----------------------------------------------------------------------- */

/* Pulso "estoy viva" de una tarea; llamarla en cada ciclo de su bucle */
void resilience_pulso(TareaSupervisada_t tarea);

/* Supervisor del IWDG (prioridad alta, periodo 1 s) */
void Task_WatchdogManager(void *argumento);

/* true mientras VDD esté por debajo del umbral del PVD: no iniciar escrituras en la microSD */
bool resilience_energia_baja(void);

/* Reinicio controlado con motivo registrado en BKP4R */
void resilience_reiniciar(CausaReset_t motivo) __attribute__((noreturn));

/* Desbloqueo del bus I2C1 (SCL = PA9, SDA = PA10). Llamar antes de HAL_I2C_Init(), con el
 * periférico I2C sin inicializar. Devuelve true si SDA queda libre (en alto). */
bool I2C1_Bus_Recovery(void);

/* Registra el handle de una tarea FreeRTOS para supervisar su Stack High Water Mark */
void resilience_registrar_tarea(void *task_handle);

/* --- Diagnóstico (Modbus y consola) ------------------------------------------------------- */
CausaReset_t resilience_causa_reset(void);
uint32_t resilience_contador_reinicios(void);
uint32_t resilience_pc_falla(void);
uint32_t resilience_segundos_activo(void);
uint16_t resilience_pila_min_bytes(void);
uint16_t resilience_heap_min_bytes(void);

#endif /* RESILIENCE_H */

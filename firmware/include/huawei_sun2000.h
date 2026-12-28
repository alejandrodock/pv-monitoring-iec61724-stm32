/*
 * Maestro Modbus RTU sobre RS-485 (USART1 + MAX3485 semidúplex) para el inversor
 * fotovoltaico Huawei SUN2000-(2KTL-6KTL)-L1.
 *
 * Hardware (NUCLEO-L432KC):
 *   - PB6 (D5): USART1_TX -> DI del MAX3485
 *   - PB7 (D4): USART1_RX <- RO del MAX3485
 *   - PA8 (D9): DE y /RE unidos (HIGH = transmisión, LOW = recepción)
 *   - 9600 bps, 8N1, Slave ID = SUN2000_SLAVE_ID (config.h)
 *
 * La recepción utiliza un búfer circular alimentado por interrupción (USART1_IRQHandler)
 * para evitar pérdidas de bytes por sobrellenado (ORE) mientras otras tareas usan la CPU.
 */
#ifndef HUAWEI_SUN2000_H
#define HUAWEI_SUN2000_H

#include <stdbool.h>
#include <stdint.h>

typedef struct
{
    float pv1_v;            /* Tensión CC cadena 1 (V)           — Reg Huawei 32016 (I16 / 10) */
    float pv1_i;            /* Corriente CC cadena 1 (A)         — Reg Huawei 32017 (I16 / 100) */
    float pv2_v;            /* Tensión CC cadena 2 (V)           — Reg Huawei 32018 (I16 / 10) */
    float pv2_i;            /* Corriente CC cadena 2 (A)         — Reg Huawei 32019 (I16 / 100) */
    int32_t p_dc_w;         /* Potencia total de entrada CC (W)  — Reg Huawei 32064 (I32) */
    float v_ac_v;           /* Tensión CA red L/N (V)            — Reg Huawei 32066/32069 (U16 / 10) */
    float i_ac_a;           /* Corriente CA fase A (A)           — Reg Huawei 32072 (I32 / 1000) */
    int32_t p_ac_w;         /* Potencia activa CA (W)            — Reg Huawei 32080 (I32) */
    float power_factor;     /* Factor de potencia CA (lambda)    — Reg Huawei 32084 (I16 / 1000) */
    float grid_freq_hz;     /* Frecuencia de red (Hz)            — Reg Huawei 32085 (U16 / 100) */
    float t_inv_c;          /* Temperatura interna inversor (°C) — Reg Huawei 32087 (I16 / 10) */
    uint16_t inv_status;    /* Estado operativo Huawei (hex)     — Reg Huawei 32089 (U16) */
    uint16_t alarm_1;       /* Bitfield Alarma 1 (red eléctrica) — Reg Huawei 32008 (U16) */
    uint16_t alarm_2;       /* Bitfield Alarma 2 (aislam./temp.) — Reg Huawei 32009 (U16) */
    uint32_t e_total_x100;  /* Energía total acumulada (0.01 kWh)— Reg Huawei 32106 (U32) */
    uint32_t e_today_x100;  /* Energía diaria generada (0.01 kWh)— Reg Huawei 32114 (U32) */
    bool valido_alarmas;
    bool valido_pv;
    bool valido_potencia;
    bool valido_energia;
} DatosInversor_t;

/* Calcula el CRC-16 estándar Modbus RTU (polinomio 0xA001) mediante tablas de búsqueda */
uint16_t huawei_sun2000_crc16(const uint8_t *datos, uint16_t longitud);

/* Rutina llamada desde USART1_IRQHandler (TXE/TC con control DE/RE, RXNE y RTO t3.5) */
void huawei_sun2000_uart_rx_isr(void);

/* Errores RS-485 acumulados (timeouts, CRC, tramas inválidas) para diagnóstico Modbus */
uint32_t huawei_sun2000_errores(void);

/* Promedio de 1 minuto de las variables CA del inversor (IEC 61724-1 §6.1) */
typedef struct
{
    float p_ac_w;
    float v_ac_v;
    float i_ac_a;
    float power_factor;
    uint16_t n_muestras;
} PromedioInversor_t;

/* Devuelve el promedio del intervalo de registro y reinicia los acumuladores del inversor */
void huawei_sun2000_tomar_promedio(PromedioInversor_t *promedio);

/* Tarea FreeRTOS: máquina de estados secuencial de consulta RS-485 al inversor */
void vTaskInverter(void *argumento);

#endif /* HUAWEI_SUN2000_H */

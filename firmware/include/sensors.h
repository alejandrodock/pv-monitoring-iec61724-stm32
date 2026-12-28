/*
 * Adquisición de las variables ambientales:
 *   - Irradiancia en el plano del módulo (G_POA): SP Lite2 en ADS1115 A0-A1, PGA +/-0.256 V
 *   - Temperatura de módulo (T_mod): PT100 + transmisor lineal GTP-SG en ADS1115 A2, PGA +/-4.096 V
 *   - Temperatura ambiente (T_amb): PT100 + transmisor lineal GTP-SG en ADS1115 A3, PGA +/-4.096 V
 *   - Entrada auxiliar / índice UV: ADC1 interno en PA0, compensado con VREFINT
 * La tarea vTaskSensors muestrea cada PERIODO_SENSORES_MS, publica los valores instantáneos
 * en el mapa Modbus y acumula los promedios que consume la tarea de almacenamiento.
 */
#ifndef SENSORS_H
#define SENSORS_H

#include <stdbool.h>
#include <stdint.h>

typedef struct
{
    float g_poa;        /* W/m2 */
    float t_mod;        /* °C */
    float t_amb;        /* °C */
    float uv;           /* índice UV (adimensional) */
    bool g_valida;
    bool t_mod_valida;
    bool t_amb_valida;
    bool uv_valida;
} Medicion_t;

/* Promedio de las muestras válidas desde la última llamada a sensors_tomar_promedio() */
typedef struct
{
    float g_poa;
    float t_mod;
    float t_amb;
    float uv;
    uint16_t n_g;           /* muestras válidas de cada variable */
    uint16_t n_t_mod;
    uint16_t n_t_amb;
    uint16_t n_uv;
    uint16_t n_muestras;    /* muestras totales del intervalo */
} Promedio_t;

void vTaskSensors(void *argumento);

/* Copia la última medición instantánea */
void sensors_ultima(Medicion_t *medicion);

/* Devuelve el promedio del intervalo y reinicia los acumuladores */
void sensors_tomar_promedio(Promedio_t *promedio);

#endif /* SENSORS_H */

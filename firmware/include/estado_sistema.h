/*
 * Estado de salud del nodo: un mapa de bits de fallas que marcan los módulos y que se
 * publica en el registro Modbus 13 (system_alarms) y resume el registro 5 (health_status).
 * Seguro desde cualquier tarea o ISR, y también antes de arrancar el planificador.
 */
#ifndef ESTADO_SISTEMA_H
#define ESTADO_SISTEMA_H

#include <stdbool.h>
#include <stdint.h>

/* Bits de system_alarms (registro 13) */
#define EST_FALLA_ADS1115       (1UL << 0)   /* sin respuesta del ADS1115 por I2C1 */
#define EST_FALLA_SD            (1UL << 1)   /* microSD ausente o error de SPI/FatFs */
#define EST_FALLA_W5500         (1UL << 2)   /* W5500 no responde por SPI1 */
#define EST_SIN_ENLACE          (1UL << 3)   /* enlace Ethernet (PHY) caído */
#define EST_RTC_NO_SINCRONIZADO (1UL << 4)   /* el RTC nunca se puso en hora (SNTP) */
#define EST_FALLA_LSE           (1UL << 5)   /* el cristal LSE no arrancó: RTC con LSI */
#define EST_FALLA_PIRANOMETRO   (1UL << 6)   /* irradiancia saturada o fuera de rango */
#define EST_FALLA_PT100_MOD     (1UL << 7)   /* PT100 de módulo abierta o en corto */
#define EST_FALLA_PT100_AMB     (1UL << 8)   /* PT100 ambiente abierta o en corto */
#define EST_FALLA_ADC_UV        (1UL << 9)   /* ADC interno de la entrada UV */
#define EST_INVERSOR_NO_DISP    (1UL << 10)  /* registros del inversor (6..20) sin fuente */
#define EST_ENERGIA_BAJA        (1UL << 11)  /* PVD: VDD < ~2.9 V, escrituras en microSD suspendidas */
#define EST_DATOS_EN_COLA       (1UL << 12)  /* hay registros esperando en la cola de SRAM2 */
#define EST_CALIDAD_QC_SENSOR   (1UL << 13)  /* IEC 61724-1 Cl. 12.2.1: rampa anómala o sensor congelado */

/* Fallas que ponen health_status (registro 5) a 0: I2C, SPI y W5500 */
#define EST_MASCARA_SALUD       (EST_FALLA_ADS1115 | EST_FALLA_SD | EST_FALLA_W5500)

void estado_marcar(uint32_t bits);
void estado_limpiar(uint32_t bits);
void estado_asignar(uint32_t bits, bool activo);
uint32_t estado_obtener(void);
bool estado_salud_ok(void);
bool estado_red_lista(void);

#endif /* ESTADO_SISTEMA_H */

/*
 * Servidor Modbus TCP sobre el W5500 (socket SOCK_MODBUS, puerto 502).
 *
 * Mapa de registros Holding en RAM: uint16_t modbus_holding_regs[100] (big-endian en la trama).
 * "Registro N" es la numeración base 1 de la tabla del proyecto; la dirección PDU que viaja en
 * la trama y el índice del arreglo son N - 1.
 *
 *  Reg  PDU  Variable                     Escala / tipo
 *   1    0   Irradiancia G_POA             x REG_ESCALA_IRRADIANCIA (10), uint16 (0xFFFF = inválido)
 *   2    1   Temperatura de módulo T_mod   x REG_ESCALA_TEMPERATURA (100), int16 (0x8000 = inválido)
 *   3    2   Temperatura ambiente T_amb    x REG_ESCALA_TEMPERATURA (100), int16 (0x8000 = inválido)
 *   4    3   Índice UV / auxiliar          x REG_ESCALA_UV (100), uint16 (0xFFFF = inválido)
 *   5    4   Health status                 1 = OK, 0 = falla I2C/SPI/W5500
 *   6    5   V_PV1 (Huawei 32016)          x10 V, int16 (0x8000 = inválido)
 *   7    6   I_PV1 (Huawei 32017)          x100 A, int16 (0x8000 = inválido)
 *   8    7   P_AC  (Huawei 32080)          1 W, int16 (0x8000 = inválido)
 *   9    8   E_today (Huawei 32114)        x100 kWh (0.01 kWh), uint16 (0xFFFF = inválido)
 *  10    9   Frecuencia red (Huawei 32085) x100 Hz, uint16 (0xFFFF = inválido)
 *  11   10   Temp. inversor (Huawei 32087) x10 °C, int16 (0x8000 = inválido)
 *  12   11   Estado inversor (Huawei 32089) código hex U16 (0xFFFF = inválido)
 *  13   12   system_alarms                 mapa de bits (ver estado_sistema.h)
 *  14   13   V_PV2 (Huawei 32018)          x10 V, int16 (0x8000 = inválido)
 *  15   14   I_PV2 (Huawei 32019)          x100 A, int16 (0x8000 = inválido)
 *  16   15   P_DC total (Huawei 32064)     1 W, int16 (0x8000 = inválido)
 *  17   16   V_AC fase A (Huawei 32069)    x10 V, uint16 (0xFFFF = inválido)
 *  18   17   I_AC fase A (Huawei 32072)    x100 A, int16 (0x8000 = inválido)
 *  19   18   Alarma 1 Huawei (32008)       bitfield U16 (red eléctrica)
 *  20   19   Alarma 2 Huawei (32009)       bitfield U16 (aislamiento/temp.)
 *  Diagnóstico de resiliencia (se calcula en el momento de cada lectura):
 *  21   20   Causa del último reset        CausaReset_t (resilience.h)
 *  22   21   Reinicios no planificados     contador (IWDG, BOR, HardFault, pila, heap, error)
 *  23   22   PC de la última HardFault     16 bits altos
 *  24   23   PC de la última HardFault     16 bits bajos
 *  25   24   Registros en la cola SRAM2    pendientes de volcar a la microSD
 *  26   25   Registros perdidos            la cola se llenó y sobrescribió (16 bits bajos)
 *  27   26   Fallos del bus SPI1           errores de la HAL + plazos vencidos de xSPIMutex
 *  28   27   Tiempo activo (min)           16 bits altos
 *  29   28   Tiempo activo (min)           16 bits bajos
 *  30   29   E_total Hi (Huawei 32106)     16 bits altos (0.01 kWh)
 *  31   30   E_total Lo (Huawei 32106)     16 bits bajos (0.01 kWh)
 *  32   31   Pila mínima libre (RTOS)      bytes libres de la tarea más ajustada (uint16)
 *  33   32   Heap mínimo histórico (RTOS)  bytes libres mínimos en heap_4 (uint16)
 *  34   33   Errores RS-485 / Huawei       contador de timeouts/CRC/trama acumulados (uint16)
 *  Extensión IEC 61724-1:2021 Clase B (promedios de 1 min, factor de potencia y calidad):
 *  35   34   Factor de potencia (32084)    x1000, int16 (0x8000 = inválido)
 *  36   35   G_POA promedio 1 min          x10 W/m2, uint16 (0xFFFF = inválido)
 *  37   36   T_mod promedio 1 min          x100 °C, int16 (0x8000 = inválido)
 *  38   37   T_amb promedio 1 min          x100 °C, int16 (0x8000 = inválido)
 *  39   38   P_AC promedio 1 min           1 W, int16 (0x8000 = inválido)
 *  40   39   V_AC promedio 1 min           x10 V, uint16 (0xFFFF = inválido)
 *  41   40   I_AC promedio 1 min           x100 A, int16 (0x8000 = inválido)
 *  42   41   PR intervalo 1 min            x100 %, uint16 (0xFFFF = noche/inválido)
 *  43   42   PR'25°C intervalo 1 min       x100 %, uint16 (0xFFFF = noche/inválido)
 *  44   43   Completitud de muestras 1 min x100 % (0..10000), uint16
 *  45..52    Reservados                    0
 *  53..100   Memoria libre del arreglo     0
 *
 * Registro de control (FC06): dirección PDU 0x0064. Escribir 0xDEAD reinicia el micro.
 * Funciones: FC03 (Read Holding Registers, dentro de las 100 posiciones) y FC06.
 * Unit ID aceptados: 1 y 255; las tramas con otro Unit ID se descartan sin respuesta.
 */
#ifndef MODBUS_SERVER_H
#define MODBUS_SERVER_H

#include <stdbool.h>
#include <stdint.h>
#include "huawei_sun2000.h"
#include "processing.h"
#include "sensors.h"

/* Búferes de trama: el máximo de FC03 con 52 registros son 7 (MBAP) + 2 + 104 = 113 bytes.
 * 256 deja margen para tramas pegadas (pipelining) sin riesgo de desbordamiento. */
#define MODBUS_TCP_BUF_TAM      256U

/* Tamaño del arreglo de registros en RAM */
#define MODBUS_NUM_REGISTROS    100U

/* Índices (= dirección PDU) de los registros con contenido */
#define REG_IDX_G_POA           0U
#define REG_IDX_T_MOD           1U
#define REG_IDX_T_AMB           2U
#define REG_IDX_UV              3U
#define REG_IDX_HEALTH          4U
#define REG_IDX_V_PV1           5U
#define REG_IDX_I_PV1           6U
#define REG_IDX_P_AC            7U
#define REG_IDX_E_TODAY         8U
#define REG_IDX_FRECUENCIA_RED  9U
#define REG_IDX_T_INVERSOR      10U
#define REG_IDX_INV_STATUS      11U
#define REG_IDX_ALARMAS         12U
#define REG_IDX_V_PV2           13U
#define REG_IDX_I_PV2           14U
#define REG_IDX_P_DC            15U
#define REG_IDX_V_AC            16U
#define REG_IDX_I_AC            17U
#define REG_IDX_ALARM_1         18U
#define REG_IDX_ALARM_2         19U
#define REG_IDX_CAUSA_RESET     20U
#define REG_IDX_REINICIOS       21U
#define REG_IDX_FALLA_PC_HI     22U
#define REG_IDX_FALLA_PC_LO     23U
#define REG_IDX_COLA_PENDIENTES 24U
#define REG_IDX_COLA_PERDIDOS   25U
#define REG_IDX_SPI_FALLOS      26U
#define REG_IDX_ACTIVO_MIN_HI   27U
#define REG_IDX_ACTIVO_MIN_LO   28U
#define REG_IDX_DIAG_ULTIMO     REG_IDX_ACTIVO_MIN_LO
#define REG_IDX_E_TOTAL_HI      29U
#define REG_IDX_E_TOTAL_LO      30U
#define REG_IDX_PILA_MIN_B      31U
#define REG_IDX_HEAP_MIN_B      32U
#define REG_IDX_INV_ERRORES     33U
#define REG_IDX_POWER_FACTOR    34U
#define REG_IDX_G_POA_1M        35U
#define REG_IDX_T_MOD_1M        36U
#define REG_IDX_T_AMB_1M        37U
#define REG_IDX_P_AC_1M         38U
#define REG_IDX_V_AC_1M         39U
#define REG_IDX_I_AC_1M         40U
#define REG_IDX_PR_1M           41U
#define REG_IDX_PR25_1M         42U
#define REG_IDX_COMPLETITUD     43U

/* Mapa de registros Holding. Se escribe solo con modbus_regs_*() (secciones críticas). */
extern uint16_t modbus_holding_regs[MODBUS_NUM_REGISTROS];

/* Publica la medición instantánea de los sensores en los registros 1..4 */
void modbus_regs_actualizar_sensores(const Medicion_t *medicion);

/* Publica los registros del inversor Huawei SUN2000 (registros 6..12, 14..20, 30..31, 35) */
void modbus_regs_actualizar_inversor(const DatosInversor_t *datos);

/* Publica los promedios de 1 min (IEC 61724-1 §6.1), PR/PR'25°C y completitud (registros 36..44) */
void modbus_regs_actualizar_promedios_1m(const Promedio_t *sens, const PromedioInversor_t *inv,
                                         const PerformanceRatio_t *pr, bool pr_valido);

/* Valores del inversor en unidades físicas (registros 6, 7 y 8).
 * Devuelve false mientras no haya fuente de datos (bit EST_INVERSOR_NO_DISP). */
bool modbus_regs_leer_inversor(float *v_pv1, float *i_pv1, float *p_ac);

/* Instantánea extendida del inversor para respaldo completo en microSD (IEC 61724-1) */
typedef struct
{
    float v_pv1;
    float i_pv1;
    float p_ac;
    float v_ac;
    float i_ac;
    float pf;
    float e_today;
    float t_inv;
    uint16_t status;
} InversorLog_t;

bool modbus_regs_leer_inversor_log(InversorLog_t *out);

/* Atiende el socket Modbus una vez: llamar periódicamente desde vTaskModbus con el enlace activo.
 * Devuelve false si el W5500 parece atascado (CLOSE_WAIT persistente o datos imposibles):
 * el llamador debe aplicar el reset físico del chip. */
bool modbus_server_atender(void);

/* Cierra el socket (enlace caído o W5500 reiniciado); el siguiente ciclo lo reabre */
void modbus_server_cerrar(void);

#endif /* MODBUS_SERVER_H */

/*
 * Servidor Modbus TCP. Solo lo ejecuta la tarea vTaskModbus; el mapa de registros lo escribe
 * además la tarea de sensores, por eso se accede a él con secciones críticas cortas.
 *
 * Trama Modbus TCP (ADU):
 *   MBAP: Transaction ID (2) | Protocol ID (2) = 0 | Length (2) = Unit ID + PDU | Unit ID (1)
 *   PDU:  Function code (1) | datos
 */
#include "modbus_server.h"
#include "config.h"
#include "estado_sistema.h"
#include "log.h"
#include "main.h"
#include "cola_sram2.h"
#include "resilience.h"
#include "sd_logger.h"
#include "spi1_bus.h"
#include "socket.h"
#include "FreeRTOS.h"
#include "task.h"
#include <stdbool.h>
#include <string.h>

#define MBAP_TAM                7U      /* cabecera incluyendo el Unit ID */
#define MBAP_LONGITUD_MIN       2U      /* Unit ID + código de función */
#define MBAP_LONGITUD_MAX       (MODBUS_TCP_BUF_TAM - 6U)

#define FC_READ_HOLDING         0x03U
#define FC_WRITE_SINGLE         0x06U

#define EXC_FUNCION_ILEGAL      0x01U
#define EXC_DIRECCION_ILEGAL    0x02U
#define EXC_VALOR_ILEGAL        0x03U

#define FC03_CANTIDAD_MAX       125U    /* límite del protocolo */
#define LONGITUD_PDU_FC03_FC06  6U      /* Unit ID + FC + 2 dirección + 2 cantidad/valor */

/* Ciclos de PERIODO_MODBUS_MS que se tolera un estado transitorio antes de cerrar (5 s) */
#define CICLOS_TRANSITORIO_MAX  (5000U / PERIODO_MODBUS_MS)
/* Ciclos en SOCK_CLOSE_WAIT tras los que se considera el W5500 atascado (3 s) */
#define CICLOS_CLOSE_WAIT_MAX   (3000U / PERIODO_MODBUS_MS)
/* Búfer de recepción de cada socket del W5500 (2 KB): un Sn_RX_RSR mayor es imposible */
#define W5500_TAM_BUFER_SOCKET  2048U

static uint8_t modbus_rx_buf[MODBUS_TCP_BUF_TAM];
static uint8_t modbus_tx_buf[MODBUS_TCP_BUF_TAM];

uint16_t modbus_holding_regs[MODBUS_NUM_REGISTROS];

static uint32_t ciclos_transitorio[MODBUS_NUM_SOCKETS];
static uint32_t ciclos_close_wait[MODBUS_NUM_SOCKETS];
static uint32_t tramas_descartadas;

/* ---------------------------------------------------------------------------------------- */
/* Mapa de registros                                                                         */
/* ---------------------------------------------------------------------------------------- */

static uint16_t escalar_u16(float valor, float escala, bool valido)
{
    float escalado;

    if (!valido)
    {
        return REG_INVALIDO_U16;
    }
    escalado = (valor * escala) + 0.5f;
    if (escalado < 0.0f)
    {
        return 0U;
    }
    if (escalado >= (float)(REG_INVALIDO_U16 - 1U))
    {
        return REG_INVALIDO_U16 - 1U;   /* saturación sin confundirse con "inválido" */
    }
    return (uint16_t)escalado;
}

static uint16_t escalar_i16(float valor, float escala, bool valido)
{
    float escalado;
    int32_t entero;

    if (!valido)
    {
        return REG_INVALIDO_I16;
    }
    escalado = valor * escala;
    entero = (int32_t)((escalado >= 0.0f) ? (escalado + 0.5f) : (escalado - 0.5f));
    if (entero > INT16_MAX)
    {
        entero = INT16_MAX;
    }
    if (entero < -INT16_MAX)
    {
        entero = -INT16_MAX;            /* -32768 queda reservado como "inválido" */
    }
    return (uint16_t)(int16_t)entero;   /* complemento a 2 */
}

void modbus_regs_actualizar_sensores(const Medicion_t *medicion)
{
    uint16_t g = escalar_u16(medicion->g_poa, REG_ESCALA_IRRADIANCIA, medicion->g_valida);
    uint16_t t_mod = escalar_i16(medicion->t_mod, REG_ESCALA_TEMPERATURA, medicion->t_mod_valida);
    uint16_t t_amb = escalar_i16(medicion->t_amb, REG_ESCALA_TEMPERATURA, medicion->t_amb_valida);
    uint16_t uv = escalar_u16(medicion->uv, REG_ESCALA_UV, medicion->uv_valida);

    taskENTER_CRITICAL();
    modbus_holding_regs[REG_IDX_G_POA] = g;
    modbus_holding_regs[REG_IDX_T_MOD] = t_mod;
    modbus_holding_regs[REG_IDX_T_AMB] = t_amb;
    modbus_holding_regs[REG_IDX_UV] = uv;
    taskEXIT_CRITICAL();
}

void modbus_regs_actualizar_inversor(const DatosInversor_t *datos)
{
    uint16_t v_pv1 = escalar_i16(datos->pv1_v, 10.0f, datos->valido_pv);
    uint16_t i_pv1 = escalar_i16(datos->pv1_i, 100.0f, datos->valido_pv);
    uint16_t v_pv2 = escalar_i16(datos->pv2_v, 10.0f, datos->valido_pv);
    uint16_t i_pv2 = escalar_i16(datos->pv2_i, 100.0f, datos->valido_pv);
    uint16_t p_dc = escalar_i16((float)datos->p_dc_w, 1.0f, datos->valido_potencia);
    uint16_t v_ac = escalar_u16(datos->v_ac_v, 10.0f, datos->valido_potencia);
    uint16_t i_ac = escalar_i16(datos->i_ac_a, 100.0f, datos->valido_potencia);
    uint16_t p_ac = escalar_i16((float)datos->p_ac_w, 1.0f, datos->valido_potencia);
    uint16_t pf = escalar_i16(datos->power_factor, 1000.0f, datos->valido_potencia);
    uint16_t freq = escalar_u16(datos->grid_freq_hz, 100.0f, datos->valido_potencia);
    uint16_t t_inv = escalar_i16(datos->t_inv_c, 10.0f, datos->valido_potencia);
    uint16_t status = datos->valido_potencia ? datos->inv_status : REG_INVALIDO_U16;
    uint16_t alarm_1 = datos->valido_alarmas ? datos->alarm_1 : 0U;
    uint16_t alarm_2 = datos->valido_alarmas ? datos->alarm_2 : 0U;
    uint16_t e_today = REG_INVALIDO_U16;
    uint16_t e_tot_hi = 0U;
    uint16_t e_tot_lo = 0U;

    if (datos->valido_energia)
    {
        uint32_t hoy = datos->e_today_x100;
        e_today = (hoy >= (uint32_t)(REG_INVALIDO_U16 - 1U)) ? (REG_INVALIDO_U16 - 1U) : (uint16_t)hoy;
        e_tot_hi = (uint16_t)(datos->e_total_x100 >> 16);
        e_tot_lo = (uint16_t)(datos->e_total_x100 & 0xFFFFU);
    }

    taskENTER_CRITICAL();
    modbus_holding_regs[REG_IDX_V_PV1] = v_pv1;
    modbus_holding_regs[REG_IDX_I_PV1] = i_pv1;
    modbus_holding_regs[REG_IDX_P_AC] = p_ac;
    modbus_holding_regs[REG_IDX_E_TODAY] = e_today;
    modbus_holding_regs[REG_IDX_FRECUENCIA_RED] = freq;
    modbus_holding_regs[REG_IDX_T_INVERSOR] = t_inv;
    modbus_holding_regs[REG_IDX_INV_STATUS] = status;
    modbus_holding_regs[REG_IDX_V_PV2] = v_pv2;
    modbus_holding_regs[REG_IDX_I_PV2] = i_pv2;
    modbus_holding_regs[REG_IDX_P_DC] = p_dc;
    modbus_holding_regs[REG_IDX_V_AC] = v_ac;
    modbus_holding_regs[REG_IDX_I_AC] = i_ac;
    modbus_holding_regs[REG_IDX_ALARM_1] = alarm_1;
    modbus_holding_regs[REG_IDX_ALARM_2] = alarm_2;
    modbus_holding_regs[REG_IDX_E_TOTAL_HI] = e_tot_hi;
    modbus_holding_regs[REG_IDX_E_TOTAL_LO] = e_tot_lo;
    modbus_holding_regs[REG_IDX_POWER_FACTOR] = pf;
    taskEXIT_CRITICAL();
}

void modbus_regs_actualizar_promedios_1m(const Promedio_t *sens, const PromedioInversor_t *inv,
                                         const PerformanceRatio_t *pr, bool pr_valido)
{
    bool g_ok = (sens != NULL) && (sens->n_g > 0U);
    bool t_mod_ok = (sens != NULL) && (sens->n_t_mod > 0U);
    bool t_amb_ok = (sens != NULL) && (sens->n_t_amb > 0U);
    bool inv_ok = (inv != NULL) && (inv->n_muestras > 0U);
    float comp_pct = 0.0f;

    if ((sens != NULL) && (sens->n_muestras > 0U))
    {
        uint32_t validas = (uint32_t)sens->n_g + (uint32_t)sens->n_t_mod + (uint32_t)sens->n_t_amb;
        comp_pct = (100.0f * (float)validas) / (3.0f * (float)sens->n_muestras);
        if (comp_pct > 100.0f)
        {
            comp_pct = 100.0f;
        }
    }

    uint16_t g_1m = escalar_u16(g_ok ? sens->g_poa : 0.0f, REG_ESCALA_IRRADIANCIA, g_ok);
    uint16_t tm_1m = escalar_i16(t_mod_ok ? sens->t_mod : 0.0f, REG_ESCALA_TEMPERATURA, t_mod_ok);
    uint16_t ta_1m = escalar_i16(t_amb_ok ? sens->t_amb : 0.0f, REG_ESCALA_TEMPERATURA, t_amb_ok);
    uint16_t pac_1m = escalar_i16(inv_ok ? inv->p_ac_w : 0.0f, 1.0f, inv_ok);
    uint16_t vac_1m = escalar_u16(inv_ok ? inv->v_ac_v : 0.0f, 10.0f, inv_ok);
    uint16_t iac_1m = escalar_i16(inv_ok ? inv->i_ac_a : 0.0f, 100.0f, inv_ok);
    uint16_t pr_1m = escalar_u16((pr_valido && (pr != NULL)) ? pr->pr_inst : 0.0f, 100.0f,
                                 pr_valido && (pr != NULL));
    uint16_t pr25_1m = escalar_u16((pr_valido && (pr != NULL) && pr->pr_25c_valido) ? pr->pr_25c : 0.0f, 100.0f,
                                   pr_valido && (pr != NULL) && pr->pr_25c_valido);
    uint16_t comp = escalar_u16(comp_pct, 100.0f, true);

    taskENTER_CRITICAL();
    modbus_holding_regs[REG_IDX_G_POA_1M] = g_1m;
    modbus_holding_regs[REG_IDX_T_MOD_1M] = tm_1m;
    modbus_holding_regs[REG_IDX_T_AMB_1M] = ta_1m;
    modbus_holding_regs[REG_IDX_P_AC_1M] = pac_1m;
    modbus_holding_regs[REG_IDX_V_AC_1M] = vac_1m;
    modbus_holding_regs[REG_IDX_I_AC_1M] = iac_1m;
    modbus_holding_regs[REG_IDX_PR_1M] = pr_1m;
    modbus_holding_regs[REG_IDX_PR25_1M] = pr25_1m;
    modbus_holding_regs[REG_IDX_COMPLETITUD] = comp;
    taskEXIT_CRITICAL();
}

bool modbus_regs_leer_inversor(float *v_pv1, float *i_pv1, float *p_ac)
{
    uint16_t v;
    uint16_t i;
    uint16_t p;

    if ((estado_obtener() & EST_INVERSOR_NO_DISP) != 0U)
    {
        return false;
    }
    taskENTER_CRITICAL();
    v = modbus_holding_regs[REG_IDX_V_PV1];
    i = modbus_holding_regs[REG_IDX_I_PV1];
    p = modbus_holding_regs[REG_IDX_P_AC];
    taskEXIT_CRITICAL();

    if ((v == REG_INVALIDO_I16) || (i == REG_INVALIDO_I16) || (p == REG_INVALIDO_I16))
    {
        return false;
    }

    *v_pv1 = (float)(int16_t)v / 10.0f;    /* x10 V */
    *i_pv1 = (float)(int16_t)i / 100.0f;   /* x100 A */
    /* Filtrado nocturno IEC 61724-1: autoconsumo negativo en espera se fuerza a 0 W */
    *p_ac = ((int16_t)p > 0) ? (float)(int16_t)p : 0.0f;
    return true;
}

bool modbus_regs_leer_inversor_log(InversorLog_t *out)
{
    uint16_t v_pv1, i_pv1, p_ac, v_ac, i_ac, pf, e_today, t_inv, st;

    if ((out == NULL) || ((estado_obtener() & EST_INVERSOR_NO_DISP) != 0U))
    {
        return false;
    }
    taskENTER_CRITICAL();
    v_pv1 = modbus_holding_regs[REG_IDX_V_PV1];
    i_pv1 = modbus_holding_regs[REG_IDX_I_PV1];
    p_ac = modbus_holding_regs[REG_IDX_P_AC];
    v_ac = modbus_holding_regs[REG_IDX_V_AC];
    i_ac = modbus_holding_regs[REG_IDX_I_AC];
    pf = modbus_holding_regs[REG_IDX_POWER_FACTOR];
    e_today = modbus_holding_regs[REG_IDX_E_TODAY];
    t_inv = modbus_holding_regs[REG_IDX_T_INVERSOR];
    st = modbus_holding_regs[REG_IDX_INV_STATUS];
    taskEXIT_CRITICAL();

    if ((v_pv1 == REG_INVALIDO_I16) || (i_pv1 == REG_INVALIDO_I16) || (p_ac == REG_INVALIDO_I16))
    {
        return false;
    }

    out->v_pv1 = (float)(int16_t)v_pv1 / 10.0f;
    out->i_pv1 = (float)(int16_t)i_pv1 / 100.0f;
    out->p_ac = ((int16_t)p_ac > 0) ? (float)(int16_t)p_ac : 0.0f;
    out->v_ac = (v_ac != REG_INVALIDO_U16) ? ((float)v_ac / 10.0f) : 0.0f;
    out->i_ac = (i_ac != REG_INVALIDO_I16) ? ((float)(int16_t)i_ac / 100.0f) : 0.0f;
    out->pf = (pf != REG_INVALIDO_I16) ? ((float)(int16_t)pf / 1000.0f) : 0.0f;
    out->e_today = (e_today != REG_INVALIDO_U16) ? ((float)e_today / 100.0f) : 0.0f;
    out->t_inv = (t_inv != REG_INVALIDO_I16) ? ((float)(int16_t)t_inv / 10.0f) : 0.0f;
    out->status = (st != REG_INVALIDO_U16) ? st : 0U;
    return true;
}

/* Copia coherente del bloque pedido, con los registros de estado calculados en el momento
 * de la lectura (así reflejan el estado actual y no el del último muestreo) */
static void instantanea_registros(uint16_t direccion, uint16_t cantidad, uint16_t *registros)
{
    uint16_t salud = estado_salud_ok() ? 1U : 0U;
    uint16_t alarmas = (uint16_t)(estado_obtener() & 0xFFFFU);
    uint32_t pc = resilience_pc_falla();
    uint32_t activo_min = resilience_segundos_activo() / 60U;
    uint16_t diagnostico[REG_IDX_DIAG_ULTIMO - REG_IDX_CAUSA_RESET + 1U];
    uint16_t pila_min = resilience_pila_min_bytes();
    uint16_t heap_min = resilience_heap_min_bytes();
    uint16_t inv_err = (uint16_t)(huawei_sun2000_errores() & 0xFFFFU);

    diagnostico[REG_IDX_CAUSA_RESET - REG_IDX_CAUSA_RESET] = (uint16_t)resilience_causa_reset();
    diagnostico[REG_IDX_REINICIOS - REG_IDX_CAUSA_RESET] = (uint16_t)resilience_contador_reinicios();
    diagnostico[REG_IDX_FALLA_PC_HI - REG_IDX_CAUSA_RESET] = (uint16_t)(pc >> 16);
    diagnostico[REG_IDX_FALLA_PC_LO - REG_IDX_CAUSA_RESET] = (uint16_t)(pc & 0xFFFFU);
    diagnostico[REG_IDX_COLA_PENDIENTES - REG_IDX_CAUSA_RESET] = cola_pendientes();
    diagnostico[REG_IDX_COLA_PERDIDOS - REG_IDX_CAUSA_RESET] = (uint16_t)cola_perdidos();
    diagnostico[REG_IDX_SPI_FALLOS - REG_IDX_CAUSA_RESET] =
        (uint16_t)(spi1_errores() + spi1_timeouts_mutex());
    diagnostico[REG_IDX_ACTIVO_MIN_HI - REG_IDX_CAUSA_RESET] = (uint16_t)(activo_min >> 16);
    diagnostico[REG_IDX_ACTIVO_MIN_LO - REG_IDX_CAUSA_RESET] = (uint16_t)(activo_min & 0xFFFFU);

    taskENTER_CRITICAL();
    modbus_holding_regs[REG_IDX_HEALTH] = salud;
    modbus_holding_regs[REG_IDX_ALARMAS] = alarmas;
    memcpy(&modbus_holding_regs[REG_IDX_CAUSA_RESET], diagnostico, sizeof(diagnostico));
    modbus_holding_regs[REG_IDX_PILA_MIN_B] = pila_min;
    modbus_holding_regs[REG_IDX_HEAP_MIN_B] = heap_min;
    modbus_holding_regs[REG_IDX_INV_ERRORES] = inv_err;
    memcpy(registros, &modbus_holding_regs[direccion], (size_t)cantidad * sizeof(uint16_t));
    taskEXIT_CRITICAL();
}

/* ---------------------------------------------------------------------------------------- */
/* Procesamiento de tramas                                                                   */
/* ---------------------------------------------------------------------------------------- */

static uint16_t leer_be16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static void escribir_be16(uint8_t *p, uint16_t valor)
{
    p[0] = (uint8_t)(valor >> 8);
    p[1] = (uint8_t)(valor & 0xFFU);
}

/* Copia Transaction ID, Protocol ID y Unit ID de la petición y fija el campo Length */
static void cabecera_respuesta(const uint8_t *peticion, uint8_t *respuesta, uint16_t longitud_pdu)
{
    respuesta[0] = peticion[0];
    respuesta[1] = peticion[1];
    respuesta[2] = 0U;
    respuesta[3] = 0U;
    escribir_be16(&respuesta[4], (uint16_t)(longitud_pdu + 1U));  /* + Unit ID */
    respuesta[6] = peticion[6];
}

static uint16_t respuesta_excepcion(const uint8_t *peticion, uint8_t *respuesta, uint8_t codigo)
{
    cabecera_respuesta(peticion, respuesta, 2U);
    respuesta[7] = (uint8_t)(peticion[7] | 0x80U);
    respuesta[8] = codigo;
    return MBAP_TAM + 2U;
}

/* FC03: lee registros consecutivos sin salirse del arreglo de 100 registros.
 * La consulta masiva típica es 1..52 (52 registros: 104 bytes de datos). En el peor caso
 * (100 registros) la respuesta ocupa 7 + 2 + 200 = 209 bytes, dentro de modbus_tx_buf. */
static uint16_t procesar_fc03(const uint8_t *peticion, uint16_t longitud_mbap, uint8_t *respuesta)
{
    uint16_t registros[MODBUS_NUM_REGISTROS];
    uint16_t direccion;
    uint16_t cantidad;
    uint16_t i;

    if (longitud_mbap != LONGITUD_PDU_FC03_FC06)
    {
        return respuesta_excepcion(peticion, respuesta, EXC_VALOR_ILEGAL);
    }
    direccion = leer_be16(&peticion[8]);
    cantidad = leer_be16(&peticion[10]);

    if ((cantidad == 0U) || (cantidad > FC03_CANTIDAD_MAX))
    {
        return respuesta_excepcion(peticion, respuesta, EXC_VALOR_ILEGAL);
    }
    if (((uint32_t)direccion + cantidad) > MODBUS_NUM_REGISTROS)
    {
        return respuesta_excepcion(peticion, respuesta, EXC_DIRECCION_ILEGAL);
    }

    instantanea_registros(direccion, cantidad, registros);

    cabecera_respuesta(peticion, respuesta, (uint16_t)(2U + (2U * cantidad)));
    respuesta[7] = FC_READ_HOLDING;
    respuesta[8] = (uint8_t)(2U * cantidad);
    for (i = 0U; i < cantidad; i++)
    {
        escribir_be16(&respuesta[9U + (2U * i)], registros[i]);
    }
    return (uint16_t)(MBAP_TAM + 2U + (2U * cantidad));
}

/* FC06: solo el registro de control acepta escritura, y solo con la clave de reinicio */
static uint16_t procesar_fc06(const uint8_t *peticion, uint16_t longitud_mbap, uint8_t *respuesta,
                              bool *pedir_reinicio)
{
    uint16_t direccion;
    uint16_t valor;

    if (longitud_mbap != LONGITUD_PDU_FC03_FC06)
    {
        return respuesta_excepcion(peticion, respuesta, EXC_VALOR_ILEGAL);
    }
    direccion = leer_be16(&peticion[8]);
    valor = leer_be16(&peticion[10]);

    if (direccion != MODBUS_REG_CONTROL)
    {
        return respuesta_excepcion(peticion, respuesta, EXC_DIRECCION_ILEGAL);
    }
    if (valor != MODBUS_CLAVE_RESET)
    {
        return respuesta_excepcion(peticion, respuesta, EXC_VALOR_ILEGAL);
    }

    /* Respuesta normal de FC06: eco exacto de la petición */
    memcpy(respuesta, peticion, MBAP_TAM + 5U);
    *pedir_reinicio = true;
    return MBAP_TAM + 5U;
}

/* Procesa una trama ya validada a nivel MBAP. Devuelve la longitud de la respuesta (0 = no responder). */
static uint16_t procesar_trama(const uint8_t *peticion, uint16_t longitud_mbap, uint8_t *respuesta,
                               bool *pedir_reinicio)
{
    uint8_t unit_id = peticion[6];

    if ((unit_id != MODBUS_UNIT_ID) && (unit_id != MODBUS_UNIT_ID_ANY))
    {
        return 0U;
    }
    switch (peticion[7])
    {
    case FC_READ_HOLDING:
        return procesar_fc03(peticion, longitud_mbap, respuesta);
    case FC_WRITE_SINGLE:
        return procesar_fc06(peticion, longitud_mbap, respuesta, pedir_reinicio);
    default:
        return respuesta_excepcion(peticion, respuesta, EXC_FUNCION_ILEGAL);
    }
}

/* ---------------------------------------------------------------------------------------- */
/* Socket                                                                                    */
/* ---------------------------------------------------------------------------------------- */

/* Vacía el búfer de recepción del W5500 sin procesar nada */
static void descartar_rx(uint8_t sn, uint16_t pendientes)
{
    while (pendientes > 0U)
    {
        uint16_t bloque = (pendientes > MODBUS_TCP_BUF_TAM) ? MODBUS_TCP_BUF_TAM : pendientes;
        int32_t leidos = recv(sn, modbus_rx_buf, bloque);

        if (leidos <= 0)
        {
            return;
        }
        pendientes = (uint16_t)(pendientes - (uint16_t)leidos);
    }
}

/* Envía la respuesta y, si era la orden de reinicio, ejecuta la secuencia:
 * 1) ACK Modbus ya enviado  2) vTaskDelay de 300 ms para que el W5500 termine de transmitir
 * 3) espera a que la microSD no esté a mitad de escritura  4) NVIC_SystemReset() con el motivo
 * registrado (causa "orden remota Modbus" en el siguiente arranque) */
static bool enviar_respuesta(uint8_t sn, uint16_t longitud, bool pedir_reinicio)
{
    int32_t enviados = send(sn, modbus_tx_buf, longitud);

    if (enviados != (int32_t)longitud)
    {
        log_printf("[MB] error al enviar la respuesta (%ld)\r\n", (long)enviados);
        return false;
    }
    if (pedir_reinicio)
    {
        log_printf("[MB] clave 0xDEAD recibida: reinicio remoto en %u ms\r\n", MODBUS_RETARDO_RESET_MS);
        vTaskDelay(pdMS_TO_TICKS(MODBUS_RETARDO_RESET_MS));
        sd_logger_bloquear_para_reinicio();
        resilience_reiniciar(CAUSA_SW_MODBUS);
    }
    return true;
}

/* Devuelve false si el W5500 informa algo imposible (hay que reiniciarlo) */
static bool atender_conexion(uint8_t sn)
{
    uint16_t disponibles = getSn_RX_RSR(sn);
    uint16_t desplazamiento = 0U;
    int32_t leidos;

    if (disponibles == 0U)
    {
        return true;
    }
    /* El búfer RX del socket es de 2 KB: un valor mayor es una lectura SPI corrupta */
    if (disponibles > W5500_TAM_BUFER_SOCKET)
    {
        log_printf("[MB] Sn_RX_RSR imposible (%u)\r\n", disponibles);
        return false;
    }
    /* Más datos de los que caben en el búfer: no puede ser tráfico Modbus legítimo */
    if (disponibles > MODBUS_TCP_BUF_TAM)
    {
        descartar_rx(sn, disponibles);
        tramas_descartadas++;
        log_printf("[MB] %u bytes recibidos superan el búfer: descartados\r\n", disponibles);
        return true;
    }

    leidos = recv(sn, modbus_rx_buf, disponibles);
    if (leidos <= 0)
    {
        /* SOCKERR_SOCKSTATUS / SOCKERR_SOCKCLOSED: el cliente cerró el canal mientras se leía */
        log_printf("[MB] error en recv (%ld): cerrando la conexión\r\n", (long)leidos);
        if (disconnect(sn) != SOCK_OK)
        {
            (void)close(sn);
        }
        return true;
    }

    /* Puede haber varias tramas seguidas: se valida cada cabecera MBAP antes de procesarla */
    while (desplazamiento < (uint16_t)leidos)
    {
        const uint8_t *trama = &modbus_rx_buf[desplazamiento];
        uint16_t restantes = (uint16_t)((uint16_t)leidos - desplazamiento);
        uint16_t protocolo;
        uint16_t longitud_mbap;
        uint16_t longitud_respuesta;
        bool pedir_reinicio = false;

        /* Validación defensiva de la cabecera MBAP:
         *  - tienen que estar completos la cabecera y el código de función
         *  - Protocol ID = 0 (Modbus)
         *  - Length dentro de [2, tamaño útil del búfer]
         *  - la trama declarada no puede ser más larga que los bytes realmente recibidos */
        if (restantes < (MBAP_TAM + 1U))
        {
            tramas_descartadas++;
            break;
        }
        protocolo = leer_be16(&trama[2]);
        longitud_mbap = leer_be16(&trama[4]);
        if ((protocolo != 0U) || (longitud_mbap < MBAP_LONGITUD_MIN) || (longitud_mbap > MBAP_LONGITUD_MAX) ||
            ((6U + longitud_mbap) > restantes))
        {
            tramas_descartadas++;
            log_printf("[MB] trama MBAP inválida (proto=%u, len=%u, recibidos=%u): descartada\r\n", protocolo,
                       longitud_mbap, restantes);
            break;
        }

        longitud_respuesta = procesar_trama(trama, longitud_mbap, modbus_tx_buf, &pedir_reinicio);
        if ((longitud_respuesta > 0U) && !enviar_respuesta(sn, longitud_respuesta, pedir_reinicio))
        {
            break;
        }
        desplazamiento = (uint16_t)(desplazamiento + 6U + longitud_mbap);
    }
    return true;
}

static bool atender_socket(uint8_t indice)
{
    const uint8_t sn = (uint8_t)(SOCK_MODBUS_INICIO + indice);
    uint8_t estado_socket = getSn_SR(sn);
    int8_t ret;

    if ((estado_socket == SOCK_ESTABLISHED) || (estado_socket == SOCK_CLOSE_WAIT) ||
        (estado_socket == SOCK_CLOSED) || (estado_socket == SOCK_INIT) || (estado_socket == SOCK_LISTEN))
    {
        ciclos_transitorio[indice] = 0U;
    }
    if (estado_socket != SOCK_CLOSE_WAIT)
    {
        ciclos_close_wait[indice] = 0U;
    }

    switch (estado_socket)
    {
    case SOCK_ESTABLISHED:
        /* Conexión nueva: se limpia la interrupción de conexión del socket */
        if ((getSn_IR(sn) & Sn_IR_CON) != 0U)
        {
            uint8_t ip_cliente[4];

            setSn_IR(sn, Sn_IR_CON);
            getSn_DIPR(sn, ip_cliente);
            log_printf("[MB] cliente conectado en socket %u: %u.%u.%u.%u\r\n", sn, ip_cliente[0], ip_cliente[1],
                       ip_cliente[2], ip_cliente[3]);
        }
        if (!atender_conexion(sn))
        {
            return false;
        }
        break;

    case SOCK_CLOSE_WAIT:
        /* Si disconnect() no saca al socket de CLOSE_WAIT durante 3 s, el W5500 está atascado */
        if (++ciclos_close_wait[indice] >= CICLOS_CLOSE_WAIT_MAX)
        {
            ciclos_close_wait[indice] = 0U;
            return false;
        }
        /* El cliente cerró su lado: se termina el cierre ordenado (FIN) */
        ret = disconnect(sn);
        if (ret != SOCK_OK)
        {
            (void)close(sn);
        }
        break;

    case SOCK_CLOSED:
        ret = socket(sn, Sn_MR_TCP, MODBUS_TCP_PUERTO, 0x00);
        if (ret != (int8_t)sn)
        {
            log_printf("[MB] socket(%u) falló (%d)\r\n", sn, ret);
            break;
        }
        /* Keep-alive automático: detecta clientes que desaparecen sin cerrar la conexión */
        setSn_KPALVTR(sn, MODBUS_KEEPALIVE_5S);
        ret = listen(sn);
        if (ret != SOCK_OK)
        {
            log_printf("[MB] listen(%u) falló (%d)\r\n", sn, ret);
            (void)close(sn);
        }
        break;

    case SOCK_INIT:
        /* socket() abrió pero listen() no llegó a ejecutarse */
        if (listen(sn) != SOCK_OK)
        {
            (void)close(sn);
        }
        break;

    case SOCK_LISTEN:
        break;

    default:
        /* SYNRECV, FIN_WAIT, TIME_WAIT, LAST_ACK...: los resuelve el W5500 solo.
         * Si alguno se queda atascado, se fuerza el cierre. */
        if (++ciclos_transitorio[indice] >= CICLOS_TRANSITORIO_MAX)
        {
            ciclos_transitorio[indice] = 0U;
            (void)close(sn);
        }
        break;
    }
    return true;
}

bool modbus_server_atender(void)
{
    uint8_t i;

    for (i = 0U; i < MODBUS_NUM_SOCKETS; i++)
    {
        if (!atender_socket(i))
        {
            return false;
        }
    }
    return true;
}

void modbus_server_cerrar(void)
{
    uint8_t i;

    for (i = 0U; i < MODBUS_NUM_SOCKETS; i++)
    {
        (void)close((uint8_t)(SOCK_MODBUS_INICIO + i));
        ciclos_transitorio[i] = 0U;
        ciclos_close_wait[i] = 0U;
    }
}

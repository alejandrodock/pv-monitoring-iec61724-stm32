/*
 * Tarea de registro y persistencia (vTaskStorage).
 *
 * Flujo: cada minuto el promedio se convierte en un registro de punto fijo y se inserta en la
 * cola de SRAM2; desde la cola se vuelca en lotes a PVYYMMDD.CSV (respaldo DATA_LOG.CSV). Si la microSD falta, falla o
 * el PVD avisa de energía baja, los registros esperan en la cola (sobreviven a resets por
 * software y watchdog) y se vuelcan en orden cuando la tarjeta vuelve.
 *
 * Cada lote sigue la secuencia f_open -> f_write -> f_sync -> f_close: la FAT y el tamaño del
 * archivo quedan grabados al terminar cada lote. Los registros solo salen de la cola después de
 * un f_close correcto. Si algo falla, se desmonta el volumen y se vuelve a inicializar la
 * tarjeta más tarde (permite cambiarla en caliente). Solo esta tarea usa FatFs
 * (FF_FS_REENTRANT = 0).
 *
 * La tarea despierta cada segundo para dar su pulso de vida al supervisor del watchdog.
 */
#include "sd_logger.h"
#include "cola_sram2.h"
#include "config.h"
#include "estado_sistema.h"
#include "ff.h"
#include "huawei_sun2000.h"
#include "log.h"
#include "main.h"
#include "modbus_server.h"
#include "processing.h"
#include "resilience.h"
#include "rtc_sntp.h"
#include "sd_spi.h"
#include "sensors.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define CABECERA_CSV "fecha_hora,G_POA,T_mod,T_amb,V_PV1,I_PV1,P_AC,V_AC,I_AC,PF,E_today,T_inv,status,valid_pct\r\n"

#define TAM_LINEA               192U
#define TAM_CAMPO               16U
#define PERIODO_TAREA_MS        1000U
#define ESPERA_RED_INICIO_MS    15000U
#define SONDEO_RED_MS           500U
#define ESPERA_BLOQUEO_RESET_MS 2000U
#define LOTE_VOLCADO            16U     /* registros por apertura del archivo */
#define REINTENTO_MONTAJE_S     30U     /* sin tarjeta montada, reintento cada 30 s */

static SemaphoreHandle_t mutex_logger;
static FATFS volumen;
static FIL archivo;
static bool montado;
static char linea[TAM_LINEA];

void sd_logger_iniciar(void)
{
    mutex_logger = xSemaphoreCreateMutex();
    if (mutex_logger == NULL)
    {
        Error_Handler();
    }
}

void sd_logger_bloquear_para_reinicio(void)
{
    /* No se devuelve nunca: después de esto el micro se reinicia. Si la escritura en curso
     * no termina en el plazo, se reinicia igualmente (la orden remota tiene prioridad). */
    (void)xSemaphoreTake(mutex_logger, pdMS_TO_TICKS(ESPERA_BLOQUEO_RESET_MS));
}

/* ---------------------------------------------------------------------------------------- */
/* Registro en punto fijo                                                                    */
/* ---------------------------------------------------------------------------------------- */

static int16_t a_int16(float valor, float escala)
{
    float escalado = valor * escala;

    if (escalado > 32767.0f)
    {
        return INT16_MAX;
    }
    if (escalado < -32767.0f)
    {
        return -INT16_MAX;
    }
    return (int16_t)((escalado >= 0.0f) ? (escalado + 0.5f) : (escalado - 0.5f));
}

static uint16_t a_uint16(float valor, float escala)
{
    float escalado = (valor * escala) + 0.5f;

    if (escalado <= 0.0f)
    {
        return 0U;
    }
    if (escalado >= 65535.0f)
    {
        return UINT16_MAX;
    }
    return (uint16_t)escalado;
}

static void construir_registro(RegistroCola_t *r, const FechaHora_t *fecha, const Promedio_t *p, bool inversor,
                               const InversorLog_t *inv_log, float valid_pct)
{
    memset(r, 0, sizeof(*r));
    r->fecha = cola_empaquetar_fecha(fecha);
    r->valid_pct_x100 = a_uint16(valid_pct, 100.0f);
    if (p->n_g > 0U)
    {
        r->g_x10 = a_int16(p->g_poa, 10.0f);
        r->validez |= COLA_VALIDA_G;
    }
    if (p->n_t_mod > 0U)
    {
        r->t_mod_x100 = a_int16(p->t_mod, 100.0f);
        r->validez |= COLA_VALIDA_T_MOD;
    }
    if (p->n_t_amb > 0U)
    {
        r->t_amb_x100 = a_int16(p->t_amb, 100.0f);
        r->validez |= COLA_VALIDA_T_AMB;
    }
    if (inversor && (inv_log != NULL))
    {
        r->v_pv1_x10 = a_uint16(inv_log->v_pv1, 10.0f);
        r->i_pv1_x100 = a_uint16(inv_log->i_pv1, 100.0f);
        r->p_ac_w = a_uint16(inv_log->p_ac, 1.0f);
        r->v_ac_x10 = a_uint16(inv_log->v_ac, 10.0f);
        r->i_ac_x100 = a_uint16((inv_log->i_ac >= 0.0f) ? inv_log->i_ac : 0.0f, 100.0f);
        r->pf_x1000 = a_int16(inv_log->pf, 1000.0f);
        r->e_today_x100 = a_uint16(inv_log->e_today, 100.0f);
        r->t_inv_x10 = a_int16(inv_log->t_inv, 10.0f);
        r->inv_status = inv_log->status;
        r->validez |= COLA_VALIDO_INVERSOR;
    }
}

/* ---------------------------------------------------------------------------------------- */
/* Línea CSV                                                                                 */
/* ---------------------------------------------------------------------------------------- */

/* Campo numérico o vacío si la variable no es válida */
static void campo(char *destino, float valor, bool valido, uint8_t decimales)
{
    if (!valido || (formatear_decimal(destino, TAM_CAMPO, valor, decimales) == 0U))
    {
        destino[0] = '\0';
    }
}

/* Formato: YYYY-MM-DD HH:MM:SS,G_POA,T_mod,T_amb,V_PV1,I_PV1,P_AC,V_AC,I_AC,PF,E_today,T_inv,status,valid_pct
 * Las columnas del inversor quedan vacías mientras no haya fuente de datos */
static size_t componer_linea(const RegistroCola_t *r)
{
    FechaHora_t f;
    char g[TAM_CAMPO];
    char t_mod[TAM_CAMPO];
    char t_amb[TAM_CAMPO];
    char v_pv[TAM_CAMPO];
    char i_pv[TAM_CAMPO];
    char pot[TAM_CAMPO];
    char v_ac[TAM_CAMPO];
    char i_ac[TAM_CAMPO];
    char pf[TAM_CAMPO];
    char e_hoy[TAM_CAMPO];
    char t_inv[TAM_CAMPO];
    char st[TAM_CAMPO];
    char vpct[TAM_CAMPO];
    bool inversor = (r->validez & COLA_VALIDO_INVERSOR) != 0U;
    int n;

    cola_desempaquetar_fecha(r->fecha, &f);
    campo(g, (float)r->g_x10 / 10.0f, (r->validez & COLA_VALIDA_G) != 0U, 1U);
    campo(t_mod, (float)r->t_mod_x100 / 100.0f, (r->validez & COLA_VALIDA_T_MOD) != 0U, 2U);
    campo(t_amb, (float)r->t_amb_x100 / 100.0f, (r->validez & COLA_VALIDA_T_AMB) != 0U, 2U);
    campo(v_pv, (float)r->v_pv1_x10 / 10.0f, inversor, 1U);
    campo(i_pv, (float)r->i_pv1_x100 / 100.0f, inversor, 2U);
    campo(pot, (float)r->p_ac_w, inversor, 0U);
    campo(v_ac, (float)r->v_ac_x10 / 10.0f, inversor, 1U);
    campo(i_ac, (float)r->i_ac_x100 / 100.0f, inversor, 2U);
    campo(pf, (float)r->pf_x1000 / 1000.0f, inversor, 3U);
    campo(e_hoy, (float)r->e_today_x100 / 100.0f, inversor, 2U);
    campo(t_inv, (float)r->t_inv_x10 / 10.0f, inversor, 1U);
    if (inversor)
    {
        (void)snprintf(st, sizeof(st), "0x%04X", (unsigned)r->inv_status);
    }
    else
    {
        st[0] = '\0';
    }
    campo(vpct, (float)r->valid_pct_x100 / 100.0f, true, 1U);

    n = snprintf(linea, sizeof(linea),
                 "%04u-%02u-%02u %02u:%02u:%02u,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\r\n",
                 f.anio, f.mes, f.dia, f.hora, f.minuto, f.segundo,
                 g, t_mod, t_amb, v_pv, i_pv, pot, v_ac, i_ac, pf, e_hoy, t_inv, st, vpct);
    if ((n <= 0) || ((size_t)n >= sizeof(linea)))
    {
        return 0U;
    }
    return (size_t)n;
}

/* ---------------------------------------------------------------------------------------- */
/* Sistema de archivos                                                                       */
/* ---------------------------------------------------------------------------------------- */

static bool montar(void)
{
    /* opt = 1: monta ya (llama a disk_initialize), así el error se detecta aquí */
    FRESULT fr = f_mount(&volumen, "", 1);

    if (fr != FR_OK)
    {
        log_printf("[SD] no se pudo montar la microSD (FRESULT %d)\r\n", (int)fr);
        return false;
    }
    montado = true;
    log_printf("[SD] microSD montada\r\n");
    return true;
}

static void desmontar(void)
{
    (void)f_mount(NULL, "", 0);
    sd_spi_invalidar();
    montado = false;
}

static bool escribir_todo(const char *texto, UINT longitud)
{
    UINT escritos = 0U;
    FRESULT fr = f_write(&archivo, texto, longitud, &escritos);

    if ((fr != FR_OK) || (escritos != longitud))
    {
        log_printf("[SD] f_write falló (FRESULT %d, %u/%u bytes)\r\n", (int)fr, escritos, longitud);
        return false;
    }
    return true;
}

/* Nombre 8.3 del archivo CSV diario (compatible con FF_USE_LFN = 0, sin RAM extra):
 *   PVYYMMDD.CSV (p. ej. PV261209.CSV) cuando la fecha es válida, o DATA_LOG.CSV de respaldo. */
static void nombre_archivo_fecha(const FechaHora_t *f, char destino[16])
{
    if ((f->anio >= 2025U) && (f->anio <= 2099U) && (f->mes >= 1U) && (f->mes <= 12U) && (f->dia >= 1U) &&
        (f->dia <= 31U))
    {
        (void)snprintf(destino, 16U, SD_PREFIJO_LOG "%02u%02u%02u.CSV", (unsigned)(f->anio - 2000U),
                       (unsigned)f->mes, (unsigned)f->dia);
    }
    else
    {
        (void)snprintf(destino, 16U, "%s", SD_ARCHIVO_LOG);
    }
}

static bool misma_fecha(const FechaHora_t *a, const FechaHora_t *b)
{
    return (a->anio == b->anio) && (a->mes == b->mes) && (a->dia == b->dia);
}

/* Vuelca hasta LOTE_VOLCADO registros del mismo día: f_open -> f_write -> f_sync -> f_close.
 * Si el lote cruza medianoche se cierra el archivo del día actual y los registros del día nuevo
 * salen en el siguiente segundo hacia su propio archivo PVYYMMDD.CSV.
 * Devuelve false si la microSD falló (los registros siguen en la cola). */
static bool volcar_lote(void)
{
    RegistroCola_t registro;
    FechaHora_t fecha_lote;
    FechaHora_t fecha_reg;
    char nombre_archivo[16];
    ColaLectura_t lectura;
    FRESULT fr;
    size_t longitud;
    uint16_t k = 0U;
    uint16_t corruptos_inicio = 0U;
    bool escribio = false;
    bool ok = true;

    /* Busca el primer registro íntegro para determinar el archivo PVYYMMDD.CSV del lote */
    while (corruptos_inicio < LOTE_VOLCADO)
    {
        lectura = cola_leer(corruptos_inicio, &registro);
        if (lectura == COLA_FUERA_DE_RANGO)
        {
            if (corruptos_inicio > 0U)
            {
                cola_descartar(corruptos_inicio);
            }
            return true;
        }
        if (lectura == COLA_OK)
        {
            break;
        }
        log_printf("[COLA] registro corrupto descartado\r\n");
        corruptos_inicio++;
    }
    if (corruptos_inicio > 0U)
    {
        cola_descartar(corruptos_inicio);
        if (corruptos_inicio >= LOTE_VOLCADO)
        {
            return true;
        }
    }
    if (resilience_energia_baja())
    {
        return true;
    }

    cola_desempaquetar_fecha(registro.fecha, &fecha_lote);
    nombre_archivo_fecha(&fecha_lote, nombre_archivo);

    fr = f_open(&archivo, nombre_archivo, FA_OPEN_APPEND | FA_WRITE);
    if (fr != FR_OK)
    {
        log_printf("[SD] f_open(%s) falló (FRESULT %d)\r\n", nombre_archivo, (int)fr);
        return false;
    }
    if (f_size(&archivo) == 0U)
    {
        ok = escribir_todo(CABECERA_CSV, (UINT)strlen(CABECERA_CSV));
        escribio = ok;
    }

    for (k = 0U; ok && (k < LOTE_VOLCADO); k++)
    {
        /* Energía baja a mitad del lote: se cierra el archivo con lo escrito hasta aquí */
        if (resilience_energia_baja())
        {
            break;
        }
        lectura = cola_leer(k, &registro);
        if (lectura == COLA_FUERA_DE_RANGO)
        {
            break;
        }
        if (lectura == COLA_CORRUPTO)
        {
            log_printf("[COLA] registro corrupto descartado\r\n");
            continue;
        }
        cola_desempaquetar_fecha(registro.fecha, &fecha_reg);
        if ((k > 0U) && !misma_fecha(&fecha_lote, &fecha_reg))
        {
            /* Cruce de medianoche: el registro del día nuevo abre su archivo en el próximo ciclo */
            break;
        }
        longitud = componer_linea(&registro);
        if (longitud > 0U)
        {
            ok = escribir_todo(linea, (UINT)longitud);
            if (ok)
            {
                escribio = true;
            }
        }
    }

    /* f_sync solo si hubo escrituras; f_close siempre libera el objeto de archivo */
    if (escribio)
    {
        fr = f_sync(&archivo);
        if (fr != FR_OK)
        {
            log_printf("[SD] f_sync falló (FRESULT %d)\r\n", (int)fr);
            ok = false;
        }
    }
    fr = f_close(&archivo);
    if (fr != FR_OK)
    {
        log_printf("[SD] f_close falló (FRESULT %d)\r\n", (int)fr);
        ok = false;
    }

    if (ok && (k > 0U))
    {
        cola_descartar(k);
    }
    return ok;
}

/* Intenta vaciar la cola hacia la microSD (un lote por llamada) */
static void volcar_cola(bool reintentar_montaje)
{
    bool ok;

    if ((cola_pendientes() == 0U) || resilience_energia_baja())
    {
        return;
    }
    if (xSemaphoreTake(mutex_logger, portMAX_DELAY) != pdTRUE)
    {
        return;
    }
    if (!montado && (!reintentar_montaje || !montar()))
    {
        estado_marcar(EST_FALLA_SD);
        (void)xSemaphoreGive(mutex_logger);
        return;
    }
    ok = volcar_lote();
    if (!ok)
    {
        desmontar();
    }
    estado_asignar(EST_FALLA_SD, !ok);
    (void)xSemaphoreGive(mutex_logger);
}

/* ---------------------------------------------------------------------------------------- */
/* Tarea                                                                                     */
/* ---------------------------------------------------------------------------------------- */

/* PR del minuto (diagnóstico por consola): necesita P_AC del inversor y G_POA y T_mod promediadas */
static void informar_performance_ratio(const Promedio_t *p, bool inversor, float p_ac)
{
    PerformanceRatio_t pr;
    char pr_inst[TAM_CAMPO];
    char pr_25c[TAM_CAMPO];

    if (!inversor || (p->n_g == 0U))
    {
        return;
    }
    if (!processing_performance_ratio(p_ac, p->g_poa, p->t_mod, p->n_t_mod > 0U, &pr))
    {
        return;   /* noche: PR indefinido */
    }
    (void)formatear_decimal(pr_inst, sizeof(pr_inst), pr.pr_inst, 1U);
    (void)formatear_decimal(pr_25c, sizeof(pr_25c), pr.pr_25c, 1U);
    log_printf("[PR] PR_inst = %s %%  PR'25C = %s %%\r\n", pr_inst, pr.pr_25c_valido ? pr_25c : "--");
}

/* Promedio del minuto -> publicación Modbus IEC 61724-1 §6.1 + registro en la cola SRAM2 */
static void registrar_minuto(void)
{
    Promedio_t promedio;
    PromedioInversor_t inv_prom;
    InversorLog_t inv_log;
    PerformanceRatio_t pr;
    FechaHora_t fecha;
    RegistroCola_t registro;
    bool inversor;
    bool pr_valido = false;
    float valid_pct = 0.0f;

    sensors_tomar_promedio(&promedio);
    huawei_sun2000_tomar_promedio(&inv_prom);
    memset(&inv_log, 0, sizeof(inv_log));
    inversor = modbus_regs_leer_inversor_log(&inv_log);
    if (inv_prom.n_muestras > 0U)
    {
        inv_log.p_ac = inv_prom.p_ac_w;
        inv_log.v_ac = inv_prom.v_ac_v;
        inv_log.i_ac = inv_prom.i_ac_a;
        inv_log.pf = inv_prom.power_factor;
    }
    if (promedio.n_muestras > 0U)
    {
        uint32_t validas = (uint32_t)promedio.n_g + (uint32_t)promedio.n_t_mod + (uint32_t)promedio.n_t_amb;
        valid_pct = (100.0f * (float)validas) / (3.0f * (float)promedio.n_muestras);
        if (valid_pct > 100.0f)
        {
            valid_pct = 100.0f;
        }
    }

    memset(&pr, 0, sizeof(pr));
    if (inversor && (promedio.n_g > 0U))
    {
        pr_valido = processing_performance_ratio(inv_log.p_ac, promedio.g_poa, promedio.t_mod,
                                                 promedio.n_t_mod > 0U, &pr);
    }
    modbus_regs_actualizar_promedios_1m(&promedio, &inv_prom, &pr, pr_valido);

    if (!rtc_obtener(&fecha))
    {
        log_printf("[RTC] error de lectura del RTC: registro omitido\r\n");
        return;
    }
    informar_performance_ratio(&promedio, inversor, inv_log.p_ac);

    construir_registro(&registro, &fecha, &promedio, inversor, &inv_log, valid_pct);
    cola_insertar(&registro);
}

static void sincronizar_hora(bool *sincronizado, TickType_t *ultima)
{
    SntpResultado_t r;

    if (!estado_red_lista())
    {
        return;
    }
    if (*sincronizado && ((xTaskGetTickCount() - *ultima) < pdMS_TO_TICKS(SNTP_PERIODO_S * 1000U)))
    {
        return;
    }
    r = rtc_sntp_sincronizar();
    if (r == SNTP_OK)
    {
        *sincronizado = true;
        *ultima = xTaskGetTickCount();
    }
    else
    {
        log_printf("[SNTP] sincronización fallida (código %d), se reintentará\r\n", (int)r);
    }
}

void vTaskStorage(void *argumento)
{
    TickType_t ultimo_despertar;
    TickType_t ultima_sntp = 0U;
    TickType_t inicio;
    bool sntp_ok = false;
    Promedio_t descartado;
    uint32_t segundos = 0U;
    uint32_t espera_montaje = 0U;
    bool minuto_nuevo;
    bool energia_baja_anterior = false;

    (void)argumento;

    /* Monta la tarjeta al arrancar para que health_status refleje su estado desde el inicio */
    resilience_pulso(TAREA_ALMACENAMIENTO);
    if (xSemaphoreTake(mutex_logger, portMAX_DELAY) == pdTRUE)
    {
        estado_asignar(EST_FALLA_SD, !montar());
        (void)xSemaphoreGive(mutex_logger);
    }

    /* Primera sincronización: espera a que la red esté lista (W5500 + autonegociación PHY) */
    inicio = xTaskGetTickCount();
    while (!estado_red_lista() && ((xTaskGetTickCount() - inicio) < pdMS_TO_TICKS(ESPERA_RED_INICIO_MS)))
    {
        resilience_pulso(TAREA_ALMACENAMIENTO);
        vTaskDelay(pdMS_TO_TICKS(SONDEO_RED_MS));
    }
    resilience_pulso(TAREA_ALMACENAMIENTO);
    sincronizar_hora(&sntp_ok, &ultima_sntp);

    /* Descarta lo acumulado durante el arranque: el primer registro cubre un intervalo completo */
    sensors_tomar_promedio(&descartado);
    {
        PromedioInversor_t inv_descartado;
        huawei_sun2000_tomar_promedio(&inv_descartado);
        modbus_regs_actualizar_promedios_1m(NULL, NULL, NULL, false);
    }
    ultimo_despertar = xTaskGetTickCount();

    for (;;)
    {
        vTaskDelayUntil(&ultimo_despertar, pdMS_TO_TICKS(PERIODO_TAREA_MS));
        resilience_pulso(TAREA_ALMACENAMIENTO);

        /* La ISR del PVD no puede escribir en la consola: las transiciones se informan aquí */
        if (resilience_energia_baja() != energia_baja_anterior)
        {
            energia_baja_anterior = resilience_energia_baja();
            log_printf(energia_baja_anterior ? "[PVD] VDD < 2.9 V: escrituras en la microSD suspendidas\r\n"
                                             : "[PVD] VDD normal: se reanudan las escrituras en la microSD\r\n");
        }

        minuto_nuevo = (++segundos >= PERIODO_REGISTRO_S);
        if (minuto_nuevo)
        {
            segundos = 0U;
            registrar_minuto();
        }

        /* Con la tarjeta montada se vuelca un lote por segundo hasta vaciar la cola. Sin tarjeta,
         * se reintenta el montaje con cada registro nuevo y cada REINTENTO_MONTAJE_S. */
        if (++espera_montaje >= REINTENTO_MONTAJE_S)
        {
            espera_montaje = 0U;
            minuto_nuevo = true;
        }
        volcar_cola(minuto_nuevo);
        estado_asignar(EST_DATOS_EN_COLA, cola_pendientes() > 0U);

        if (segundos == 0U)
        {
            sincronizar_hora(&sntp_ok, &ultima_sntp);
        }
    }
}

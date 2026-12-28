/*
 * RTC nativo y cliente SNTP.
 *
 * Persistencia: el calendario del RTC y los registros de respaldo (RTC_BKPxR) están en el
 * dominio de respaldo, que no se borra con NVIC_SystemReset() ni con el reset por pin. El registro
 * RTC_BKP_DR31 guarda una marca que indica que la hora ya fue ajustada por SNTP (el resto de
 * registros de respaldo los usa resilience.c).
 *
 * SNTP: paquete de 48 bytes (LI = 0, VN = 4, Mode = 3 cliente). Se toma la marca Transmit
 * Timestamp del servidor (segundos desde 1900-01-01 UTC). En una LAN el retardo de ida y vuelta
 * es de milisegundos, despreciable frente a la resolución de 1 s del registro.
 * El socket SNTP se usa desde la tarea de almacenamiento mientras la tarea Modbus usa el suyo:
 * cada llamada a la API de sockets va entre network_tomar() y network_soltar() (ver network.c).
 */
#include "rtc_sntp.h"
#include "config.h"
#include "estado_sistema.h"
#include "log.h"
#include "main.h"
#include "network.h"
#include "socket.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"
#include <string.h>

#define RTC_MARCA_HORA_VALIDA   0x5A7E2026UL

#define NTP_TAM_PAQUETE         48U
#define NTP_LI_VN_MODO_CLIENTE  0x23U       /* LI = 0, VN = 4, Mode = 3 */
#define NTP_MODO_SERVIDOR       4U
#define NTP_LI_NO_SINCRONIZADO  3U
#define NTP_OFFSET_UNIX         2208988800UL /* segundos entre 1900-01-01 y 1970-01-01 */
#define SNTP_SONDEO_MS          10U
#define SNTP_ESPERA_RED_MS      1000U        /* espera máxima por el mutex de la API de sockets */

static SemaphoreHandle_t mutex_rtc;

/* ---------------------------------------------------------------------------------------- */
/* Calendario                                                                                */
/* ---------------------------------------------------------------------------------------- */

/* Días desde 1970-01-01 a fecha civil (algoritmo de H. Hinnant, calendario gregoriano proléptico) */
static void dias_a_fecha(int32_t dias, uint16_t *anio, uint8_t *mes, uint8_t *dia)
{
    int32_t z = dias + 719468;
    int32_t era = ((z >= 0) ? z : (z - 146096)) / 146097;
    uint32_t doe = (uint32_t)(z - (era * 146097));
    uint32_t yoe = (doe - (doe / 1460U) + (doe / 36524U) - (doe / 146096U)) / 365U;
    int32_t y = (int32_t)yoe + (era * 400);
    uint32_t doy = doe - ((365U * yoe) + (yoe / 4U) - (yoe / 100U));
    uint32_t mp = ((5U * doy) + 2U) / 153U;
    uint32_t d = doy - (((153U * mp) + 2U) / 5U) + 1U;
    uint32_t m = (mp < 10U) ? (mp + 3U) : (mp - 9U);

    *anio = (uint16_t)(y + ((m <= 2U) ? 1 : 0));
    *mes = (uint8_t)m;
    *dia = (uint8_t)d;
}

/* Día de la semana en el formato del RTC (1 = lunes ... 7 = domingo). 1970-01-01 fue jueves. */
static uint8_t dia_semana(int32_t dias)
{
    int32_t r = (dias + 3) % 7;      /* 0 = lunes */
    if (r < 0)
    {
        r += 7;
    }
    return (uint8_t)(r + 1);
}

static int32_t fecha_a_dias(uint16_t anio, uint8_t mes, uint8_t dia)
{
    int32_t y = (int32_t)anio - ((mes <= 2U) ? 1 : 0);
    int32_t era = ((y >= 0) ? y : (y - 399)) / 400;
    uint32_t yoe = (uint32_t)(y - (era * 400));
    uint32_t mp = (mes > 2U) ? (mes - 3U) : (mes + 9U);
    uint32_t doy = (((153U * mp) + 2U) / 5U) + dia - 1U;
    uint32_t doe = (yoe * 365U) + (yoe / 4U) - (yoe / 100U) + doy;

    return (era * 146097) + (int32_t)doe - 719468;
}

/* ---------------------------------------------------------------------------------------- */
/* RTC                                                                                       */
/* ---------------------------------------------------------------------------------------- */

static bool tomar_rtc(void)
{
    if (xTaskGetSchedulerState() != taskSCHEDULER_RUNNING)
    {
        return true;   /* antes del planificador solo hay un hilo de ejecución */
    }
    return xSemaphoreTake(mutex_rtc, portMAX_DELAY) == pdTRUE;
}

static void soltar_rtc(void)
{
    if (xTaskGetSchedulerState() == taskSCHEDULER_RUNNING)
    {
        (void)xSemaphoreGive(mutex_rtc);
    }
}

void rtc_sntp_iniciar(void)
{
    mutex_rtc = xSemaphoreCreateMutex();
    if (mutex_rtc == NULL)
    {
        Error_Handler();
    }
    estado_asignar(EST_RTC_NO_SINCRONIZADO, !rtc_hora_valida());
}

bool rtc_hora_valida(void)
{
    return HAL_RTCEx_BKUPRead(&hrtc, RTC_BKP_DR31) == RTC_MARCA_HORA_VALIDA;
}

bool rtc_obtener(FechaHora_t *fecha)
{
    RTC_TimeTypeDef hora;
    RTC_DateTypeDef dia;
    bool ok;

    if (!tomar_rtc())
    {
        return false;
    }
    /* La lectura de la hora bloquea los registros sombra hasta leer la fecha:
     * hay que leer siempre la hora primero y la fecha después */
    ok = (HAL_RTC_GetTime(&hrtc, &hora, RTC_FORMAT_BIN) == HAL_OK) &&
         (HAL_RTC_GetDate(&hrtc, &dia, RTC_FORMAT_BIN) == HAL_OK);
    soltar_rtc();

    if (ok)
    {
        fecha->anio = (uint16_t)(2000U + dia.Year);
        fecha->mes = dia.Month;
        fecha->dia = dia.Date;
        fecha->hora = hora.Hours;
        fecha->minuto = hora.Minutes;
        fecha->segundo = hora.Seconds;
    }
    return ok;
}

bool rtc_establecer(const FechaHora_t *fecha)
{
    RTC_TimeTypeDef hora = {0};
    RTC_DateTypeDef dia = {0};
    bool ok;

    if ((fecha->anio < 2000U) || (fecha->anio > 2099U))
    {
        return false;
    }
    hora.Hours = fecha->hora;
    hora.Minutes = fecha->minuto;
    hora.Seconds = fecha->segundo;
    hora.TimeFormat = RTC_HOURFORMAT12_AM;
    hora.DayLightSaving = RTC_DAYLIGHTSAVING_NONE;
    hora.StoreOperation = RTC_STOREOPERATION_RESET;
    dia.Year = (uint8_t)(fecha->anio - 2000U);
    dia.Month = fecha->mes;
    dia.Date = fecha->dia;
    dia.WeekDay = dia_semana(fecha_a_dias(fecha->anio, fecha->mes, fecha->dia));

    if (!tomar_rtc())
    {
        return false;
    }
    ok = (HAL_RTC_SetTime(&hrtc, &hora, RTC_FORMAT_BIN) == HAL_OK) &&
         (HAL_RTC_SetDate(&hrtc, &dia, RTC_FORMAT_BIN) == HAL_OK);
    if (ok)
    {
        HAL_RTCEx_BKUPWrite(&hrtc, RTC_BKP_DR31, RTC_MARCA_HORA_VALIDA);
    }
    soltar_rtc();
    return ok;
}

/* ---------------------------------------------------------------------------------------- */
/* SNTP                                                                                      */
/* ---------------------------------------------------------------------------------------- */

static uint32_t leer_be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static void escribir_be32(uint8_t *p, uint32_t valor)
{
    p[0] = (uint8_t)(valor >> 24);
    p[1] = (uint8_t)(valor >> 16);
    p[2] = (uint8_t)(valor >> 8);
    p[3] = (uint8_t)valor;
}

/* Valida la respuesta y extrae los segundos NTP del Transmit Timestamp */
static SntpResultado_t interpretar_respuesta(const uint8_t *paquete, int32_t longitud, const uint8_t *nonce,
                                             uint32_t *segundos_ntp, uint32_t *fraccion)
{
    uint8_t li = (uint8_t)(paquete[0] >> 6);
    uint8_t modo = (uint8_t)(paquete[0] & 0x07U);
    uint8_t estrato = paquete[1];

    if (longitud < (int32_t)NTP_TAM_PAQUETE)
    {
        return SNTP_RESPUESTA_INVALIDA;
    }
    /* Estrato 0 = "kiss-o'-death"; LI = 3 = servidor no sincronizado */
    if ((modo != NTP_MODO_SERVIDOR) || (estrato == 0U) || (estrato > 15U) || (li == NTP_LI_NO_SINCRONIZADO))
    {
        return SNTP_RESPUESTA_INVALIDA;
    }
    /* Originate Timestamp (bytes 24..31) debe ser el Transmit Timestamp que enviamos:
     * descarta respuestas viejas o ajenas */
    if (memcmp(&paquete[24], nonce, 8U) != 0)
    {
        return SNTP_RESPUESTA_INVALIDA;
    }
    *segundos_ntp = leer_be32(&paquete[40]);
    *fraccion = leer_be32(&paquete[44]);
    if (*segundos_ntp == 0U)
    {
        return SNTP_RESPUESTA_INVALIDA;
    }
    return SNTP_OK;
}

static SntpResultado_t ajustar_rtc(uint32_t segundos_ntp, uint32_t fraccion)
{
    int64_t unix_s;
    int64_t local_s;
    int32_t dias;
    int32_t segundos_dia;
    FechaHora_t fecha;

    /* Era NTP 1 (desde 2036-02-07) si el bit alto está a 0 */
    unix_s = (int64_t)segundos_ntp - (int64_t)NTP_OFFSET_UNIX;
    if ((segundos_ntp & 0x80000000UL) == 0U)
    {
        unix_s += 4294967296LL;
    }
    if (fraccion >= 0x80000000UL)
    {
        unix_s += 1;   /* redondeo al segundo más cercano */
    }

    local_s = unix_s + ZONA_HORARIA_S;
    dias = (int32_t)(local_s / 86400LL);
    segundos_dia = (int32_t)(local_s % 86400LL);
    if (segundos_dia < 0)
    {
        segundos_dia += 86400;
        dias -= 1;
    }
    dias_a_fecha(dias, &fecha.anio, &fecha.mes, &fecha.dia);
    fecha.hora = (uint8_t)(segundos_dia / 3600);
    fecha.minuto = (uint8_t)((segundos_dia % 3600) / 60);
    fecha.segundo = (uint8_t)(segundos_dia % 60);

    if (!rtc_establecer(&fecha))
    {
        return SNTP_ERROR_RTC;
    }
    log_printf("[SNTP] RTC ajustado: %04u-%02u-%02u %02u:%02u:%02u (UTC%+ld)\r\n", fecha.anio, fecha.mes, fecha.dia,
               fecha.hora, fecha.minuto, fecha.segundo, (long)(ZONA_HORARIA_S / 3600L));
    return SNTP_OK;
}

/* Abre el socket UDP y envía la petición. Con mutex_red tomado. */
static bool enviar_peticion(uint8_t *paquete, const uint8_t servidor[4], const uint8_t nonce[8])
{
    if (socket(SOCK_SNTP, Sn_MR_UDP, SNTP_PUERTO_LOCAL, 0x00) != (int8_t)SOCK_SNTP)
    {
        return false;
    }
    memset(paquete, 0, NTP_TAM_PAQUETE);
    paquete[0] = NTP_LI_VN_MODO_CLIENTE;
    memcpy(&paquete[40], nonce, 8U);

    /* sendto() bloquea hasta que el W5500 resuelve la MAC del servidor (ARP, <= 0.8 s) */
    if (sendto(SOCK_SNTP, paquete, NTP_TAM_PAQUETE, (uint8_t *)servidor, SNTP_PUERTO_SERVIDOR) !=
        (int32_t)NTP_TAM_PAQUETE)
    {
        (void)close(SOCK_SNTP);
        return false;
    }
    return true;
}

SntpResultado_t rtc_sntp_sincronizar(void)
{
    static uint8_t paquete[NTP_TAM_PAQUETE];
    uint8_t servidor[4] = SNTP_SERVIDOR_IP;
    uint8_t ip_origen[4];
    uint8_t nonce[8];
    uint16_t puerto_origen = 0U;
    uint32_t segundos_ntp = 0U;
    uint32_t fraccion = 0U;
    TickType_t inicio_espera;
    TickType_t transcurrido;
    TickType_t limite_ticks = pdMS_TO_TICKS(SNTP_TIMEOUT_MS);
    TickType_t ticks;
    int32_t ret;
    bool enviada;
    SntpResultado_t resultado = SNTP_TIMEOUT;

    if (!estado_red_lista() || !network_tomar(SNTP_ESPERA_RED_MS))
    {
        return SNTP_SIN_RED;
    }

    /* El Transmit Timestamp del cliente se usa como identificador (nonce) de la petición */
    ticks = xTaskGetTickCount();
    escribir_be32(&nonce[0], (uint32_t)ticks);
    escribir_be32(&nonce[4], HAL_GetUIDw0() ^ (uint32_t)ticks);

    enviada = enviar_peticion(paquete, servidor, nonce);
    network_soltar();
    if (!enviada)
    {
        return SNTP_ERROR_SOCKET;
    }

    /* Espera de la respuesta medida con ticks reales del RTOS (inmune a demoras en mutex_red):
     * el mutex de red se suelta entre sondeos para no frenar a Modbus */
    inicio_espera = xTaskGetTickCount();
    while ((transcurrido = (xTaskGetTickCount() - inicio_espera)) < limite_ticks)
    {
        uint32_t restante_ms = (uint32_t)((limite_ticks - transcurrido) * portTICK_PERIOD_MS);
        uint32_t espera_mutex_ms = (restante_ms < SNTP_ESPERA_RED_MS) ? restante_ms : SNTP_ESPERA_RED_MS;

        vTaskDelay(pdMS_TO_TICKS(SNTP_SONDEO_MS));
        if ((espera_mutex_ms == 0U) || !network_tomar(espera_mutex_ms))
        {
            continue;
        }
        ret = 0;
        if (getSn_RX_RSR(SOCK_SNTP) > 0U)
        {
            ret = recvfrom(SOCK_SNTP, paquete, NTP_TAM_PAQUETE, ip_origen, &puerto_origen);
        }
        network_soltar();

        if ((ret > 0) && (memcmp(ip_origen, servidor, sizeof(servidor)) == 0) &&
            (puerto_origen == SNTP_PUERTO_SERVIDOR))
        {
            resultado = interpretar_respuesta(paquete, ret, nonce, &segundos_ntp, &fraccion);
            if (resultado == SNTP_OK)
            {
                break;
            }
        }
    }

    /* Si el mutex no llegara a tiempo, el siguiente socket() cierra el socket igualmente */
    if (network_tomar(SNTP_ESPERA_RED_MS))
    {
        (void)close(SOCK_SNTP);
        network_soltar();
    }

    if (resultado != SNTP_OK)
    {
        return resultado;
    }
    resultado = ajustar_rtc(segundos_ntp, fraccion);
    if (resultado == SNTP_OK)
    {
        estado_limpiar(EST_RTC_NO_SINCRONIZADO);
    }
    return resultado;
}

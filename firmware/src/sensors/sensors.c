/*
 * Tarea de adquisición de sensores (vTaskSensors).
 * Es la tarea de mayor prioridad de la aplicación: el periodo de muestreo es fijo
 * (vTaskDelayUntil) y casi todo su tiempo lo pasa bloqueada esperando al ADS1115.
 */
#include "sensors.h"
#include "ads1115.h"
#include "config.h"
#include "estado_sistema.h"
#include "log.h"
#include "main.h"
#include "modbus_server.h"
#include "oled_ssd1306.h"
#include "processing.h"
#include "resilience.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>

#define ADC_TIMEOUT_MS          10U
#define VDDA_MIN_MV             1800U
#define VDDA_MAX_MV             3600U

/* Umbrales de control de calidad IEC 61724-1:2021 Cláusula 12.2.1 (muestreo a 1 Hz) */
#define QC_MAX_RAMPA_G_WM2_S    600.0f  /* salto máximo admisible en 1 s para irradiancia */
#define QC_MAX_RAMPA_T_C_S      5.0f    /* salto máximo admisible en 1 s para temperatura */
#define QC_CONGELADO_G_MUESTRAS 180U    /* 3 min diurnos sin cambio alguno en cuentas crudas ADS1115 */
#define QC_CONGELADO_T_MUESTRAS 300U    /* 5 min continuos sin cambio alguno en cuentas crudas ADS1115 */
#define QC_RAMPA_REENGANCHE     3U      /* tras 3 saltos seguidos se reengancha a nuevo nivel real */

/* Filtro de mediana de 3 muestras por canal: rechaza picos aislados (EMI del inversor)
 * sin introducir el desfase de un promedio móvil largo. Se reinicia al perder validez. */
typedef struct
{
    float ventana[3];
    uint8_t llenas;
    uint8_t indice;
} FiltroMediana3_t;

/* Monitor de calidad por canal (IEC 61724-1 Cl. 12.2.1): tasa de cambio y valor congelado */
typedef struct
{
    bool iniciado;
    float ultimo_val;
    int16_t ultimo_crudo;
    uint16_t iguales_seguidas;
    uint8_t rampas_seguidas;
    bool alerta_activa;
} MonitorCalidad_t;

static Medicion_t ultima;
static FiltroMediana3_t filtro_g;
static FiltroMediana3_t filtro_t_mod;
static FiltroMediana3_t filtro_t_amb;
static MonitorCalidad_t qc_g;
static MonitorCalidad_t qc_t_mod;
static MonitorCalidad_t qc_t_amb;

/* Acumuladores del intervalo de registro; se protegen con sección crítica */
static float suma_g, suma_t_mod, suma_t_amb, suma_uv;
static uint16_t n_g, n_t_mod, n_t_amb, n_uv, n_muestras;

static void qc_reiniciar(MonitorCalidad_t *qc)
{
    memset(qc, 0, sizeof(*qc));
}

/* Evalúa rampa física y varianza nula sostenida (IEC 61724-1 Cl. 12.2.1).
 * Devuelve false si la muestra debe descartarse por tasa de cambio anómala o sensor congelado. */
static bool qc_verificar(MonitorCalidad_t *qc, int16_t crudo, float valor, float max_delta,
                         uint16_t max_iguales, bool evaluar_congelado)
{
    float delta;

    if (!qc->iniciado)
    {
        qc->iniciado = true;
        qc->ultimo_val = valor;
        qc->ultimo_crudo = crudo;
        qc->iguales_seguidas = 0U;
        qc->rampas_seguidas = 0U;
        qc->alerta_activa = false;
        return true;
    }

    delta = valor - qc->ultimo_val;
    if (delta < 0.0f)
    {
        delta = -delta;
    }
    if (delta > max_delta)
    {
        qc->rampas_seguidas++;
        if (qc->rampas_seguidas < QC_RAMPA_REENGANCHE)
        {
            qc->alerta_activa = true;
            return false;
        }
        /* Nuevo régimen real tras transitorio sostenido: reenganchar referencia */
        qc->rampas_seguidas = 0U;
    }
    else
    {
        qc->rampas_seguidas = 0U;
    }

    if (evaluar_congelado && (crudo == qc->ultimo_crudo))
    {
        if (qc->iguales_seguidas < UINT16_MAX)
        {
            qc->iguales_seguidas++;
        }
    }
    else
    {
        qc->iguales_seguidas = 0U;
    }

    qc->ultimo_val = valor;
    qc->ultimo_crudo = crudo;

    if (evaluar_congelado && (qc->iguales_seguidas >= max_iguales))
    {
        qc->alerta_activa = true;
        return false;
    }

    qc->alerta_activa = false;
    return true;
}

static void mediana3_reiniciar(FiltroMediana3_t *f)
{
    f->llenas = 0U;
    f->indice = 0U;
}

static float mediana3_filtrar(FiltroMediana3_t *f, float muestra)
{
    float a;
    float b;
    float c;

    f->ventana[f->indice] = muestra;
    f->indice = (uint8_t)((f->indice + 1U) % 3U);
    if (f->llenas < 3U)
    {
        f->llenas++;
        return muestra;
    }
    a = f->ventana[0];
    b = f->ventana[1];
    c = f->ventana[2];
    if (a > b)
    {
        float t = a;
        a = b;
        b = t;
    }
    if (b > c)
    {
        b = c;
    }
    if (a > b)
    {
        b = a;
    }
    return b;
}

/* ---------------------------------------------------------------------------------------- */
/* ADS1115                                                                                   */
/* ---------------------------------------------------------------------------------------- */

/* Irradiancia:
 *   U_emf (uV) = lectura_LSB * 7.8125 uV      (PGA +/-0.256 V: 0.256 V / 32768)
 *   G_POA (W/m2) = U_emf / 65.3 uV/(W/m2)
 * Los ~130 mV que da el SP Lite2 a 2000 W/m2 quedan dentro de la escala sin saturar.
 * El sensor está conectado con AIN1 = (+) y AIN0 = (-); el ADS1115 mide AIN0 - AIN1, por eso
 * la lectura se multiplica por PIRANOMETRO_POLARIDAD. */
static bool medir_irradiancia(Medicion_t *m)
{
    int16_t crudo;
    float microvoltios;

    if (ads1115_leer(ADS1115_MUX_AIN0_AIN1, ADS1115_PGA_0V256, ADS1115_DR_16SPS, &crudo) != ADS1115_OK)
    {
        return false;
    }
    microvoltios = (float)PIRANOMETRO_POLARIDAD * (float)crudo * ADS1115_LSB_UV_PGA_0V256;
    m->g_poa = microvoltios / PIRANOMETRO_SENSIBILIDAD_UV_WM2;
    m->g_valida = !ads1115_saturado(crudo) && (m->g_poa >= IRRADIANCIA_MIN_WM2) &&
                  (m->g_poa <= IRRADIANCIA_MAX_WM2);

    /* Control de calidad IEC 61724-1 Cl. 12.2.1 (rampa física + sensor congelado diurno) */
    if (m->g_valida)
    {
        bool diurno = (m->g_poa >= IRRADIANCIA_UMBRAL_NOCHE_WM2);
        if (!qc_verificar(&qc_g, crudo, m->g_poa, QC_MAX_RAMPA_G_WM2_S, QC_CONGELADO_G_MUESTRAS, diurno))
        {
            m->g_valida = false;
        }
    }
    else
    {
        qc_reiniciar(&qc_g);
    }
    estado_asignar(EST_FALLA_PIRANOMETRO, !m->g_valida);

    /* Filtro de cero nocturno y rechazo de picos EMI (mediana de 3 muestras) */
    if (m->g_valida)
    {
        m->g_poa = mediana3_filtrar(&filtro_g, m->g_poa);
        if (m->g_poa < IRRADIANCIA_UMBRAL_NOCHE_WM2)
        {
            m->g_poa = 0.0f;
        }
    }
    else
    {
        mediana3_reiniciar(&filtro_g);
    }
    return true;
}

/* PT100 con transmisor lineal GTP-SG (ver config.h):
 * Lectura single-ended en AIN2 (T_mod) o AIN3 (T_amb) con PGA +/-4.096 V (125 uV/LSB ->
 * resolución ~0.008 °C, muy superior al límite <= 0.1 °C de la IEC 61724-1 Clase B).
 * Interpolación lineal: T = GTP_SG_TEMP_MIN_C + ((V - VMIN) / (VMAX - VMIN)) * SPAN. */
static bool medir_pt100_gtp_sg(Ads1115Mux_t mux, FiltroMediana3_t *filtro, MonitorCalidad_t *qc,
                               float *temperatura, bool *valida)
{
    int16_t crudo;
    float voltios;

    *valida = false;
    if (ads1115_leer(mux, ADS1115_PGA_4V096, ADS1115_DR_16SPS, &crudo) != ADS1115_OK)
    {
        mediana3_reiniciar(filtro);
        qc_reiniciar(qc);
        return false;
    }
    if (ads1115_saturado(crudo))
    {
        mediana3_reiniciar(filtro);
        qc_reiniciar(qc);
        return true;
    }
    voltios = ads1115_a_voltios(crudo, ADS1115_PGA_4V096);
    if (!processing_gtp_sg_temperatura(voltios, temperatura))
    {
        mediana3_reiniciar(filtro);
        qc_reiniciar(qc);
        return true;
    }
    *valida = (*temperatura >= PT100_T_MIN_VALIDA_C) && (*temperatura <= PT100_T_MAX_VALIDA_C);
    if (*valida && !qc_verificar(qc, crudo, *temperatura, QC_MAX_RAMPA_T_C_S, QC_CONGELADO_T_MUESTRAS, true))
    {
        *valida = false;
    }
    if (*valida)
    {
        *temperatura = mediana3_filtrar(filtro, *temperatura);
    }
    else
    {
        mediana3_reiniciar(filtro);
    }
    return true;
}

static bool medir_ads1115(Medicion_t *m)
{
    if (!medir_irradiancia(m))
    {
        mediana3_reiniciar(&filtro_g);
        mediana3_reiniciar(&filtro_t_mod);
        mediana3_reiniciar(&filtro_t_amb);
        qc_reiniciar(&qc_g);
        qc_reiniciar(&qc_t_mod);
        qc_reiniciar(&qc_t_amb);
        return false;
    }
    if (!medir_pt100_gtp_sg(ADS1115_MUX_AIN2_GND, &filtro_t_mod, &qc_t_mod, &m->t_mod, &m->t_mod_valida))
    {
        return false;
    }
    if (!medir_pt100_gtp_sg(ADS1115_MUX_AIN3_GND, &filtro_t_amb, &qc_t_amb, &m->t_amb, &m->t_amb_valida))
    {
        return false;
    }
    estado_asignar(EST_FALLA_PT100_MOD, !m->t_mod_valida);
    estado_asignar(EST_FALLA_PT100_AMB, !m->t_amb_valida);
    estado_asignar(EST_CALIDAD_QC_SENSOR, qc_g.alerta_activa || qc_t_mod.alerta_activa || qc_t_amb.alerta_activa);
    return true;
}

/* ---------------------------------------------------------------------------------------- */
/* ADC1 interno (entrada UV)                                                                  */
/* ---------------------------------------------------------------------------------------- */

/* Conversión única por sondeo. Con sobremuestreo x16 y 247.5 ciclos de muestreo a 20 MHz
 * tarda ~210 us, por eso no merece la pena bloquear la tarea. */
static bool adc_convertir(uint32_t canal, uint32_t *valor)
{
    ADC_ChannelConfTypeDef conf = {0};

    conf.Channel = canal;
    conf.Rank = ADC_REGULAR_RANK_1;
    conf.SamplingTime = ADC_SAMPLETIME_247CYCLES_5;   /* VREFINT exige >= 4 us */
    conf.SingleDiff = ADC_SINGLE_ENDED;
    conf.OffsetNumber = ADC_OFFSET_NONE;
    conf.Offset = 0U;
    if (HAL_ADC_ConfigChannel(&hadc1, &conf) != HAL_OK)
    {
        return false;
    }
    if (HAL_ADC_Start(&hadc1) != HAL_OK)
    {
        return false;
    }
    if (HAL_ADC_PollForConversion(&hadc1, ADC_TIMEOUT_MS) != HAL_OK)
    {
        (void)HAL_ADC_Stop(&hadc1);
        return false;
    }
    *valor = HAL_ADC_GetValue(&hadc1);
    return HAL_ADC_Stop(&hadc1) == HAL_OK;
}

/* VDDA real a partir de VREFINT (calibrado en fábrica a 3.0 V) para que la medida
 * no dependa de la tolerancia del regulador de la placa */
static void medir_uv(Medicion_t *m)
{
    uint32_t vrefint;
    uint32_t crudo;
    uint32_t vdda_mv;
    float voltios;

    m->uv_valida = false;
    if (!adc_convertir(ADC_CHANNEL_VREFINT, &vrefint) || (vrefint == 0U))
    {
        estado_marcar(EST_FALLA_ADC_UV);
        return;
    }
    vdda_mv = __HAL_ADC_CALC_VREFANALOG_VOLTAGE(vrefint, ADC_RESOLUTION_12B);
    if ((vdda_mv < VDDA_MIN_MV) || (vdda_mv > VDDA_MAX_MV) || !adc_convertir(ADC_CHANNEL_5, &crudo))
    {
        estado_marcar(EST_FALLA_ADC_UV);
        return;
    }
    voltios = (float)__HAL_ADC_CALC_DATA_TO_VOLTAGE(vdda_mv, crudo, ADC_RESOLUTION_12B) / 1000.0f;
    m->uv = (voltios - UV_V_OFFSET) * UV_INDICE_POR_V;
    if (m->uv < 0.0f)
    {
        m->uv = 0.0f;
    }
    m->uv_valida = (m->uv <= UV_MAX_INDICE);
    estado_asignar(EST_FALLA_ADC_UV, !m->uv_valida);
}

/* ---------------------------------------------------------------------------------------- */
/* Promedios                                                                                 */
/* ---------------------------------------------------------------------------------------- */

static void acumular(const Medicion_t *m)
{
    taskENTER_CRITICAL();
    if (m->g_valida)
    {
        suma_g += m->g_poa;
        n_g++;
    }
    if (m->t_mod_valida)
    {
        suma_t_mod += m->t_mod;
        n_t_mod++;
    }
    if (m->t_amb_valida)
    {
        suma_t_amb += m->t_amb;
        n_t_amb++;
    }
    if (m->uv_valida)
    {
        suma_uv += m->uv;
        n_uv++;
    }
    n_muestras++;
    ultima = *m;
    taskEXIT_CRITICAL();
}

void sensors_ultima(Medicion_t *medicion)
{
    taskENTER_CRITICAL();
    *medicion = ultima;
    taskEXIT_CRITICAL();
}

static float media(float suma, uint16_t n)
{
    return (n > 0U) ? (suma / (float)n) : 0.0f;
}

void sensors_tomar_promedio(Promedio_t *promedio)
{
    taskENTER_CRITICAL();
    promedio->g_poa = media(suma_g, n_g);
    promedio->t_mod = media(suma_t_mod, n_t_mod);
    promedio->t_amb = media(suma_t_amb, n_t_amb);
    promedio->uv = media(suma_uv, n_uv);
    promedio->n_g = n_g;
    promedio->n_t_mod = n_t_mod;
    promedio->n_t_amb = n_t_amb;
    promedio->n_uv = n_uv;
    promedio->n_muestras = n_muestras;
    suma_g = suma_t_mod = suma_t_amb = suma_uv = 0.0f;
    n_g = n_t_mod = n_t_amb = n_uv = n_muestras = 0U;
    taskEXIT_CRITICAL();
}

/* ---------------------------------------------------------------------------------------- */
/* Tarea                                                                                     */
/* ---------------------------------------------------------------------------------------- */

void vTaskSensors(void *argumento)
{
    TickType_t ultimo_despertar = xTaskGetTickCount();
    bool ads_listo = false;
    Medicion_t m;

    (void)argumento;

    for (;;)
    {
        resilience_pulso(TAREA_SENSORES);
        memset(&m, 0, sizeof(m));

        if (!ads_listo)
        {
            if (ads1115_iniciar(&hi2c1, ADS1115_DIRECCION) == ADS1115_OK)
            {
                ads_listo = true;
                estado_limpiar(EST_FALLA_ADS1115);
                log_printf("[SENS] ADS1115 detectado en 0x%02X\r\n", ADS1115_DIRECCION);
            }
            else
            {
                estado_marcar(EST_FALLA_ADS1115);
                ads1115_recuperar_bus();
            }
        }

        if (ads_listo && !medir_ads1115(&m))
        {
            /* Error de I2C a mitad de ciclo: todas las variables del ADS1115 del ciclo se descartan */
            ads_listo = false;
            m.g_valida = m.t_mod_valida = m.t_amb_valida = false;
            estado_marcar(EST_FALLA_ADS1115);
            ads1115_recuperar_bus();
            log_printf("[SENS] error I2C con el ADS1115, se reintentará\r\n");
        }

        medir_uv(&m);

        modbus_regs_actualizar_sensores(&m);
        acumular(&m);
        oled_ssd1306_actualizar(&hi2c1, &m);

        vTaskDelayUntil(&ultimo_despertar, pdMS_TO_TICKS(PERIODO_SENSORES_MS));
    }
}

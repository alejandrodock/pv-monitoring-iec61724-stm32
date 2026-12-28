/*
 * Conversión PT100 (Callendar-Van Dusen) y Performance Ratio de diagnóstico (IEC 61724-1).
 * Funciones puras (sin estado ni dependencias del hardware), aptas para tests en el PC.
 */
#include "processing.h"
#include "config.h"
#include <math.h>

/* Coeficientes de la IEC 60751 para platino industrial (alfa = 0.00385) */
#define CVD_R0      100.0f
#define CVD_A       3.9083e-3f
#define CVD_B       (-5.775e-7f)
#define CVD_C       (-4.183e-12f)

#define CVD_ITERACIONES_NEWTON  4U

bool processing_gtp_sg_temperatura(float voltios, float *t_c)
{
    float span_v = GTP_SG_VMAX_V - GTP_SG_VMIN_V;
    float v_acotado;

    if (!(span_v > 0.0f) || isnan(voltios))
    {
        return false;
    }
    if ((voltios < GTP_SG_V_MIN_VALIDO_V) || (voltios > GTP_SG_V_MAX_VALIDO_V))
    {
        return false;
    }
    v_acotado = (voltios < GTP_SG_VMIN_V) ? GTP_SG_VMIN_V : voltios;
    *t_c = GTP_SG_TEMP_MIN_C + (((v_acotado - GTP_SG_VMIN_V) / span_v) * GTP_SG_TEMP_SPAN_C);
    return true;
}

/* R(T) completa (incluido el término C, que solo existe por debajo de 0 °C) */
static float cvd_resistencia(float t)
{
    float r = 1.0f + (CVD_A * t) + (CVD_B * t * t);

    if (t < 0.0f)
    {
        r += CVD_C * (t - 100.0f) * t * t * t;
    }
    return CVD_R0 * r;
}

/* dR/dT para el método de Newton (rama T < 0) */
static float cvd_derivada(float t)
{
    return CVD_R0 * (CVD_A + (2.0f * CVD_B * t) + (CVD_C * ((4.0f * t * t * t) - (300.0f * t * t))));
}

bool processing_pt100_temperatura(float r_ohm, float *t_c)
{
    float relacion;
    float discriminante;
    float t;
    uint32_t i;

    if (!(r_ohm > 0.0f))
    {
        return false;   /* también descarta NaN */
    }
    relacion = r_ohm / CVD_R0;

    /* Inversión cuadrática de R = R0 (1 + A T + B T^2):
     *   T = (-A + sqrt(A^2 - 4 B (1 - R/R0))) / (2 B)
     * Se evalúa en la forma equivalente (multiplicando por el conjugado)
     *   T = 2 (R/R0 - 1) / (A + sqrt(A^2 - 4 B (1 - R/R0)))
     * que evita restar dos números casi iguales en precisión simple cerca de 0 °C. */
    discriminante = (CVD_A * CVD_A) - (4.0f * CVD_B * (1.0f - relacion));
    if (discriminante < 0.0f)
    {
        return false;   /* resistencia por encima del máximo de la parábola (~ 3400 °C) */
    }
    t = (2.0f * (relacion - 1.0f)) / (CVD_A + sqrtf(discriminante));

    /* Bajo 0 °C la ecuación tiene además el término C (cuártica): se afina con Newton
     * partiendo de la solución cuadrática, que ya está a menos de 0.01 °C a -50 °C */
    if (t < 0.0f)
    {
        for (i = 0U; i < CVD_ITERACIONES_NEWTON; i++)
        {
            t -= (cvd_resistencia(t) - r_ohm) / cvd_derivada(t);
        }
    }
    *t_c = t;
    return true;
}

bool processing_performance_ratio(float p_ac_w, float g_poa_wm2, float t_mod_c, bool t_mod_valida,
                                  PerformanceRatio_t *pr)
{
    float potencia_referencia;
    float factor_temperatura;

    pr->pr_inst = 0.0f;
    pr->pr_25c = 0.0f;
    pr->pr_25c_valido = false;

    /* Sin sol el PR no está definido: el filtro nocturno deja G = 0 por debajo del umbral */
    if ((g_poa_wm2 < IRRADIANCIA_UMBRAL_NOCHE_WM2) || (p_ac_w < 0.0f))
    {
        return false;
    }

    /* Potencia esperada del arreglo a la irradiancia medida: P0 * G / G_STC */
    potencia_referencia = PV_POTENCIA_NOMINAL_W * (g_poa_wm2 / PV_G_REFERENCIA_WM2);
    pr->pr_inst = (p_ac_w / potencia_referencia) * 100.0f;

    if (t_mod_valida)
    {
        factor_temperatura = 1.0f + (PV_COEF_TEMP_POTENCIA * (t_mod_c - PV_T_REFERENCIA_C));
        if (factor_temperatura > 0.0f)
        {
            pr->pr_25c = (p_ac_w / (potencia_referencia * factor_temperatura)) * 100.0f;
            pr->pr_25c_valido = true;
        }
    }
    return true;
}

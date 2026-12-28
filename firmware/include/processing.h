/*
 * Cálculos puros del nodo (sin estado ni dependencias del hardware, aptos para tests en el PC):
 *
 * 1) Temperatura de una sonda PT100 acondicionada con transmisor lineal GTP-SG:
 *      T = T_min + ((V - V_min) / (V_max - V_min)) * T_span
 *    (Se mantiene además la inversión analítica Callendar-Van Dusen IEC 60751 como utilidad.)
 *
 * 2) Performance Ratio (IEC 61724-1), SOLO COMO DIAGNÓSTICO por consola. El cálculo oficial
 *    (H_i, Y_r, Y_f, PR, PR_inst, PR'25°C con T_mod ponderada por irradiancia) lo hace el
 *    servidor Zabbix/Grafana.
 *      PR_inst   = P_AC / (P0 * G_POA / G_STC) * 100 %
 *      PR'_25°C  = P_AC / (P0 * [1 + gamma * (T_mod - 25)] * G_POA / G_STC) * 100 %
 *    con P0 = 1940 Wp (4 x 485 Wp), gamma = -0.0035 1/°C y G_STC = 1000 W/m2 (config.h).
 */
#ifndef PROCESSING_H
#define PROCESSING_H

#include <stdbool.h>

typedef struct
{
    float pr_inst;      /* % */
    float pr_25c;       /* % corregido a 25 °C; solo válido si pr_25c_valido */
    bool pr_25c_valido; /* false si no hay T_mod válida */
} PerformanceRatio_t;

/* Convierte la tensión de salida del transmisor lineal PT100 GTP-SG (V) a temperatura (°C).
 * Devuelve false si la tensión está fuera de límites válidos o los parámetros son inválidos. */
bool processing_gtp_sg_temperatura(float voltios, float *t_c);

/* Convierte la resistencia de una PT100 (Ohm) a temperatura (°C, Callendar-Van Dusen IEC 60751).
 * Devuelve false si la resistencia no es físicamente posible (<= 0 o fuera del dominio). */
bool processing_pt100_temperatura(float r_ohm, float *t_c);

/* Calcula PR_inst y, si t_mod_valida, PR'_25°C.
 * Devuelve false si el PR no está definido: irradiancia por debajo del umbral nocturno
 * (división por ~0), potencia negativa o denominador no positivo. */
bool processing_performance_ratio(float p_ac_w, float g_poa_wm2, float t_mod_c, bool t_mod_valida,
                                  PerformanceRatio_t *pr);

#endif /* PROCESSING_H */

/*
 * Driver OLED SSD1306 128x64 I2C (0x3C) — ver oled_ssd1306.h.
 * Sin llamadas printf de punto flotante (compatible con --specs=nano.specs) y buffers estáticos
 * para minimizar el uso de pila en vTaskSensors.
 */
#include "oled_ssd1306.h"
#include "cola_sram2.h"
#include "config.h"
#include "estado_sistema.h"
#include "log.h"
#include "modbus_server.h"
#include "processing.h"
#include "resilience.h"
#include "rtc_sntp.h"
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define OLED_ANCHO              128U
#define OLED_ALTO               64U
#define OLED_PAGINAS            (OLED_ALTO / 8U)
#define OLED_TIMEOUT_I2C_MS     15U
#define OLED_REINTENTO_S        10U
#define OLED_VISTA_A_CICLOS     3U      /* 3 refrescos x 2 s = 6 s en pantalla principal FV */
#define OLED_VISTA_B_CICLOS     2U      /* 2 refrescos x 2 s = 4 s en pantalla eléctrica/red */

/* Fuente ASCII 5x7 (códigos 0x20..0x7E, 5 columnas por carácter, LSB arriba) */
static const uint8_t fuente_5x7[95][5] = {
    {0x00, 0x00, 0x00, 0x00, 0x00}, /* ' ' */
    {0x00, 0x00, 0x5F, 0x00, 0x00}, /* '!' */
    {0x00, 0x07, 0x00, 0x07, 0x00}, /* '"' */
    {0x14, 0x7F, 0x14, 0x7F, 0x14}, /* '#' */
    {0x24, 0x2A, 0x7F, 0x2A, 0x12}, /* '$' */
    {0x23, 0x13, 0x08, 0x64, 0x62}, /* '%' */
    {0x36, 0x49, 0x55, 0x22, 0x50}, /* '&' */
    {0x00, 0x05, 0x03, 0x00, 0x00}, /* '\'' */
    {0x00, 0x1C, 0x22, 0x41, 0x00}, /* '(' */
    {0x00, 0x41, 0x22, 0x1C, 0x00}, /* ')' */
    {0x14, 0x08, 0x3E, 0x08, 0x14}, /* '*' */
    {0x08, 0x08, 0x3E, 0x08, 0x08}, /* '+' */
    {0x00, 0x50, 0x30, 0x00, 0x00}, /* ',' */
    {0x08, 0x08, 0x08, 0x08, 0x08}, /* '-' */
    {0x00, 0x60, 0x60, 0x00, 0x00}, /* '.' */
    {0x20, 0x10, 0x08, 0x04, 0x02}, /* '/' */
    {0x3E, 0x51, 0x49, 0x45, 0x3E}, /* '0' */
    {0x00, 0x42, 0x7F, 0x40, 0x00}, /* '1' */
    {0x42, 0x61, 0x51, 0x49, 0x46}, /* '2' */
    {0x21, 0x41, 0x45, 0x4B, 0x31}, /* '3' */
    {0x18, 0x14, 0x12, 0x7F, 0x10}, /* '4' */
    {0x27, 0x45, 0x45, 0x45, 0x39}, /* '5' */
    {0x3C, 0x4A, 0x49, 0x49, 0x30}, /* '6' */
    {0x01, 0x71, 0x09, 0x05, 0x03}, /* '7' */
    {0x36, 0x49, 0x49, 0x49, 0x36}, /* '8' */
    {0x06, 0x49, 0x49, 0x29, 0x1E}, /* '9' */
    {0x00, 0x36, 0x36, 0x00, 0x00}, /* ':' */
    {0x00, 0x56, 0x36, 0x00, 0x00}, /* ';' */
    {0x08, 0x14, 0x22, 0x41, 0x00}, /* '<' */
    {0x14, 0x14, 0x14, 0x14, 0x14}, /* '=' */
    {0x00, 0x41, 0x22, 0x14, 0x08}, /* '>' */
    {0x02, 0x01, 0x51, 0x09, 0x06}, /* '?' */
    {0x32, 0x49, 0x79, 0x41, 0x3E}, /* '@' */
    {0x7E, 0x11, 0x11, 0x11, 0x7E}, /* 'A' */
    {0x7F, 0x49, 0x49, 0x49, 0x36}, /* 'B' */
    {0x3E, 0x41, 0x41, 0x41, 0x22}, /* 'C' */
    {0x7F, 0x41, 0x41, 0x22, 0x1C}, /* 'D' */
    {0x7F, 0x49, 0x49, 0x49, 0x41}, /* 'E' */
    {0x7F, 0x09, 0x09, 0x09, 0x01}, /* 'F' */
    {0x3E, 0x41, 0x49, 0x49, 0x7A}, /* 'G' */
    {0x7F, 0x08, 0x08, 0x08, 0x7F}, /* 'H' */
    {0x00, 0x41, 0x7F, 0x41, 0x00}, /* 'I' */
    {0x20, 0x40, 0x41, 0x3F, 0x01}, /* 'J' */
    {0x7F, 0x08, 0x14, 0x22, 0x41}, /* 'K' */
    {0x7F, 0x40, 0x40, 0x40, 0x40}, /* 'L' */
    {0x7F, 0x02, 0x0C, 0x02, 0x7F}, /* 'M' */
    {0x7F, 0x04, 0x08, 0x10, 0x7F}, /* 'N' */
    {0x3E, 0x41, 0x41, 0x41, 0x3E}, /* 'O' */
    {0x7F, 0x09, 0x09, 0x09, 0x06}, /* 'P' */
    {0x3E, 0x41, 0x51, 0x21, 0x5E}, /* 'Q' */
    {0x7F, 0x09, 0x19, 0x29, 0x46}, /* 'R' */
    {0x46, 0x49, 0x49, 0x49, 0x31}, /* 'S' */
    {0x01, 0x01, 0x7F, 0x01, 0x01}, /* 'T' */
    {0x3F, 0x40, 0x40, 0x40, 0x3F}, /* 'U' */
    {0x1F, 0x20, 0x40, 0x20, 0x1F}, /* 'V' */
    {0x3F, 0x40, 0x38, 0x40, 0x3F}, /* 'W' */
    {0x63, 0x14, 0x08, 0x14, 0x63}, /* 'X' */
    {0x07, 0x08, 0x70, 0x08, 0x07}, /* 'Y' */
    {0x61, 0x51, 0x49, 0x45, 0x43}, /* 'Z' */
    {0x00, 0x7F, 0x41, 0x41, 0x00}, /* '[' */
    {0x02, 0x04, 0x08, 0x10, 0x20}, /* '\\' */
    {0x00, 0x41, 0x41, 0x7F, 0x00}, /* ']' */
    {0x04, 0x02, 0x01, 0x02, 0x04}, /* '^' */
    {0x40, 0x40, 0x40, 0x40, 0x40}, /* '_' */
    {0x00, 0x01, 0x02, 0x04, 0x00}, /* '`' */
    {0x20, 0x54, 0x54, 0x54, 0x78}, /* 'a' */
    {0x7F, 0x48, 0x44, 0x44, 0x38}, /* 'b' */
    {0x38, 0x44, 0x44, 0x44, 0x20}, /* 'c' */
    {0x38, 0x44, 0x44, 0x48, 0x7F}, /* 'd' */
    {0x38, 0x54, 0x54, 0x54, 0x18}, /* 'e' */
    {0x08, 0x7E, 0x09, 0x01, 0x02}, /* 'f' */
    {0x0C, 0x52, 0x52, 0x52, 0x3E}, /* 'g' */
    {0x7F, 0x08, 0x04, 0x04, 0x78}, /* 'h' */
    {0x00, 0x44, 0x7D, 0x40, 0x00}, /* 'i' */
    {0x20, 0x40, 0x44, 0x3D, 0x00}, /* 'j' */
    {0x7F, 0x10, 0x28, 0x44, 0x00}, /* 'k' */
    {0x00, 0x41, 0x7F, 0x40, 0x00}, /* 'l' */
    {0x7C, 0x04, 0x18, 0x04, 0x78}, /* 'm' */
    {0x7C, 0x08, 0x04, 0x04, 0x78}, /* 'n' */
    {0x38, 0x44, 0x44, 0x44, 0x38}, /* 'o' */
    {0x7C, 0x14, 0x14, 0x14, 0x08}, /* 'p' */
    {0x08, 0x14, 0x14, 0x18, 0x7C}, /* 'q' */
    {0x7C, 0x08, 0x04, 0x04, 0x08}, /* 'r' */
    {0x48, 0x54, 0x54, 0x54, 0x20}, /* 's' */
    {0x04, 0x3F, 0x44, 0x40, 0x20}, /* 't' */
    {0x3C, 0x40, 0x40, 0x20, 0x7C}, /* 'u' */
    {0x1C, 0x20, 0x40, 0x20, 0x1C}, /* 'v' */
    {0x3C, 0x40, 0x30, 0x40, 0x3C}, /* 'w' */
    {0x44, 0x28, 0x10, 0x28, 0x44}, /* 'x' */
    {0x0C, 0x50, 0x50, 0x50, 0x3C}, /* 'y' */
    {0x44, 0x64, 0x54, 0x4C, 0x44}, /* 'z' */
    {0x00, 0x08, 0x36, 0x41, 0x00}, /* '{' */
    {0x00, 0x00, 0x7F, 0x00, 0x00}, /* '|' */
    {0x00, 0x41, 0x36, 0x08, 0x00}, /* '}' */
    {0x08, 0x04, 0x08, 0x10, 0x08}  /* '~' */
};

/* Secuencia estándar de inicialización SSD1306 128x64 con bomba de carga interna */
static const uint8_t seq_init_ssd1306[] = {
    0xAEU,        /* Display OFF */
    0x20U, 0x02U, /* Modo de direccionamiento por página */
    0xB0U,        /* Página inicial 0 */
    0xC8U,        /* Escaneo COM invertido (orientación normal con header arriba) */
    0x00U, 0x10U, /* Columna inicial 0 */
    0x40U,        /* Línea de inicio 0 */
    0x81U, 0xCFU, /* Contraste alto (legible a plena luz en gabinete) */
    0xA1U,        /* Remapeo de segmentos (columna 127 -> SEG0) */
    0xA6U,        /* Display normal (no invertido) */
    0xA8U, 0x3FU, /* Multiplex ratio = 64 */
    0xA4U,        /* Salida sigue contenido RAM */
    0xD3U, 0x00U, /* Sin desplazamiento vertical */
    0xD5U, 0x80U, /* Oscilador estándar */
    0xD9U, 0xF1U, /* Periodo de precarga */
    0xDAU, 0x12U, /* Configuración pines COM para 128x64 */
    0xDBU, 0x40U, /* Nivel VCOMH */
    0x8DU, 0x14U, /* Habilitar bomba de carga interna (3.3 V) */
    0xAFU         /* Display ON */
};

static uint8_t fb[OLED_PAGINAS][OLED_ANCHO];
static char linea_buf[24];
static char num_a[14];
static char num_b[14];
static bool oled_lista;
static uint8_t espera_reintento;
static uint8_t div_refresco;
static uint8_t paso_vista;

static bool enviar_comandos(I2C_HandleTypeDef *hi2c, const uint8_t *cmds, uint16_t len)
{
    return HAL_I2C_Mem_Write(hi2c, (uint16_t)(OLED_I2C_DIRECCION << 1), 0x00U, I2C_MEMADD_SIZE_8BIT,
                             (uint8_t *)cmds, len, OLED_TIMEOUT_I2C_MS) == HAL_OK;
}

static bool enviar_pagina(I2C_HandleTypeDef *hi2c, uint8_t pagina)
{
    uint8_t pos[3] = {(uint8_t)(0xB0U + pagina), 0x00U, 0x10U};

    if (!enviar_comandos(hi2c, pos, sizeof(pos)))
    {
        return false;
    }
    return HAL_I2C_Mem_Write(hi2c, (uint16_t)(OLED_I2C_DIRECCION << 1), 0x40U, I2C_MEMADD_SIZE_8BIT,
                             fb[pagina], OLED_ANCHO, OLED_TIMEOUT_I2C_MS) == HAL_OK;
}

static bool iniciar_oled(I2C_HandleTypeDef *hi2c)
{
    if (HAL_I2C_IsDeviceReady(hi2c, (uint16_t)(OLED_I2C_DIRECCION << 1), 2U, OLED_TIMEOUT_I2C_MS) != HAL_OK)
    {
        return false;
    }
    return enviar_comandos(hi2c, seq_init_ssd1306, (uint16_t)sizeof(seq_init_ssd1306));
}

static void limpiar_fb(void)
{
    memset(fb, 0, sizeof(fb));
}

static void dibujar_fila(uint8_t pagina, const char *texto)
{
    uint8_t col = 0U;

    if (pagina >= OLED_PAGINAS)
    {
        return;
    }
    while ((*texto != '\0') && ((col + 6U) <= OLED_ANCHO))
    {
        unsigned char c = (unsigned char)*texto++;
        if ((c < 0x20U) || (c > 0x7EU))
        {
            c = '?';
        }
        memcpy(&fb[pagina][col], fuente_5x7[c - 0x20U], 5U);
        fb[pagina][col + 5U] = 0x00U;
        col = (uint8_t)(col + 6U);
    }
}

static const char *fmt_o_guion(char *buf, size_t tam, float val, bool valido, uint8_t dec)
{
    if (!valido || (formatear_decimal(buf, tam, val, dec) == 0U))
    {
        return "---";
    }
    return buf;
}

static void componer_pantalla(const Medicion_t *m, bool mostrar_vista_b)
{
    FechaHora_t fh;
    InversorLog_t inv;
    PerformanceRatio_t pr;
    uint32_t est = estado_obtener();
    bool inv_ok;
    bool eth_ok = estado_red_lista();
    bool sd_ok = (est & EST_FALLA_SD) == 0U;

    limpiar_fb();
    memset(&inv, 0, sizeof(inv));
    inv_ok = modbus_regs_leer_inversor_log(&inv);

    /* ---------- ZONA AMARILLA SUPERIOR (Páginas 0 y 1: fija siempre visible) ---------- */
    if (rtc_obtener(&fh) && (fh.anio >= 2025U))
    {
        (void)snprintf(linea_buf, sizeof(linea_buf), "UMSA PV 1.94kW %02u:%02u",
                       (unsigned)fh.hora, (unsigned)fh.minuto);
    }
    else
    {
        (void)snprintf(linea_buf, sizeof(linea_buf), "UMSA PV 1.94kW --:--");
    }
    dibujar_fila(0U, linea_buf);

    (void)snprintf(linea_buf, sizeof(linea_buf), "ETH:%s INV:%s SD:%s",
                   eth_ok ? "OK" : "--", inv_ok ? "OK" : "--", sd_ok ? "OK" : "--");
    dibujar_fila(1U, linea_buf);

    /* ---------- ZONA AZUL INFERIOR (Páginas 2..7) ---------- */
    if (!mostrar_vista_b)
    {
        /* Vista A: Datos fotovoltaicos clave en vivo (Irradiancia, Potencia, Energía, PR y Temperaturas) */
        (void)snprintf(linea_buf, sizeof(linea_buf), "G_POA:%7s W/m2",
                       fmt_o_guion(num_a, sizeof(num_a), m->g_poa, m->g_valida, 1U));
        dibujar_fila(2U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "P_AC :%7s W",
                       fmt_o_guion(num_a, sizeof(num_a), inv.p_ac, inv_ok, 0U));
        dibujar_fila(3U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "E_hoy:%7s kWh",
                       fmt_o_guion(num_a, sizeof(num_a), inv.e_today, inv_ok, 2U));
        dibujar_fila(4U, linea_buf);

        if (inv_ok && m->g_valida &&
            processing_performance_ratio(inv.p_ac, m->g_poa, m->t_mod, m->t_mod_valida, &pr))
        {
            (void)snprintf(linea_buf, sizeof(linea_buf), "PR   :%7s %%",
                           fmt_o_guion(num_a, sizeof(num_a), pr.pr_inst, true, 1U));
        }
        else if (m->g_valida && (m->g_poa < 50.0f))
        {
            (void)snprintf(linea_buf, sizeof(linea_buf), "PR   :  NOCHE");
        }
        else
        {
            (void)snprintf(linea_buf, sizeof(linea_buf), "PR   :    --- %%");
        }
        dibujar_fila(5U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "T_mod:%7s C",
                       fmt_o_guion(num_a, sizeof(num_a), m->t_mod, m->t_mod_valida, 1U));
        dibujar_fila(6U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "T_amb:%7s C",
                       fmt_o_guion(num_a, sizeof(num_a), m->t_amb, m->t_amb_valida, 1U));
        dibujar_fila(7U, linea_buf);
    }
    else
    {
        /* Vista B: Red Ethernet IP, magnitudes DC/CA Huawei, Factor de Potencia y resiliencia */
        static const uint8_t ip[4] = RED_IP;
        uint32_t up_min = resilience_segundos_activo() / 60U;

        (void)snprintf(linea_buf, sizeof(linea_buf), "IP:%u.%u.%u.%u:%u",
                       (unsigned)ip[0], (unsigned)ip[1], (unsigned)ip[2], (unsigned)ip[3],
                       (unsigned)MODBUS_TCP_PUERTO);
        dibujar_fila(2U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "PV1:%5sV %5sA",
                       fmt_o_guion(num_a, sizeof(num_a), inv.v_pv1, inv_ok, 1U),
                       fmt_o_guion(num_b, sizeof(num_b), inv.i_pv1, inv_ok, 2U));
        dibujar_fila(3U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "VAC:%5sV PF:%s",
                       fmt_o_guion(num_a, sizeof(num_a), inv.v_ac, inv_ok, 1U),
                       fmt_o_guion(num_b, sizeof(num_b), inv.pf, inv_ok, 2U));
        dibujar_fila(4U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "Tinv:%5sC ST:%04X",
                       fmt_o_guion(num_a, sizeof(num_a), inv.t_inv, inv_ok, 1U),
                       (unsigned)inv.status);
        dibujar_fila(5U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "SRAM2:%4u reg", (unsigned)cola_pendientes());
        dibujar_fila(6U, linea_buf);

        (void)snprintf(linea_buf, sizeof(linea_buf), "ALM:%04X  UP:%4lum",
                       (unsigned)(est & 0xFFFFU), (unsigned long)up_min);
        dibujar_fila(7U, linea_buf);
    }
}

void oled_ssd1306_actualizar(I2C_HandleTypeDef *hi2c, const Medicion_t *medicion)
{
    bool mostrar_b;
    uint8_t pag;

    if ((hi2c == NULL) || (medicion == NULL))
    {
        return;
    }

    if (!oled_lista)
    {
        if (espera_reintento > 0U)
        {
            espera_reintento--;
            return;
        }
        if (!iniciar_oled(hi2c))
        {
            espera_reintento = OLED_REINTENTO_S;
            return;
        }
        oled_lista = true;
        div_refresco = 0U;
        paso_vista = 0U;
        log_printf("[OLED] SSD1306 128x64 detectada en 0x%02X\r\n", (unsigned)OLED_I2C_DIRECCION);
    }

    if (div_refresco > 0U)
    {
        div_refresco--;
        return;
    }
    div_refresco = (OLED_PERIODO_S > 0U) ? (OLED_PERIODO_S - 1U) : 0U;

    mostrar_b = (paso_vista >= OLED_VISTA_A_CICLOS);
    paso_vista = (uint8_t)((paso_vista + 1U) % (OLED_VISTA_A_CICLOS + OLED_VISTA_B_CICLOS));

    componer_pantalla(medicion, mostrar_b);

    for (pag = 0U; pag < OLED_PAGINAS; pag++)
    {
        if (!enviar_pagina(hi2c, pag))
        {
            oled_lista = false;
            espera_reintento = OLED_REINTENTO_S;
            log_printf("[OLED] desconectada o error I2C, se reintentará cada %u s\r\n",
                       (unsigned)OLED_REINTENTO_S);
            return;
        }
    }
}

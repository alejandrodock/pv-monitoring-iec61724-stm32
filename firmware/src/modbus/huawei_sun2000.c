/*
 * Maestro Modbus RTU (RS-485 semidúplex) para el inversor Huawei SUN2000-(2KTL-6KTL)-L1.
 *
 * Máquina de estados finitos (FSM) secuencial en 4 bloques contiguos (FC03):
 *   Bloque 0: 32008 (2 regs)  -> Alarm 1, Alarm 2
 *   Bloque 1: 32016 (4 regs)  -> PV1_V, PV1_I, PV2_V, PV2_I
 *   Bloque 2: 32064 (26 regs) -> P_DC, V_AC, I_AC, P_AC, Grid_Freq, T_inv, Inv_Status
 *   Bloque 3: 32106 (10 regs) -> E_total, E_today
 *
 * Cada bloque se consulta separado por SUN2000_PERIODO_BLOQUE_MS (2 s -> ciclo completo
 * cada 8 s, muy por debajo del límite de 60 s de IEC 61724-1 Clase B) sin saturar el bus
 * RS-485 del inversor. Ante excepción 0x06 (Slave Device Busy) se aplica backoff adicional.
 */
#include "huawei_sun2000.h"
#include "config.h"
#include "estado_sistema.h"
#include "log.h"
#include "main.h"
#include "modbus_server.h"
#include "resilience.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>

#define FC_READ_HOLDING         0x03U
#define EXC_SLAVE_BUSY          0x06U

#define RX_RING_TAM             128U    /* potencia de 2 */
#define RX_RING_MASCARA         (RX_RING_TAM - 1U)
#define RX_TRAMA_MAX            64U     /* 3 + 26*2 + 2 = 57 bytes (+1 byte espurio = 58) */
#define NUM_BLOQUES             4U

typedef enum
{
    RTU_OK = 0,
    RTU_TIMEOUT,
    RTU_ERROR_CRC,
    RTU_EXCEPCION_BUSY,
    RTU_EXCEPCION_OTRA,
    RTU_ERROR_TRAMA
} RtuResultado_t;

/* Tablas estándar Modbus RTU CRC-16 (Modbus over Serial Line Specification V1.02, Anexo B) */
static const uint8_t auchCRCHi[256] = {
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40, 0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41,
    0x00, 0xC1, 0x81, 0x40, 0x01, 0xC0, 0x80, 0x41, 0x01, 0xC0, 0x80, 0x41, 0x00, 0xC1, 0x81, 0x40
};

static const uint8_t auchCRCLo[256] = {
    0x00, 0xC0, 0xC1, 0x01, 0xC3, 0x03, 0x02, 0xC2, 0xC6, 0x06, 0x07, 0xC7, 0x05, 0xC5, 0xC4, 0x04,
    0xCC, 0x0C, 0x0D, 0xCD, 0x0F, 0xCF, 0xCE, 0x0E, 0x0A, 0xCA, 0xCB, 0x0B, 0xC9, 0x09, 0x08, 0xC8,
    0xD8, 0x18, 0x19, 0xD9, 0x1B, 0xDB, 0xDA, 0x1A, 0x1E, 0xDE, 0xDF, 0x1F, 0xDD, 0x1D, 0x1C, 0xDC,
    0x14, 0xD4, 0xD5, 0x15, 0xD7, 0x17, 0x16, 0xD6, 0xD2, 0x12, 0x13, 0xD3, 0x11, 0xD1, 0xD0, 0x10,
    0xF0, 0x30, 0x31, 0xF1, 0x33, 0xF3, 0xF2, 0x32, 0x36, 0xF6, 0xF7, 0x37, 0xF5, 0x35, 0x34, 0xF4,
    0x3C, 0xFC, 0xFD, 0x3D, 0xFF, 0x3F, 0x3E, 0xFE, 0xFA, 0x3A, 0x3B, 0xFB, 0x39, 0xF9, 0xF8, 0x38,
    0x28, 0xE8, 0xE9, 0x29, 0xEB, 0x2B, 0x2A, 0xEA, 0xEE, 0x2E, 0x2F, 0xEF, 0x2D, 0xED, 0xEC, 0x2C,
    0xE4, 0x24, 0x25, 0xE5, 0x27, 0xE7, 0xE6, 0x26, 0x22, 0xE2, 0xE3, 0x23, 0xE1, 0x21, 0x20, 0xE0,
    0xA0, 0x60, 0x61, 0xA1, 0x63, 0xA3, 0xA2, 0x62, 0x66, 0xA6, 0xA7, 0x67, 0xA5, 0x65, 0x64, 0xA4,
    0x6C, 0xAC, 0xAD, 0x6D, 0xAF, 0x6F, 0x6E, 0xAE, 0xAA, 0x6A, 0x6B, 0xAB, 0x69, 0xA9, 0xA8, 0x68,
    0x78, 0xB8, 0xB9, 0x79, 0xBB, 0x7B, 0x7A, 0xBA, 0xBE, 0x7E, 0x7F, 0xBF, 0x7D, 0xBD, 0xBC, 0x7C,
    0xB4, 0x74, 0x75, 0xB5, 0x77, 0xB7, 0xB6, 0x76, 0x72, 0xB2, 0xB3, 0x73, 0xB1, 0x71, 0x70, 0xB0,
    0x50, 0x90, 0x91, 0x51, 0x93, 0x53, 0x52, 0x92, 0x96, 0x56, 0x57, 0x97, 0x55, 0x95, 0x94, 0x54,
    0x9C, 0x5C, 0x5D, 0x9D, 0x5F, 0x9F, 0x9E, 0x5E, 0x5A, 0x9A, 0x9B, 0x5B, 0x99, 0x59, 0x58, 0x98,
    0x88, 0x48, 0x49, 0x89, 0x4B, 0x8B, 0x8A, 0x4A, 0x4E, 0x8E, 0x8F, 0x4F, 0x8D, 0x4D, 0x4C, 0x8C,
    0x44, 0x84, 0x85, 0x45, 0x87, 0x47, 0x46, 0x86, 0x82, 0x42, 0x43, 0x83, 0x41, 0x81, 0x80, 0x40
};

/* Búfer circular RX y estado TX dirigidos por interrupción (USART1_IRQHandler a prio 6).
 * Bajar DE/RE dentro de la ISR en TC elimina cualquier jitter por expropiación de FreeRTOS. */
static volatile uint8_t rx_ring[RX_RING_TAM];
static volatile uint8_t rx_head;
static volatile uint8_t rx_tail;

static volatile uint8_t tx_buf[8];
static volatile uint8_t tx_len;
static volatile uint8_t tx_pos;
static volatile bool tx_en_curso;

static TaskHandle_t tarea_inversor;
static volatile uint32_t errores_rs485;

/* Acumuladores de 1 minuto para promediado normativo IEC 61724-1 §6.1 */
static float acum_p_ac;
static float acum_v_ac;
static float acum_i_ac;
static float acum_pf;
static uint16_t acum_inv_n;

void huawei_sun2000_tomar_promedio(PromedioInversor_t *promedio)
{
    taskENTER_CRITICAL();
    if (acum_inv_n > 0U)
    {
        float inv_n = 1.0f / (float)acum_inv_n;
        promedio->p_ac_w = acum_p_ac * inv_n;
        promedio->v_ac_v = acum_v_ac * inv_n;
        promedio->i_ac_a = acum_i_ac * inv_n;
        promedio->power_factor = acum_pf * inv_n;
        promedio->n_muestras = acum_inv_n;
    }
    else
    {
        memset(promedio, 0, sizeof(*promedio));
    }
    acum_p_ac = acum_v_ac = acum_i_ac = acum_pf = 0.0f;
    acum_inv_n = 0U;
    taskEXIT_CRITICAL();
}

/* ---------------------------------------------------------------------------------------- */
/* CRC-16 y decodificación Big-Endian                                                        */
/* ---------------------------------------------------------------------------------------- */

uint16_t huawei_sun2000_crc16(const uint8_t *datos, uint16_t longitud)
{
    uint8_t crc_hi = 0xFFU;
    uint8_t crc_lo = 0xFFU;
    uint8_t indice;

    while (longitud-- > 0U)
    {
        indice = (uint8_t)(crc_lo ^ (*datos++));
        crc_lo = (uint8_t)(crc_hi ^ auchCRCHi[indice]);
        crc_hi = auchCRCLo[indice];
    }
    return (uint16_t)(((uint16_t)crc_hi << 8) | crc_lo);
}

static uint16_t decodificar_u16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static int16_t decodificar_i16(const uint8_t *p)
{
    return (int16_t)decodificar_u16(p);
}

static uint32_t decodificar_u32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static int32_t decodificar_i32(const uint8_t *p)
{
    return (int32_t)decodificar_u32(p);
}

/* ---------------------------------------------------------------------------------------- */
/* Interrupción TX/RX y capa física RS-485 (USART1 + RTO hardware)                          */
/* ---------------------------------------------------------------------------------------- */

uint32_t huawei_sun2000_errores(void)
{
    return errores_rs485;
}

void huawei_sun2000_uart_rx_isr(void)
{
    uint32_t isr = USART1->ISR;
    uint32_t cr1 = USART1->CR1;
    BaseType_t despertar = pdFALSE;

    /* 1) Transmisión por interrupción TXE -> TC */
    if (((isr & USART_ISR_TXE) != 0U) && ((cr1 & USART_CR1_TXEIE) != 0U))
    {
        if (tx_pos < tx_len)
        {
            USART1->TDR = tx_buf[tx_pos++];
        }
        if (tx_pos >= tx_len)
        {
            USART1->CR1 &= ~USART_CR1_TXEIE;
            USART1->CR1 |= USART_CR1_TCIE;
        }
    }

    if (((isr & USART_ISR_TC) != 0U) && ((cr1 & USART_CR1_TCIE) != 0U))
    {
        /* Último bit de parada en el cable: pasar a recepción al instante dentro de la ISR */
        HAL_GPIO_WritePin(RS485_DE_PORT, RS485_DE_PIN, GPIO_PIN_RESET);
        USART1->CR1 &= ~USART_CR1_TCIE;
        USART1->ICR = USART_ICR_TCCF | USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NCF | USART_ICR_PECF |
                      USART_ICR_RTOCF;
        if ((USART1->ISR & USART_ISR_RXNE) != 0U)
        {
            (void)USART1->RDR;
        }
        rx_tail = rx_head;
        tx_en_curso = false;
        USART1->CR1 |= USART_CR1_RXNEIE | USART_CR1_RTOIE;
        if (tarea_inversor != NULL)
        {
            vTaskNotifyGiveFromISR(tarea_inversor, &despertar);
        }
    }

    /* 2) Errores de línea en recepción: limpiar para no bloquear futuras tramas */
    if ((isr & (USART_ISR_ORE | USART_ISR_FE | USART_ISR_NE | USART_ISR_PE)) != 0U)
    {
        USART1->ICR = USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NCF | USART_ICR_PECF;
    }

    /* 3) Byte recibido */
    if (((isr & USART_ISR_RXNE) != 0U) && ((cr1 & USART_CR1_RXNEIE) != 0U))
    {
        uint8_t dato = (uint8_t)(USART1->RDR & 0xFFU);
        uint8_t siguiente = (uint8_t)((rx_head + 1U) & RX_RING_MASCARA);

        if (siguiente != rx_tail)
        {
            rx_ring[rx_head] = dato;
            __DMB();
            rx_head = siguiente;
        }
    }

    /* 4) Receiver Timeout hardware (silencio > t3.5): fin de trama Modbus RTU */
    if (((isr & USART_ISR_RTOF) != 0U) && ((cr1 & USART_CR1_RTOIE) != 0U))
    {
        USART1->ICR = USART_ICR_RTOCF;
        if ((rx_head != rx_tail) && (tarea_inversor != NULL))
        {
            vTaskNotifyGiveFromISR(tarea_inversor, &despertar);
        }
    }

    portYIELD_FROM_ISR(despertar);
}

static uint16_t rx_vaciar_en(uint8_t *destino, uint16_t ya_leidos, uint16_t max_bytes)
{
    while ((rx_head != rx_tail) && (ya_leidos < max_bytes))
    {
        destino[ya_leidos++] = rx_ring[rx_tail];
        __DMB();
        rx_tail = (uint8_t)((rx_tail + 1U) & RX_RING_MASCARA);
    }
    return ya_leidos;
}

static bool transmitir_rtu_isr(const uint8_t *trama, uint8_t longitud)
{
    uint8_t i;
    TickType_t inicio;

    taskENTER_CRITICAL();
    USART1->CR1 &= ~(USART_CR1_RXNEIE | USART_CR1_RTOIE | USART_CR1_TXEIE | USART_CR1_TCIE);
    USART1->ICR = USART_ICR_TCCF | USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NCF | USART_ICR_PECF |
                  USART_ICR_RTOCF;
    taskEXIT_CRITICAL();
    (void)ulTaskNotifyTake(pdTRUE, 0U);

    for (i = 0U; i < longitud; i++)
    {
        tx_buf[i] = trama[i];
    }
    tx_len = longitud;
    tx_pos = 0U;
    tx_en_curso = true;

    HAL_GPIO_WritePin(RS485_DE_PORT, RS485_DE_PIN, GPIO_PIN_SET);
    vTaskDelay(pdMS_TO_TICKS(1U));

    taskENTER_CRITICAL();
    USART1->CR1 |= USART_CR1_TXEIE;
    taskEXIT_CRITICAL();

    inicio = xTaskGetTickCount();
    while (tx_en_curso)
    {
        TickType_t transcurrido = xTaskGetTickCount() - inicio;
        if (transcurrido >= pdMS_TO_TICKS(SUN2000_TX_TIMEOUT_MS))
        {
            taskENTER_CRITICAL();
            USART1->CR1 &= ~(USART_CR1_TXEIE | USART_CR1_TCIE);
            HAL_GPIO_WritePin(RS485_DE_PORT, RS485_DE_PIN, GPIO_PIN_RESET);
            tx_en_curso = false;
            USART1->CR1 |= USART_CR1_RXNEIE | USART_CR1_RTOIE;
            taskEXIT_CRITICAL();
            return false;
        }
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(SUN2000_TX_TIMEOUT_MS) - transcurrido);
    }
    return true;
}

/* Envía una solicitud FC03 (8 bytes) por RS-485 semidúplex y valida la respuesta CRC-16.
 * Tolera hasta 1 byte espurio inicial producto de la conmutación DE/RE del bus RS-485. */
static RtuResultado_t leer_registros_rtu(uint16_t dir_inicial, uint16_t cantidad, uint8_t *datos_out,
                                         uint8_t *excepcion_out)
{
    uint8_t tx[8];
    uint8_t rx[RX_TRAMA_MAX];
    uint16_t bytes_datos = (uint16_t)(cantidad * 2U);
    uint16_t esperada = (uint16_t)(3U + bytes_datos + 2U);
    uint16_t leidos = 0U;
    TickType_t inicio;
    TickType_t limite = pdMS_TO_TICKS(SUN2000_RX_TIMEOUT_MS);

    if ((esperada + 1U) > RX_TRAMA_MAX)
    {
        return RTU_ERROR_TRAMA;
    }

    tx[0] = SUN2000_SLAVE_ID;
    tx[1] = FC_READ_HOLDING;
    tx[2] = (uint8_t)(dir_inicial >> 8);
    tx[3] = (uint8_t)(dir_inicial & 0xFFU);
    tx[4] = (uint8_t)(cantidad >> 8);
    tx[5] = (uint8_t)(cantidad & 0xFFU);
    {
        uint16_t crc = huawei_sun2000_crc16(tx, 6U);
        tx[6] = (uint8_t)(crc & 0xFFU);     /* Modbus RTU transmite CRC Low primero */
        tx[7] = (uint8_t)(crc >> 8);
    }

    if (!transmitir_rtu_isr(tx, sizeof(tx)))
    {
        return RTU_ERROR_TRAMA;
    }

    /* Espera orientada a eventos: el hardware RTO notifica el silencio > t3.5 al finalizar la trama */
    inicio = xTaskGetTickCount();
    for (;;)
    {
        TickType_t transcurrido = xTaskGetTickCount() - inicio;
        uint16_t offset = 0U;
        uint16_t util;
        const uint8_t *trama;

        if (transcurrido < limite)
        {
            (void)ulTaskNotifyTake(pdTRUE, limite - transcurrido);
        }
        leidos = rx_vaciar_en(rx, leidos, RX_TRAMA_MAX);

        /* Descarta 1 posible byte espurio generado al soltar DE/RE en la conmutación semidúplex */
        if ((leidos >= 5U) && (rx[0] != SUN2000_SLAVE_ID) && (rx[1] == SUN2000_SLAVE_ID))
        {
            offset = 1U;
        }
        trama = &rx[offset];
        util = (uint16_t)(leidos - offset);

        /* ¿Trama de excepción Modbus completa (5 bytes)? */
        if ((util >= 5U) && (trama[0] == SUN2000_SLAVE_ID) && (trama[1] == (uint8_t)(FC_READ_HOLDING | 0x80U)))
        {
            uint16_t crc = huawei_sun2000_crc16(trama, 3U);
            uint16_t crc_rx = (uint16_t)((uint16_t)trama[3] | ((uint16_t)trama[4] << 8));

            if (crc != crc_rx)
            {
                return RTU_ERROR_CRC;
            }
            if (excepcion_out != NULL)
            {
                *excepcion_out = trama[2];
            }
            return (trama[2] == EXC_SLAVE_BUSY) ? RTU_EXCEPCION_BUSY : RTU_EXCEPCION_OTRA;
        }

        /* ¿Trama FC03 normal completa? */
        if ((util >= esperada) && (trama[0] == SUN2000_SLAVE_ID) && (trama[1] == FC_READ_HOLDING) &&
            (trama[2] == bytes_datos))
        {
            uint16_t crc = huawei_sun2000_crc16(trama, (uint16_t)(3U + bytes_datos));
            uint16_t crc_rx = (uint16_t)((uint16_t)trama[3U + bytes_datos] | ((uint16_t)trama[4U + bytes_datos] << 8));

            if (crc != crc_rx)
            {
                return RTU_ERROR_CRC;
            }
            memcpy(datos_out, &trama[3], bytes_datos);
            return RTU_OK;
        }

        if ((xTaskGetTickCount() - inicio) >= limite)
        {
            if (leidos == 0U)
            {
                return RTU_TIMEOUT;
            }
            return (util >= 5U) ? RTU_ERROR_TRAMA : RTU_TIMEOUT;
        }
    }
}

/* ---------------------------------------------------------------------------------------- */
/* Consulta secuencial por bloques del mapa Huawei SUN2000-L1                               */
/* ---------------------------------------------------------------------------------------- */

static RtuResultado_t consultar_bloque(uint8_t bloque, DatosInversor_t *d, uint8_t *exc)
{
    uint8_t payload[52];
    RtuResultado_t res;

    switch (bloque)
    {
    case 0U:
        /* Regs 32008..32009: Alarm 1 y Alarm 2 */
        res = leer_registros_rtu(32008U, 2U, payload, exc);
        if (res == RTU_OK)
        {
            d->alarm_1 = decodificar_u16(&payload[0]);
            d->alarm_2 = decodificar_u16(&payload[2]);
            d->valido_alarmas = true;
        }
        return res;

    case 1U:
        /* Regs 32016..32019: PV1_V, PV1_I, PV2_V, PV2_I */
        res = leer_registros_rtu(32016U, 4U, payload, exc);
        if (res == RTU_OK)
        {
            d->pv1_v = (float)decodificar_i16(&payload[0]) / 10.0f;
            d->pv1_i = (float)decodificar_i16(&payload[2]) / 100.0f;
            d->pv2_v = (float)decodificar_i16(&payload[4]) / 10.0f;
            d->pv2_i = (float)decodificar_i16(&payload[6]) / 100.0f;
            d->valido_pv = true;
        }
        return res;

    case 2U:
        /* Regs 32064..32089 (26 regs): P_DC, V_AC(32066/32069), I_AC, P_AC, PF(32084), Freq, T_inv, Status */
        res = leer_registros_rtu(32064U, 26U, payload, exc);
        if (res == RTU_OK)
        {
            uint16_t v_grid_raw = decodificar_u16(&payload[2U * 2U]);            /* 32066 (L/N monofásico) */
            uint16_t v_ph_a_raw = decodificar_u16(&payload[5U * 2U]);            /* 32069 (Fase A respaldo) */
            uint16_t v_ac_raw = (v_grid_raw > 0U) ? v_grid_raw : v_ph_a_raw;
            float p_ac_pos;

            d->p_dc_w = decodificar_i32(&payload[0U * 2U]);                      /* 32064 (I32, W) */
            d->v_ac_v = (float)v_ac_raw / 10.0f;                                 /* 32066/32069 (U16 / 10) */
            d->i_ac_a = (float)decodificar_i32(&payload[8U * 2U]) / 1000.0f;     /* 32072 (I32 / 1000) */
            d->p_ac_w = decodificar_i32(&payload[16U * 2U]);                     /* 32080 (I32, W) */
            d->power_factor = (float)decodificar_i16(&payload[20U * 2U]) / 1000.0f; /* 32084 (I16 / 1000) */
            d->grid_freq_hz = (float)decodificar_u16(&payload[21U * 2U]) / 100.0f;  /* 32085 (U16 / 100) */
            d->t_inv_c = (float)decodificar_i16(&payload[23U * 2U]) / 10.0f;     /* 32087 (I16 / 10) */
            d->inv_status = decodificar_u16(&payload[25U * 2U]);                 /* 32089 (U16) */
            d->valido_potencia = true;

            p_ac_pos = (d->p_ac_w > 0) ? (float)d->p_ac_w : 0.0f;
            taskENTER_CRITICAL();
            acum_p_ac += p_ac_pos;
            acum_v_ac += d->v_ac_v;
            acum_i_ac += d->i_ac_a;
            acum_pf += d->power_factor;
            acum_inv_n++;
            taskEXIT_CRITICAL();
        }
        return res;

    case 3U:
    default:
        /* Regs 32106..32115 (10 regs): E_total (32106) y E_today (32114) */
        res = leer_registros_rtu(32106U, 10U, payload, exc);
        if (res == RTU_OK)
        {
            d->e_total_x100 = decodificar_u32(&payload[0U * 2U]);   /* 32106 (U32, 0.01 kWh) */
            d->e_today_x100 = decodificar_u32(&payload[8U * 2U]);   /* 32114 (U32, 0.01 kWh) */
            d->valido_energia = true;
        }
        return res;
    }
}

/* ---------------------------------------------------------------------------------------- */
/* Tarea FreeRTOS                                                                            */
/* ---------------------------------------------------------------------------------------- */

void vTaskInverter(void *argumento)
{
    DatosInversor_t datos;
    uint8_t bloque = 0U;
    uint8_t fallos_consecutivos = 0U;
    bool en_linea = false;

    (void)argumento;
    memset(&datos, 0, sizeof(datos));
    tarea_inversor = xTaskGetCurrentTaskHandle();

    /* Configura Receiver Timeout hardware (t3.5) y recepción por interrupción en USART1 (prio 6) */
    MODIFY_REG(USART1->RTOR, USART_RTOR_RTO_Msk, (uint32_t)SUN2000_RTO_BITS);
    USART1->CR2 |= USART_CR2_RTOEN;
    USART1->ICR = USART_ICR_RTOCF | USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NCF | USART_ICR_PECF;
    USART1->CR1 |= USART_CR1_RXNEIE | USART_CR1_RTOIE;
    HAL_GPIO_WritePin(RS485_DE_PORT, RS485_DE_PIN, GPIO_PIN_RESET);

    /* Hasta recibir la primera respuesta válida, el inversor figura no disponible */
    estado_marcar(EST_INVERSOR_NO_DISP);
    modbus_regs_actualizar_inversor(&datos);

    for (;;)
    {
        uint8_t exc = 0U;
        RtuResultado_t res;

        resilience_pulso(TAREA_INVERSOR);
        res = consultar_bloque(bloque, &datos, &exc);

        if (res == RTU_OK)
        {
            fallos_consecutivos = 0U;
            if (!en_linea)
            {
                en_linea = true;
                estado_limpiar(EST_INVERSOR_NO_DISP);
                log_printf("[INV] Huawei SUN2000 en línea (RS-485 Slave ID %u)\r\n", SUN2000_SLAVE_ID);
            }
            modbus_regs_actualizar_inversor(&datos);
            bloque = (uint8_t)((bloque + 1U) % NUM_BLOQUES);
            vTaskDelay(pdMS_TO_TICKS(SUN2000_PERIODO_BLOQUE_MS));
        }
        else if (res == RTU_EXCEPCION_BUSY)
        {
            /* El inversor atiende a otro cliente (p. ej. Dongle/FusionSolar): ceder sin marcar caída */
            log_printf("[INV] excepción 0x06 (Slave Device Busy), backoff %u ms\r\n", SUN2000_BACKOFF_BUSY_MS);
            vTaskDelay(pdMS_TO_TICKS(SUN2000_BACKOFF_BUSY_MS));
        }
        else
        {
            errores_rs485++;
            if (fallos_consecutivos < 255U)
            {
                fallos_consecutivos++;
            }
            if (fallos_consecutivos == (SUN2000_FALLOS_NO_DISP * NUM_BLOQUES))
            {
                if (en_linea)
                {
                    log_printf("[INV] pérdida de comunicación RS-485 con Huawei SUN2000 (código %d, exc 0x%02X)\r\n",
                               (int)res, exc);
                }
                en_linea = false;
                memset(&datos, 0, sizeof(datos));
                estado_marcar(EST_INVERSOR_NO_DISP);
                modbus_regs_actualizar_inversor(&datos);
            }
            bloque = (uint8_t)((bloque + 1U) % NUM_BLOQUES);
            vTaskDelay(pdMS_TO_TICKS(SUN2000_PERIODO_BLOQUE_MS));
        }
    }
}

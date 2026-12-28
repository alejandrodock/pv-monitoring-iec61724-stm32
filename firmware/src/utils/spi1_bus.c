/*
 * Bus SPI1 compartido. SPI1 cuelga de APB2 (80 MHz); el divisor de baudios (CR1.BR) se cambia
 * con el periférico deshabilitado (SPE = 0), como exige el manual de referencia (RM0394).
 * Las transferencias son bloqueantes por sondeo: un bloque de 512 bytes a 10 MHz tarda ~0.4 ms.
 *
 * Resiliencia:
 *  - xSPIMutex se toma con un plazo de SPI1_TIMEOUT_MUTEX_MS. Si vence, la operación falla de
 *    forma controlada (el llamador lo trata como error de dispositivo) en vez de bloquear la
 *    tarea para siempre. Un mutex de FreeRTOS no puede liberarse desde otra tarea: si la dueña
 *    del bus se cuelga, deja de dar su pulso de vida y el IWDG reinicia el nodo.
 *  - Solo la tarea dueña del mutex puede transferir: una tarea que no obtuvo el bus no toca SCK,
 *    MOSI ni las selecciones de chip, así nunca hay dos dispositivos seleccionados a la vez.
 *  - Tras un error o timeout de la HAL, el periférico se reinicia (DeInit/Init) conservando la
 *    velocidad del dispositivo; lo hace la tarea dueña, sin ninguna transferencia en curso.
 */
#include "spi1_bus.h"
#include "main.h"
#include "task.h"
#include <string.h>

#define SPI1_TIMEOUT_MS         100U
#define SPI1_TIMEOUT_MUTEX_MS   500U

static volatile uint32_t errores_spi;
static volatile uint32_t timeouts_mutex;

static uint32_t prescaler_de(Spi1Dispositivo_t dispositivo)
{
    switch (dispositivo)
    {
    case SPI1_DISP_SD_LENTO:
        return SPI_BAUDRATEPRESCALER_256;   /* 80 MHz / 256 = 312.5 kHz */
    case SPI1_DISP_SD_RAPIDO:
    case SPI1_DISP_W5500:
    default:
        return SPI_BAUDRATEPRESCALER_8;     /* 80 MHz / 8 = 10 MHz (margen para cableado) */
    }
}

void spi1_bus_velocidad(Spi1Dispositivo_t dispositivo)
{
    uint32_t prescaler = prescaler_de(dispositivo);

    if ((hspi1.Instance->CR1 & SPI_CR1_BR) == prescaler)
    {
        return;
    }
    /* BR solo se puede cambiar con el SPI deshabilitado; la HAL lo vuelve a habilitar
     * en la siguiente transferencia */
    __HAL_SPI_DISABLE(&hspi1);
    MODIFY_REG(hspi1.Instance->CR1, SPI_CR1_BR, prescaler);
    hspi1.Init.BaudRatePrescaler = prescaler;
}

bool spi1_bus_tomar(Spi1Dispositivo_t dispositivo)
{
    if (xSemaphoreTake(xSPIMutex, pdMS_TO_TICKS(SPI1_TIMEOUT_MUTEX_MS)) != pdTRUE)
    {
        timeouts_mutex++;
        return false;
    }
    spi1_bus_velocidad(dispositivo);
    return true;
}

void spi1_bus_liberar(void)
{
    /* Solo falla si la tarea no es la dueña del mutex: error de programación */
    if (xSemaphoreGive(xSPIMutex) != pdTRUE)
    {
        Error_Handler();
    }
}

bool spi1_bus_soy_dueno(void)
{
    return xSemaphoreGetMutexHolder(xSPIMutex) == xTaskGetCurrentTaskHandle();
}

/* Reinicia SPI1 tras un error de la HAL (desborde, modo erróneo, timeout de FIFO) */
static void reiniciar_periferico(void)
{
    uint32_t prescaler = hspi1.Init.BaudRatePrescaler;

    (void)HAL_SPI_Abort(&hspi1);
    (void)HAL_SPI_DeInit(&hspi1);
    hspi1.Init.BaudRatePrescaler = prescaler;
    if (HAL_SPI_Init(&hspi1) != HAL_OK)
    {
        errores_spi++;
    }
}

bool spi1_intercambiar(const uint8_t *tx, uint8_t *rx, uint16_t longitud)
{
    if (longitud == 0U)
    {
        return true;
    }
    if (!spi1_bus_soy_dueno())
    {
        return false;
    }
    /* La HAL no modifica el búfer de transmisión: el cast a no-const es seguro */
    if (HAL_SPI_TransmitReceive(&hspi1, (uint8_t *)tx, rx, longitud, SPI1_TIMEOUT_MS) != HAL_OK)
    {
        errores_spi++;
        reiniciar_periferico();
        return false;
    }
    return true;
}

bool spi1_enviar(const uint8_t *tx, uint16_t longitud)
{
    if (longitud == 0U)
    {
        return true;
    }
    if (!spi1_bus_soy_dueno())
    {
        return false;
    }
    if (HAL_SPI_Transmit(&hspi1, (uint8_t *)tx, longitud, SPI1_TIMEOUT_MS) != HAL_OK)
    {
        errores_spi++;
        reiniciar_periferico();
        return false;
    }
    return true;
}

bool spi1_recibir(uint8_t *rx, uint16_t longitud)
{
    /* En maestro full-duplex hay que transmitir algo mientras se recibe: la microSD exige
     * que MOSI esté en alto (0xFF). Se rellena el propio búfer y se transmite/recibe sobre él;
     * es seguro porque el índice de transmisión siempre va por delante del de recepción. */
    memset(rx, 0xFF, longitud);
    return spi1_intercambiar(rx, rx, longitud);
}

uint8_t spi1_byte(uint8_t tx)
{
    uint8_t rx = 0xFFU;

    if (!spi1_intercambiar(&tx, &rx, 1U))
    {
        return 0xFFU;
    }
    return rx;
}

uint32_t spi1_errores(void)
{
    return errores_spi;
}

uint32_t spi1_timeouts_mutex(void)
{
    return timeouts_mutex;
}

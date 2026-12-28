/*
 * Consola de depuración. Cada mensaje se formatea en un búfer estático protegido por el mutex
 * y se envía de una vez por USART2, así los mensajes de varias tareas no se mezclan.
 */
#include "log.h"
#include "main.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>

#define LOG_TAM_BUFER       160U
#define LOG_TIMEOUT_UART_MS 100U

static SemaphoreHandle_t mutex_log;
static char bufer_log[LOG_TAM_BUFER];

void log_iniciar(void)
{
    mutex_log = xSemaphoreCreateMutex();
    if (mutex_log == NULL)
    {
        Error_Handler();
    }
}

static void escribir(const char *formato, va_list args)
{
    int n = vsnprintf(bufer_log, sizeof(bufer_log), formato, args);
    if (n <= 0)
    {
        return;
    }
    if ((size_t)n >= sizeof(bufer_log))
    {
        n = (int)sizeof(bufer_log) - 1;   /* mensaje truncado */
    }
    /* Error de UART: no hay a quién avisar, se pierde el mensaje */
    (void)HAL_UART_Transmit(&huart2, (uint8_t *)bufer_log, (uint16_t)n, LOG_TIMEOUT_UART_MS);
}

void log_printf(const char *formato, ...)
{
    va_list args;
    bool con_mutex = (mutex_log != NULL) && (xTaskGetSchedulerState() == taskSCHEDULER_RUNNING);

    if (con_mutex && (xSemaphoreTake(mutex_log, portMAX_DELAY) != pdTRUE))
    {
        return;
    }
    va_start(args, formato);
    escribir(formato, args);
    va_end(args);
    if (con_mutex)
    {
        (void)xSemaphoreGive(mutex_log);
    }
}

size_t formatear_decimal(char *destino, size_t tamano, float valor, uint8_t decimales)
{
    static const uint32_t potencias[] = {1U, 10U, 100U, 1000U, 10000U};
    uint32_t escala;
    uint32_t entero;
    uint32_t fraccion;
    uint64_t escalado;
    bool negativo = (valor < 0.0f);
    int n;

    if (decimales >= (sizeof(potencias) / sizeof(potencias[0])))
    {
        decimales = (uint8_t)((sizeof(potencias) / sizeof(potencias[0])) - 1U);
    }
    escala = potencias[decimales];

    if (negativo)
    {
        valor = -valor;
    }
    /* Límite para no desbordar el entero de 64 bits (valores físicos muy por debajo) */
    if (valor > 1.0e9f)
    {
        valor = 1.0e9f;
    }
    escalado = (uint64_t)((valor * (float)escala) + 0.5f);
    entero = (uint32_t)(escalado / escala);
    fraccion = (uint32_t)(escalado % escala);
    if (escalado == 0U)
    {
        negativo = false;   /* evita "-0.00" */
    }

    if (decimales == 0U)
    {
        n = snprintf(destino, tamano, "%s%lu", negativo ? "-" : "", (unsigned long)entero);
    }
    else
    {
        n = snprintf(destino, tamano, "%s%lu.%0*lu", negativo ? "-" : "", (unsigned long)entero,
                     (int)decimales, (unsigned long)fraccion);
    }
    if ((n < 0) || ((size_t)n >= tamano))
    {
        if (tamano > 0U)
        {
            destino[0] = '\0';
        }
        return 0U;
    }
    return (size_t)n;
}

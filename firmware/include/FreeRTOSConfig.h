/*
 * Configuración de FreeRTOS para NUCLEO-L432KC (Cortex-M4F a 80 MHz)
 * Puerto: GCC/ARM_CM4F, gestor de memoria: heap_4
 */
#ifndef FREERTOS_CONFIG_H
#define FREERTOS_CONFIG_H

/* Solo el compilador de C ve estas declaraciones (el puerto incluye este fichero también desde ensamblador) */
#if defined(__ICCARM__) || defined(__CC_ARM) || defined(__GNUC__)
#include <stdint.h>
extern uint32_t SystemCoreClock;
extern void Error_Handler(void);
#endif

/* Planificador */
#define configUSE_PREEMPTION                     1
#define configUSE_TIME_SLICING                   1
#define configUSE_PORT_OPTIMISED_TASK_SELECTION  1
#define configUSE_TICKLESS_IDLE                  0
#define configCPU_CLOCK_HZ                       (SystemCoreClock)
#define configTICK_RATE_HZ                       ((TickType_t)1000)
#define configMAX_PRIORITIES                     7
#define configMINIMAL_STACK_SIZE                 ((uint16_t)128)
#define configMAX_TASK_NAME_LEN                  16
#define configTICK_TYPE_WIDTH_IN_BITS            TICK_TYPE_WIDTH_32_BITS
#define configIDLE_SHOULD_YIELD                  1
#define configUSE_TASK_NOTIFICATIONS             1
#define configUSE_MUTEXES                        1
#define configUSE_RECURSIVE_MUTEXES              0
#define configUSE_COUNTING_SEMAPHORES            0
#define configQUEUE_REGISTRY_SIZE                8
#define configUSE_NEWLIB_REENTRANT               0
#define configENABLE_BACKWARD_COMPATIBILITY      0

/* Memoria: 20 KB de heap para FreeRTOS (pilas y TCB de las 6 tareas + temporizadores) */
#define configSUPPORT_STATIC_ALLOCATION          0
#define configSUPPORT_DYNAMIC_ALLOCATION         1
#define configTOTAL_HEAP_SIZE                    ((size_t)(20 * 1024))

/* Hooks */
#define configUSE_IDLE_HOOK                      0
#define configUSE_TICK_HOOK                      0
#define configCHECK_FOR_STACK_OVERFLOW           2
#define configUSE_MALLOC_FAILED_HOOK             1

/* Estadísticas y trazas */
#define configUSE_TRACE_FACILITY                 1
#define configGENERATE_RUN_TIME_STATS            0
#define configUSE_STATS_FORMATTING_FUNCTIONS     0

/* Corrutinas */
#define configUSE_CO_ROUTINES                    0

/* Temporizadores software (deshabilitados: no se usan xTimer*, libera ~1.3 KB de heap) */
#define configUSE_TIMERS                         0
#define configTIMER_TASK_PRIORITY                2
#define configTIMER_QUEUE_LENGTH                 10
#define configTIMER_TASK_STACK_DEPTH             256

/* Funciones de la API incluidas */
#define INCLUDE_vTaskPrioritySet                 1
#define INCLUDE_uxTaskPriorityGet                1
#define INCLUDE_vTaskDelete                      1
#define INCLUDE_vTaskSuspend                     1
#define INCLUDE_xTaskDelayUntil                  1
#define INCLUDE_vTaskDelay                       1
#define INCLUDE_xTaskGetSchedulerState           1
#define INCLUDE_uxTaskGetStackHighWaterMark      1
#define INCLUDE_xTaskGetCurrentTaskHandle        1
#define INCLUDE_xSemaphoreGetMutexHolder         1   /* spi1_bus: solo el dueño del bus transfiere */

/* Prioridades de interrupción del Cortex-M (4 bits en STM32L4) */
#ifdef __NVIC_PRIO_BITS
#define configPRIO_BITS                          __NVIC_PRIO_BITS
#else
#define configPRIO_BITS                          4
#endif

/* Prioridad más baja: la usan el SysTick y PendSV del kernel */
#define configLIBRARY_LOWEST_INTERRUPT_PRIORITY      15
/* Ninguna ISR con prioridad numérica menor que 5 puede llamar a la API ...FromISR() */
#define configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY 5

#define configKERNEL_INTERRUPT_PRIORITY      (configLIBRARY_LOWEST_INTERRUPT_PRIORITY << (8 - configPRIO_BITS))
#define configMAX_SYSCALL_INTERRUPT_PRIORITY (configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY << (8 - configPRIO_BITS))

/* Si falla una comprobación interna del kernel, Error_Handler() registra la causa
 * (CAUSA_SW_ERROR_HANDLER) y reinicia el nodo en lugar de dejarlo colgado */
#define configASSERT(x)                                                                                                \
    if ((x) == 0)                                                                                                      \
    {                                                                                                                  \
        taskDISABLE_INTERRUPTS();                                                                                      \
        Error_Handler();                                                                                               \
    }

/* Handlers del kernel con los nombres de la tabla de vectores CMSIS.
 * SysTick_Handler no se mapea: está en stm32l4xx_it.c y llama a xPortSysTickHandler(). */
#define vPortSVCHandler    SVC_Handler
#define xPortPendSVHandler PendSV_Handler

#endif /* FREERTOS_CONFIG_H */

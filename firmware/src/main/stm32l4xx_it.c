#include "main.h"
#include "huawei_sun2000.h"
#include "resilience.h"
#include "FreeRTOS.h"
#include "task.h"

extern TIM_HandleTypeDef htim6;

void xPortSysTickHandler(void);

/* NMI: en este micro solo la provocan un error de paridad de SRAM2 o un doble error ECC de la
 * Flash (no hay HSE ni CSS). Ninguno es recuperable: se registra la causa y se reinicia. */
void NMI_Handler(void)
{
    resilience_reiniciar(CAUSA_SW_NMI);
}

/* HardFault_Handler está en src/resilience/resilience.c: guarda el marco de pila y reinicia.
 * MemManage, BusFault y UsageFault no están habilitadas (SCB->SHCSR), así que escalan a HardFault. */

void MemManage_Handler(void)
{
    while (1)
    {
    }
}

void BusFault_Handler(void)
{
    while (1)
    {
    }
}

void UsageFault_Handler(void)
{
    while (1)
    {
    }
}

/* SVC_Handler y PendSV_Handler los implementa el puerto de FreeRTOS (ver FreeRTOSConfig.h) */

void DebugMon_Handler(void)
{
}

/* SysTick: tick de FreeRTOS */
void SysTick_Handler(void)
{
    if (xTaskGetSchedulerState() != taskSCHEDULER_NOT_STARTED)
    {
        xPortSysTickHandler();
    }
}

/* TIM6: base de tiempos de la HAL (HAL_Delay, timeouts) */
void TIM6_DAC_IRQHandler(void)
{
    HAL_TIM_IRQHandler(&htim6);
}

/* PVD (EXTI 16): VDD cruza ~2.9 V. La HAL llama a HAL_PWR_PVDCallback() (resilience.c) */
void PVD_PVM_IRQHandler(void)
{
    HAL_PWREx_PVD_PVM_IRQHandler();
}

/* LSE Clock Security System (RCC / EXTI 19): detecta falla del cristal LSE en marcha */
void RCC_IRQHandler(void)
{
    HAL_RCCEx_LSECSS_IRQHandler();
}

void TAMP_STAMP_IRQHandler(void)
{
    if (__HAL_RCC_LSECSS_EXTI_GET_FLAG())
    {
        __HAL_RCC_LSECSS_EXTI_CLEAR_FLAG();
        HAL_RCCEx_LSECSS_IRQHandler();
    }
}

/* USART1 (RS-485 Modbus RTU): TXE/TC con bajada inmediata de DE/RE, RXNE y RTO hardware */
void USART1_IRQHandler(void)
{
    huawei_sun2000_uart_rx_isr();
}

/*
 * Base de tiempos de la HAL sobre TIM6 (1 ms).
 * El SysTick queda reservado para FreeRTOS.
 * Sustituye a las funciones __weak HAL_InitTick/HAL_SuspendTick/HAL_ResumeTick de stm32l4xx_hal.c
 */
#include "main.h"

TIM_HandleTypeDef htim6;

HAL_StatusTypeDef HAL_InitTick(uint32_t TickPriority)
{
    RCC_ClkInitTypeDef clk;
    uint32_t latencia;
    uint32_t reloj_tim;

    if (TickPriority >= (1UL << __NVIC_PRIO_BITS))
    {
        return HAL_ERROR;
    }

    __HAL_RCC_TIM6_CLK_ENABLE();

    /* Reloj de TIM6: PCLK1, x2 si el prescaler de APB1 no es 1 */
    HAL_RCC_GetClockConfig(&clk, &latencia);
    reloj_tim = HAL_RCC_GetPCLK1Freq();
    if (clk.APB1CLKDivider != RCC_HCLK_DIV1)
    {
        reloj_tim *= 2U;
    }

    /* Contador a 1 MHz y desbordamiento cada 1000 cuentas -> 1 kHz */
    htim6.Instance = TIM6;
    htim6.Init.Prescaler = (reloj_tim / 1000000U) - 1U;
    htim6.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim6.Init.Period = (1000000U / 1000U) - 1U;
    htim6.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim6.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
    if (HAL_TIM_Base_Init(&htim6) != HAL_OK)
    {
        return HAL_ERROR;
    }

    HAL_NVIC_SetPriority(TIM6_DAC_IRQn, TickPriority, 0U);
    HAL_NVIC_EnableIRQ(TIM6_DAC_IRQn);
    uwTickPrio = TickPriority;

    return HAL_TIM_Base_Start_IT(&htim6);
}

void HAL_SuspendTick(void)
{
    __HAL_TIM_DISABLE_IT(&htim6, TIM_IT_UPDATE);
}

void HAL_ResumeTick(void)
{
    __HAL_TIM_ENABLE_IT(&htim6, TIM_IT_UPDATE);
}

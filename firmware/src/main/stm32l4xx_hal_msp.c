#include "main.h"

void HAL_MspInit(void)
{
    __HAL_RCC_SYSCFG_CLK_ENABLE();
    __HAL_RCC_PWR_CLK_ENABLE();
}

void HAL_UART_MspInit(UART_HandleTypeDef *huart)
{
    GPIO_InitTypeDef gpio = {0};
    RCC_PeriphCLKInitTypeDef periph = {0};

    if (huart->Instance == USART1)
    {
        periph.PeriphClockSelection = RCC_PERIPHCLK_USART1;
        periph.Usart1ClockSelection = RCC_USART1CLKSOURCE_PCLK2;
        if (HAL_RCCEx_PeriphCLKConfig(&periph) != HAL_OK)
        {
            Error_Handler();
        }

        __HAL_RCC_USART1_CLK_ENABLE();
        __HAL_RCC_GPIOB_CLK_ENABLE();

        /* PB6 -> USART1_TX (D5, AF7), PB7 -> USART1_RX (D4, AF7) para MAX3485 (RS-485) */
        gpio.Pin = RS485_TX_PIN | RS485_RX_PIN;
        gpio.Mode = GPIO_MODE_AF_PP;
        gpio.Pull = GPIO_PULLUP;
        gpio.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
        gpio.Alternate = GPIO_AF7_USART1;
        HAL_GPIO_Init(RS485_TX_PORT, &gpio);

        /* Prioridad 6 (>= configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY = 5) */
        HAL_NVIC_SetPriority(USART1_IRQn, 6, 0);
        HAL_NVIC_EnableIRQ(USART1_IRQn);
    }
    else if (huart->Instance == USART2)
    {
        periph.PeriphClockSelection = RCC_PERIPHCLK_USART2;
        periph.Usart2ClockSelection = RCC_USART2CLKSOURCE_PCLK1;
        if (HAL_RCCEx_PeriphCLKConfig(&periph) != HAL_OK)
        {
            Error_Handler();
        }

        __HAL_RCC_USART2_CLK_ENABLE();
        __HAL_RCC_GPIOA_CLK_ENABLE();

        /* PA2 -> USART2_TX (AF7) */
        gpio.Pin = VCP_TX_PIN;
        gpio.Mode = GPIO_MODE_AF_PP;
        gpio.Pull = GPIO_NOPULL;
        gpio.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
        gpio.Alternate = GPIO_AF7_USART2;
        HAL_GPIO_Init(VCP_TX_PORT, &gpio);

        /* PA15 -> USART2_RX (AF3) */
        gpio.Pin = VCP_RX_PIN;
        gpio.Alternate = GPIO_AF3_USART2;
        HAL_GPIO_Init(VCP_RX_PORT, &gpio);
    }
}

void HAL_UART_MspDeInit(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1)
    {
        HAL_NVIC_DisableIRQ(USART1_IRQn);
        __HAL_RCC_USART1_CLK_DISABLE();
        HAL_GPIO_DeInit(RS485_TX_PORT, RS485_TX_PIN | RS485_RX_PIN);
    }
    else if (huart->Instance == USART2)
    {
        __HAL_RCC_USART2_CLK_DISABLE();
        HAL_GPIO_DeInit(GPIOA, VCP_TX_PIN | VCP_RX_PIN);
    }
}

void HAL_SPI_MspInit(SPI_HandleTypeDef *hspi)
{
    GPIO_InitTypeDef gpio = {0};

    if (hspi->Instance == SPI1)
    {
        __HAL_RCC_SPI1_CLK_ENABLE();
        __HAL_RCC_GPIOA_CLK_ENABLE();
        __HAL_RCC_GPIOB_CLK_ENABLE();

        /* PA1 -> SPI1_SCK, PB4 -> SPI1_MISO, PB5 -> SPI1_MOSI (todos AF5) */
        gpio.Mode = GPIO_MODE_AF_PP;
        gpio.Pull = GPIO_NOPULL;
        gpio.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
        gpio.Alternate = GPIO_AF5_SPI1;
        gpio.Pin = SPI1_SCK_PIN;
        HAL_GPIO_Init(SPI1_SCK_PORT, &gpio);
        gpio.Pin = SPI1_MOSI_PIN;
        HAL_GPIO_Init(SPI1_MOSI_PORT, &gpio);

        /* MISO con pull-up: la microSD lo deja flotando con CS en alto */
        gpio.Pin = SPI1_MISO_PIN;
        gpio.Pull = GPIO_PULLUP;
        HAL_GPIO_Init(SPI1_MISO_PORT, &gpio);
    }
}

void HAL_SPI_MspDeInit(SPI_HandleTypeDef *hspi)
{
    if (hspi->Instance == SPI1)
    {
        __HAL_RCC_SPI1_CLK_DISABLE();
        HAL_GPIO_DeInit(SPI1_SCK_PORT, SPI1_SCK_PIN);
        HAL_GPIO_DeInit(GPIOB, SPI1_MISO_PIN | SPI1_MOSI_PIN);
    }
}

void HAL_I2C_MspInit(I2C_HandleTypeDef *hi2c)
{
    GPIO_InitTypeDef gpio = {0};
    RCC_PeriphCLKInitTypeDef periph = {0};

    if (hi2c->Instance == I2C1)
    {
        periph.PeriphClockSelection = RCC_PERIPHCLK_I2C1;
        periph.I2c1ClockSelection = RCC_I2C1CLKSOURCE_PCLK1;
        if (HAL_RCCEx_PeriphCLKConfig(&periph) != HAL_OK)
        {
            Error_Handler();
        }

        __HAL_RCC_GPIOA_CLK_ENABLE();

        /* PA9 -> I2C1_SCL, PA10 -> I2C1_SDA (AF4), drenador abierto. El pull-up interno
         * (~40 kOhm) solo es de apoyo: el bus necesita pull-ups externos de 4.7 kOhm. */
        gpio.Pin = I2C1_SCL_PIN | I2C1_SDA_PIN;
        gpio.Mode = GPIO_MODE_AF_OD;
        gpio.Pull = GPIO_PULLUP;
        gpio.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
        gpio.Alternate = GPIO_AF4_I2C1;
        HAL_GPIO_Init(GPIOA, &gpio);

        __HAL_RCC_I2C1_CLK_ENABLE();
    }
}

void HAL_I2C_MspDeInit(I2C_HandleTypeDef *hi2c)
{
    if (hi2c->Instance == I2C1)
    {
        /* Reset del periférico para salir de estados de bus ocupado */
        __HAL_RCC_I2C1_FORCE_RESET();
        __HAL_RCC_I2C1_RELEASE_RESET();
        __HAL_RCC_I2C1_CLK_DISABLE();
        HAL_GPIO_DeInit(GPIOA, I2C1_SCL_PIN | I2C1_SDA_PIN);
    }
}

void HAL_ADC_MspInit(ADC_HandleTypeDef *hadc)
{
    GPIO_InitTypeDef gpio = {0};
    RCC_PeriphCLKInitTypeDef periph = {0};

    if (hadc->Instance == ADC1)
    {
        periph.PeriphClockSelection = RCC_PERIPHCLK_ADC;
        periph.AdcClockSelection = RCC_ADCCLKSOURCE_SYSCLK;
        if (HAL_RCCEx_PeriphCLKConfig(&periph) != HAL_OK)
        {
            Error_Handler();
        }

        __HAL_RCC_ADC_CLK_ENABLE();
        __HAL_RCC_GPIOA_CLK_ENABLE();

        /* PA0 -> ADC1_IN5 */
        gpio.Pin = UV_ADC_PIN;
        gpio.Mode = GPIO_MODE_ANALOG;
        gpio.Pull = GPIO_NOPULL;
        HAL_GPIO_Init(UV_ADC_PORT, &gpio);
    }
}

void HAL_ADC_MspDeInit(ADC_HandleTypeDef *hadc)
{
    if (hadc->Instance == ADC1)
    {
        __HAL_RCC_ADC_CLK_DISABLE();
        HAL_GPIO_DeInit(UV_ADC_PORT, UV_ADC_PIN);
    }
}

void HAL_RTC_MspInit(RTC_HandleTypeDef *hrtc_msp)
{
    RCC_PeriphCLKInitTypeDef periph = {0};

    if (hrtc_msp->Instance == RTC)
    {
        /* Si la fuente cambia respecto a la del dominio de respaldo, la HAL lo reinicia
         * (se pierde la hora); con la misma fuente se conserva entre reinicios */
        periph.PeriphClockSelection = RCC_PERIPHCLK_RTC;
        periph.RTCClockSelection = reloj_lse_activo ? RCC_RTCCLKSOURCE_LSE : RCC_RTCCLKSOURCE_LSI;
        if (HAL_RCCEx_PeriphCLKConfig(&periph) != HAL_OK)
        {
            Error_Handler();
        }
        __HAL_RCC_RTC_ENABLE();
#if defined(__HAL_RCC_RTCAPB_CLK_ENABLE)
        __HAL_RCC_RTCAPB_CLK_ENABLE();
#endif
    }
}

void HAL_RTC_MspDeInit(RTC_HandleTypeDef *hrtc_msp)
{
    if (hrtc_msp->Instance == RTC)
    {
        __HAL_RCC_RTC_DISABLE();
    }
}

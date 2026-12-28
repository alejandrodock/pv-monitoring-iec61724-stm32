/*
 * Nodo embebido de adquisición — Plataforma de Monitoreo Fotovoltaico (UMSA, ETN1040)
 * Placa: NUCLEO-L432KC (STM32L432KC, Cortex-M4F a 80 MHz) con FreeRTOS
 *  - Reloj del sistema a 80 MHz (MSI 4 MHz + PLL), MSI ajustado por el LSE (modo PLL del MSI)
 *  - RTC con LSE de 32.768 kHz (LSI de respaldo si el cristal no arranca)
 *  - SPI1 compartido W5500 + microSD (xSPIMutex), I2C1 -> ADS1115, USART1 -> RS-485 (Huawei SUN2000), ADC1 -> UV
 *  - printf por USART2 -> puerto COM virtual del ST-LINK (115200 8N1)
 *  - SysTick para FreeRTOS, TIM6 como base de tiempos de la HAL
 *
 * Tareas (prioridad):
 *  5  Watchdog        supervisa los pulsos de vida de las demás y refresca el IWDG (3.2 s)
 *  4  Sensores        muestreo de irradiancia (SP Lite2), 2x PT100 (GTP-SG) y UV cada 1 s
 *  3  Modbus          W5500: supervisión del enlace y servidor Modbus TCP (puerto 502)
 *  2  Inversor        maestro Modbus RTU sobre RS-485 (USART1/MAX3485 -> Huawei SUN2000)
 *  2  Almacenamiento  cola SRAM2 -> CSV en microSD cada 60 s y sincronización SNTP del RTC
 *  1  Latido          LD3 a 1 Hz y resumen de estado por consola
 *
 * Orden de arranque: toda la inicialización de la HAL va ANTES de la primera llamada a la API de
 * FreeRTOS. Crear un objeto del kernel antes del planificador enmascara las interrupciones de
 * prioridad >= configMAX_SYSCALL_INTERRUPT_PRIORITY (incluido TIM6) hasta vTaskStartScheduler(),
 * y los timeouts de la HAL dejarían de avanzar.
 */
#include "main.h"
#include "config.h"
#include "estado_sistema.h"
#include "huawei_sun2000.h"
#include "log.h"
#include "modbus_server.h"
#include "network.h"
#include "resilience.h"
#include "rtc_sntp.h"
#include "cola_sram2.h"
#include "sd_logger.h"
#include "sensors.h"
#include "spi1_bus.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"

/* Pilas en palabras de 32 bits */
#define PILA_WATCHDOG       256U
#define PILA_SENSORES       384U
#define PILA_MODBUS         512U
#define PILA_INVERSOR       384U
#define PILA_ALMACENAMIENTO 768U
#define PILA_LATIDO         384U

#define PRIORIDAD_WATCHDOG       (tskIDLE_PRIORITY + 5U)
#define PRIORIDAD_SENSORES       (tskIDLE_PRIORITY + 4U)
#define PRIORIDAD_MODBUS         (tskIDLE_PRIORITY + 3U)
#define PRIORIDAD_INVERSOR       (tskIDLE_PRIORITY + 2U)
#define PRIORIDAD_ALMACENAMIENTO (tskIDLE_PRIORITY + 2U)
#define PRIORIDAD_LATIDO         (tskIDLE_PRIORITY + 1U)

#define PERIODO_LATIDO_MS        500U
#define VUELTAS_RESUMEN          20U     /* resumen por consola cada 10 s */

/* I2C1 a 100 kHz (modo estándar) con I2CCLK = PCLK1 = 80 MHz, tr = tf = 0 (calculado con CubeMX) */
#define I2C1_TIMING_100KHZ       0x10909CECU

/* IWDG: LSI 32 kHz / 32 = 1 kHz; recarga 3200 -> 3.2 s */
#define IWDG_RECARGA_3S2         3200U

UART_HandleTypeDef huart1;
UART_HandleTypeDef huart2;
SPI_HandleTypeDef hspi1;
I2C_HandleTypeDef hi2c1;
ADC_HandleTypeDef hadc1;
RTC_HandleTypeDef hrtc;
IWDG_HandleTypeDef hiwdg;

/* Exclusión mutua del bus SPI1 compartido por el W5500 y la microSD (ver spi1_bus.h) */
SemaphoreHandle_t xSPIMutex;

/* true si el RTC funciona con el LSE; false si se cayó al LSI de respaldo */
bool reloj_lse_activo;

static void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_USART1_UART_Init(void);
static void MX_USART2_UART_Init(void);
static void MX_RTC_Init(void);
static void MX_SPI1_Init(void);
static void MX_I2C1_Init(void);
static void MX_ADC1_Init(void);
static void MX_IWDG_Init(void);
static void crear_tarea(TaskFunction_t funcion, const char *nombre, uint16_t pila, UBaseType_t prioridad);
static void tarea_latido(void *argumento);

int main(void)
{
    CausaReset_t causa;

    /* Antes que nada: la causa del reset está en RCC->CSR hasta que se limpie */
    resilience_capturar_causa_reset();

    /* Trampa hardware de división entera por cero -> escala a HardFault (guarda PC y reinicia) */
    SCB->CCR |= SCB_CCR_DIV_0_TRP_Msk;

    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_USART2_UART_Init();
    MX_RTC_Init();

    log_printf("\r\nNodo de monitoreo PV (NUCLEO-L432KC + FreeRTOS). SYSCLK = %lu Hz, RTC con %s\r\n",
               HAL_RCC_GetSysClockFreq(), reloj_lse_activo ? "LSE" : "LSI (falla del LSE)");

    /* Diagnóstico del reset (necesita el dominio de respaldo accesible: tras MX_RTC_Init) */
    resilience_registrar_causa_reset();
    causa = resilience_causa_reset();
    /* Puede reiniciar el micro una única vez si el BOR no estaba en el nivel 4 */
    resilience_configurar_bor();
    resilience_configurar_pvd();

    MX_SPI1_Init();
    MX_I2C1_Init();
    MX_ADC1_Init();
    MX_USART1_UART_Init();

    /* Cola de respaldo en SRAM2: conserva los registros pendientes de un reset anterior.
     * Se borra sin leerla cuando su contenido no es fiable: tras un encendido (basura), tras el
     * reset por option bytes (ocurre en el primer arranque, justo después del encendido) y tras
     * una NMI (podría ser un error de paridad de SRAM2: leerla otra vez repetiría la NMI). */
    if (cola_iniciar((causa == CAUSA_ENCENDIDO) || (causa == CAUSA_OPTION_BYTES) || (causa == CAUSA_SW_NMI) ||
                     (causa == CAUSA_DESCONOCIDA)))
    {
        log_printf("[COLA] %u registros pendientes recuperados de SRAM2\r\n", (unsigned)cola_pendientes());
    }

    /* El IWDG empieza a contar aquí: desde ahora solo lo refresca Task_WatchdogManager */
    MX_IWDG_Init();

    /* A partir de aquí, objetos de FreeRTOS */
    log_iniciar();
    xSPIMutex = xSemaphoreCreateMutex();
    if (xSPIMutex == NULL)
    {
        Error_Handler();
    }
    network_iniciar();
    rtc_sntp_iniciar();
    sd_logger_iniciar();

    crear_tarea(Task_WatchdogManager, "Watchdog", PILA_WATCHDOG, PRIORIDAD_WATCHDOG);
    crear_tarea(vTaskSensors, "Sensores", PILA_SENSORES, PRIORIDAD_SENSORES);
    crear_tarea(vTaskModbus, "Modbus", PILA_MODBUS, PRIORIDAD_MODBUS);
    crear_tarea(vTaskInverter, "Inversor", PILA_INVERSOR, PRIORIDAD_INVERSOR);
    crear_tarea(vTaskStorage, "Almacenam", PILA_ALMACENAMIENTO, PRIORIDAD_ALMACENAMIENTO);
    crear_tarea(tarea_latido, "Latido", PILA_LATIDO, PRIORIDAD_LATIDO);

    vTaskStartScheduler();

    /* Solo se llega aquí si no hay memoria para la tarea Idle o la de temporizadores */
    Error_Handler();
}

static void crear_tarea(TaskFunction_t funcion, const char *nombre, uint16_t pila, UBaseType_t prioridad)
{
    TaskHandle_t handle = NULL;

    if (xTaskCreate(funcion, nombre, pila, NULL, prioridad, &handle) != pdPASS)
    {
        Error_Handler();
    }
    resilience_registrar_tarea(handle);
}

/* LD3 (D13): parpadeo de 1 Hz que indica que el planificador funciona, y resumen periódico */
static void tarea_latido(void *argumento)
{
    TickType_t ultimo = xTaskGetTickCount();
    uint32_t vueltas = 0U;
    Medicion_t m;
    char g[16];
    char t_mod[16];
    char t_amb[16];

    (void)argumento;

    for (;;)
    {
        resilience_pulso(TAREA_LATIDO);
        HAL_GPIO_TogglePin(LD3_GPIO_PORT, LD3_PIN);
        if ((++vueltas % VUELTAS_RESUMEN) == 0U)
        {
            float v_pv1 = 0.0f;
            float i_pv1 = 0.0f;
            float p_ac = 0.0f;
            bool inv_ok;
            char pac[16];

            sensors_ultima(&m);
            inv_ok = modbus_regs_leer_inversor(&v_pv1, &i_pv1, &p_ac);
            (void)formatear_decimal(g, sizeof(g), m.g_poa, 1U);
            (void)formatear_decimal(t_mod, sizeof(t_mod), m.t_mod, 1U);
            (void)formatear_decimal(t_amb, sizeof(t_amb), m.t_amb, 1U);
            (void)formatear_decimal(pac, sizeof(pac), p_ac, 0U);
            log_printf("[%8lu ms] G=%s W/m2 Tmod=%s C Tamb=%s C Pac=%s W | salud=%u alm=0x%04lX heap=%u/%u B pila>=%u B\r\n",
                       (unsigned long)xTaskGetTickCount(), m.g_valida ? g : "--", m.t_mod_valida ? t_mod : "--",
                       m.t_amb_valida ? t_amb : "--", inv_ok ? pac : "--", estado_salud_ok() ? 1U : 0U,
                       (unsigned long)estado_obtener(), (unsigned)xPortGetFreeHeapSize(),
                       (unsigned)resilience_heap_min_bytes(), (unsigned)resilience_pila_min_bytes());
        }
        vTaskDelayUntil(&ultimo, pdMS_TO_TICKS(PERIODO_LATIDO_MS));
    }
}

/* 80 MHz: MSI 4 MHz -> PLL (M=1, N=40, R=2). Rango 1 del regulador (máximo del STM32L432: 80 MHz).
 * Después se intenta arrancar el LSE; si arranca, el MSI se autocalibra con él (MSIPLLEN). */
static void SystemClock_Config(void)
{
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};

    if (HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1) != HAL_OK)
    {
        Error_Handler();
    }

    osc.OscillatorType = RCC_OSCILLATORTYPE_MSI;
    osc.MSIState = RCC_MSI_ON;
    osc.MSICalibrationValue = RCC_MSICALIBRATION_DEFAULT;
    osc.MSIClockRange = RCC_MSIRANGE_6;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_MSI;
    osc.PLL.PLLM = 1;
    osc.PLL.PLLN = 40;
    osc.PLL.PLLP = RCC_PLLP_DIV7;
    osc.PLL.PLLQ = RCC_PLLQ_DIV2;
    osc.PLL.PLLR = RCC_PLLR_DIV2;
    if (HAL_RCC_OscConfig(&osc) != HAL_OK)
    {
        Error_Handler();
    }

    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV1;
    clk.APB2CLKDivider = RCC_HCLK_DIV1;
    if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_4) != HAL_OK)
    {
        Error_Handler();
    }

    /* LSE: el registro BDCR está en el dominio de respaldo, protegido contra escritura.
     * LSEDRV solo puede modificarse con el LSE detenido (RM0394 §6.2.4). */
    HAL_PWR_EnableBkUpAccess();
    if (__HAL_RCC_GET_FLAG(RCC_FLAG_LSECSSD) != 0U)
    {
        HAL_RCCEx_DisableLSECSS();
    }
    if (__HAL_RCC_GET_FLAG(RCC_FLAG_LSERDY) == RESET)
    {
        __HAL_RCC_LSEDRIVE_CONFIG(RCC_LSEDRIVE_LOW);
    }

    osc = (RCC_OscInitTypeDef){0};
    osc.OscillatorType = RCC_OSCILLATORTYPE_LSE;
    osc.LSEState = RCC_LSE_ON;
    osc.PLL.PLLState = RCC_PLL_NONE;
    if (HAL_RCC_OscConfig(&osc) == HAL_OK)
    {
        reloj_lse_activo = true;
        HAL_RCCEx_EnableMSIPLLMode();
        /* LSE Clock Security System: detecta en caliente si el cristal 32.768 kHz se detiene */
        HAL_RCCEx_EnableLSECSS_IT();
        HAL_NVIC_SetPriority(RCC_IRQn, 6U, 0U);
        HAL_NVIC_EnableIRQ(RCC_IRQn);
        HAL_NVIC_SetPriority(TAMP_STAMP_IRQn, 6U, 0U);
        HAL_NVIC_EnableIRQ(TAMP_STAMP_IRQn);
    }
    else
    {
        /* Sin cristal: el RTC sigue con el LSI (~32 kHz, +-5 %); se marca la falla */
        reloj_lse_activo = false;
        estado_marcar(EST_FALLA_LSE);
        osc = (RCC_OscInitTypeDef){0};
        osc.OscillatorType = RCC_OSCILLATORTYPE_LSI;
        osc.LSIState = RCC_LSI_ON;
        osc.PLL.PLLState = RCC_PLL_NONE;
        if (HAL_RCC_OscConfig(&osc) != HAL_OK)
        {
            Error_Handler();
        }
    }
}

static void MX_GPIO_Init(void)
{
    GPIO_InitTypeDef gpio = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();

    /* Niveles iniciales: LED apagado, RS-485 en recepción (DE/RE = LOW), CS en alto
     * (dispositivos SPI no seleccionados), W5500 fuera de reset */
    HAL_GPIO_WritePin(LD3_GPIO_PORT, LD3_PIN, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(RS485_DE_PORT, RS485_DE_PIN, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(W5500_CS_PORT, W5500_CS_PIN, GPIO_PIN_SET);
    HAL_GPIO_WritePin(SD_CS_PORT, SD_CS_PIN, GPIO_PIN_SET);
    HAL_GPIO_WritePin(W5500_RST_PORT, W5500_RST_PIN, GPIO_PIN_SET);

    gpio.Pin = LD3_PIN;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(LD3_GPIO_PORT, &gpio);

    gpio.Pin = W5500_RST_PIN;
    HAL_GPIO_Init(W5500_RST_PORT, &gpio);

    gpio.Pin = RS485_DE_PIN;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(RS485_DE_PORT, &gpio);

    /* Selecciones de chip con pull-up: no se seleccionan durante el arranque */
    gpio.Pull = GPIO_PULLUP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    gpio.Pin = W5500_CS_PIN;
    HAL_GPIO_Init(W5500_CS_PORT, &gpio);
    gpio.Pin = SD_CS_PIN;
    HAL_GPIO_Init(SD_CS_PORT, &gpio);

    /* Pines GPIOA no utilizados explícitamente en modo analógico (alta impedancia, menor
     * consumo e inmunidad EMI). Incluye PA5/PA6 (puenteados a PB6/PB7 por SB18/SB16 en la
     * NUCLEO-L432KC): mantenerlos en alta impedancia protege USART1 sin cortar la placa. */
    gpio.Pin = GPIO_PIN_3 | GPIO_PIN_5 | GPIO_PIN_6 | GPIO_PIN_7 | GPIO_PIN_11 | GPIO_PIN_12;
    gpio.Mode = GPIO_MODE_ANALOG;
    gpio.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOA, &gpio);
}

static void MX_USART1_UART_Init(void)
{
    huart1.Instance = USART1;
    huart1.Init.BaudRate = SUN2000_BAUDRATE;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart1.Init.OverSampling = UART_OVERSAMPLING_16;
    huart1.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
    huart1.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
    if (HAL_UART_Init(&huart1) != HAL_OK)
    {
        Error_Handler();
    }
}

static void MX_USART2_UART_Init(void)
{
    huart2.Instance = USART2;
    huart2.Init.BaudRate = 115200;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart2.Init.OverSampling = UART_OVERSAMPLING_16;
    huart2.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
    huart2.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
    if (HAL_UART_Init(&huart2) != HAL_OK)
    {
        Error_Handler();
    }
}

/* RTC a 1 Hz: f_ck_spre = f_rtcclk / ((PREDIV_A + 1) * (PREDIV_S + 1))
 * LSE: 32768 / (128 * 256) = 1 Hz.  LSI: 32000 / (128 * 250) = 1 Hz. */
static void MX_RTC_Init(void)
{
    hrtc.Instance = RTC;
    hrtc.Init.HourFormat = RTC_HOURFORMAT_24;
    hrtc.Init.AsynchPrediv = 127;
    hrtc.Init.SynchPrediv = reloj_lse_activo ? 255U : 249U;
    hrtc.Init.OutPut = RTC_OUTPUT_DISABLE;
    hrtc.Init.OutPutRemap = RTC_OUTPUT_REMAP_NONE;
    hrtc.Init.OutPutPolarity = RTC_OUTPUT_POLARITY_HIGH;
    hrtc.Init.OutPutType = RTC_OUTPUT_TYPE_OPENDRAIN;
    if (HAL_RTC_Init(&hrtc) != HAL_OK)
    {
        Error_Handler();
    }
}

/* SPI1 maestro, modo 0 (CPOL = 0, CPHA = 0) compatible con W5500 y microSD, 8 bits, MSB primero.
 * Arranca a la velocidad lenta; spi1_bus_tomar() ajusta el divisor para cada dispositivo. */
static void MX_SPI1_Init(void)
{
    hspi1.Instance = SPI1;
    hspi1.Init.Mode = SPI_MODE_MASTER;
    hspi1.Init.Direction = SPI_DIRECTION_2LINES;
    hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
    hspi1.Init.CLKPolarity = SPI_POLARITY_LOW;
    hspi1.Init.CLKPhase = SPI_PHASE_1EDGE;
    hspi1.Init.NSS = SPI_NSS_SOFT;
    hspi1.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_256;
    hspi1.Init.FirstBit = SPI_FIRSTBIT_MSB;
    hspi1.Init.TIMode = SPI_TIMODE_DISABLE;
    hspi1.Init.CRCCalculation = SPI_CRCCALCULATION_DISABLE;
    hspi1.Init.CRCPolynomial = 7;
    hspi1.Init.CRCLength = SPI_CRC_LENGTH_DATASIZE;
    hspi1.Init.NSSPMode = SPI_NSS_PULSE_DISABLE;
    if (HAL_SPI_Init(&hspi1) != HAL_OK)
    {
        Error_Handler();
    }
}

static void MX_I2C1_Init(void)
{
    /* Si un reset dejó al ADS1115 reteniendo SDA, se libera el bus antes de inicializar */
    if (!I2C1_Bus_Recovery())
    {
        log_printf("[I2C] SDA sigue en bajo tras la recuperación del bus\r\n");
    }

    hi2c1.Instance = I2C1;
    hi2c1.Init.Timing = I2C1_TIMING_100KHZ;
    hi2c1.Init.OwnAddress1 = 0;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c1.Init.OwnAddress2 = 0;
    hi2c1.Init.OwnAddress2Masks = I2C_OA2_NOMASK;
    hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    if (HAL_I2C_Init(&hi2c1) != HAL_OK)
    {
        Error_Handler();
    }
    /* Filtro analógico contra picos de ruido en líneas largas */
    if (HAL_I2CEx_ConfigAnalogFilter(&hi2c1, I2C_ANALOGFILTER_ENABLE) != HAL_OK)
    {
        Error_Handler();
    }
    if (HAL_I2CEx_ConfigDigitalFilter(&hi2c1, 0) != HAL_OK)
    {
        Error_Handler();
    }
}

/* ADC1: 12 bits, conversión única por software, sobremuestreo x16 con desplazamiento de 4 bits
 * (promedio de 16 muestras con resultado de 12 bits). Reloj asíncrono SYSCLK / 4 = 20 MHz. */
static void MX_ADC1_Init(void)
{
    hadc1.Instance = ADC1;
    hadc1.Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV4;
    hadc1.Init.Resolution = ADC_RESOLUTION_12B;
    hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
    hadc1.Init.ScanConvMode = ADC_SCAN_DISABLE;
    hadc1.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
    hadc1.Init.LowPowerAutoWait = DISABLE;
    hadc1.Init.ContinuousConvMode = DISABLE;
    hadc1.Init.NbrOfConversion = 1;
    hadc1.Init.DiscontinuousConvMode = DISABLE;
    hadc1.Init.ExternalTrigConv = ADC_SOFTWARE_START;
    hadc1.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
    hadc1.Init.DMAContinuousRequests = DISABLE;
    hadc1.Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
    hadc1.Init.OversamplingMode = ENABLE;
    hadc1.Init.Oversampling.Ratio = ADC_OVERSAMPLING_RATIO_16;
    hadc1.Init.Oversampling.RightBitShift = ADC_RIGHTBITSHIFT_4;
    hadc1.Init.Oversampling.TriggeredMode = ADC_TRIGGEREDMODE_SINGLE_TRIGGER;
    hadc1.Init.Oversampling.OversamplingStopReset = ADC_REGOVERSAMPLING_CONTINUED_MODE;
    if (HAL_ADC_Init(&hadc1) != HAL_OK)
    {
        Error_Handler();
    }
    /* Autocalibración del offset del ADC (con el ADC deshabilitado) */
    if (HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED) != HAL_OK)
    {
        Error_Handler();
    }
}

/* IWDG con el LSI (~32 kHz): prescaler 32 -> 1 kHz, recarga 3200 -> 3.2 s.
 * Una vez arrancado no se puede detener. Se congela mientras el depurador detiene el núcleo
 * para que un punto de ruptura no reinicie la placa. */
static void MX_IWDG_Init(void)
{
#ifdef DEBUG
    /* Solo en Debug: congela el IWDG en breakpoints; en Release es imparable */
    __HAL_DBGMCU_FREEZE_IWDG();
#endif

    hiwdg.Instance = IWDG;
    hiwdg.Init.Prescaler = IWDG_PRESCALER_32;
    hiwdg.Init.Reload = IWDG_RECARGA_3S2;
    hiwdg.Init.Window = IWDG_WINDOW_DISABLE;
    if (HAL_IWDG_Init(&hiwdg) != HAL_OK)
    {
        Error_Handler();
    }
}

/* Redirige printf a USART2 con timeout finito para evitar bloqueos accidentales */
int _write(int file, char *ptr, int len)
{
    (void)file;
    (void)HAL_UART_Transmit(&huart2, (uint8_t *)ptr, (uint16_t)len, 100U);
    return len;
}

/* TIM6 desborda cada 1 ms: avanza el tick de la HAL */
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
    if (htim->Instance == TIM6)
    {
        HAL_IncTick();
    }
}

/* Los hooks de FreeRTOS (vApplicationStackOverflowHook, vApplicationMallocFailedHook) están
 * en src/resilience/resilience.c */

/* Error irrecuperable: se registra el motivo y se reinicia en lugar de colgarse (nodo sin
 * acceso físico). Si el error se repite en cada arranque, el contador de reinicios no
 * planificados lo delata por Modbus. */
void Error_Handler(void)
{
    __disable_irq();
    resilience_reiniciar(CAUSA_SW_ERROR_HANDLER);
}

#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line)
{
    (void)file;
    (void)line;
}
#endif

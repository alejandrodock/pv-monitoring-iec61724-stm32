/*
 * Capa de resiliencia y autocuración del nodo (ver resilience.h).
 *
 * Acceso a los registros de respaldo: se escriben directamente (RTC->BKPxR) y no con
 * HAL_RTCEx_BKUPWrite(), porque también se usan desde HardFault_Handler y desde los hooks de
 * FreeRTOS, donde no se puede confiar en el estado de la HAL. Requisitos: reloj de PWR y de la
 * interfaz APB del RTC, y el bit DBP (desbloqueo del dominio de respaldo).
 */
#include "resilience.h"
#include "estado_sistema.h"
#include "log.h"
#include "main.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>

#define MAGIC_CAUSA             0xC0DEU     /* parte alta de BKP0R: el dominio de respaldo sobrevivió */
#define MAGIC_MOTIVO            0x5EEDU     /* parte alta de BKP4R: motivo de reinicio software válido */

#define PERIODO_SUPERVISOR_MS   1000U

/* Plazo máximo entre dos pulsos de cada tarea. Deben cubrir el peor caso de bloqueo legítimo,
 * incluido el tiempo que una tarea de mayor prioridad puede acaparar la CPU. Las llamadas
 * bloqueantes de ioLibrary son bucles activos: un send() con el cliente caído gira hasta el
 * timeout TCP del W5500 (RTR 200 ms, RCR 3 -> 0.2 + 0.4 + 0.8 + 1.6 = 3 s) sin ceder la CPU.
 *  Sensores (prio 4): ciclo de ~0.35 s; solo la expropia el supervisor        -> 3 s
 *  Modbus (prio 3): timeout TCP (3 s) o secuencia de reinicio remoto (2.3 s)  -> 8 s
 *  Inversor (prio 2): bloque RS-485 (0.6 s) + backoff 0x06 (3 s) + 3 s sin CPU -> 12 s
 *  Almacenamiento (prio 2): SNTP (ARP 0.8 s + 2 s), montaje de una microSD que no responde
 *    (10 x CMD0 de hasta 0.5 s) y hasta 3 s sin CPU por Modbus                  -> 15 s
 *  Latido (prio 1): hasta 3 s sin CPU por Modbus y 0.8 s por el ARP del SNTP  -> 10 s */
static const uint32_t plazo_ms[TAREA_NUM_SUPERVISADAS] = {3000U, 8000U, 12000U, 15000U, 10000U};
static const char *const nombre_tarea[TAREA_NUM_SUPERVISADAS] = {"Sensores", "Modbus", "Inversor",
                                                                 "Almacenamiento", "Latido"};

/* I2C1 a 100 kHz: semiperiodo de 5 us */
#define I2C_SEMIPERIODO_US      5U
#define I2C_PULSOS_RECUPERACION 9U
#define I2C_ESPERA_STRETCH_US   1000U

#define MAX_TAREAS_REGISTRADAS  8U

volatile uint32_t g_task_alive_flags;

static uint32_t csr_al_arrancar;
static CausaReset_t causa_reset = CAUSA_DESCONOCIDA;
static volatile uint32_t segundos_activo;
static volatile bool energia_baja;
static TaskHandle_t tareas_registradas[MAX_TAREAS_REGISTRADAS];
static uint32_t num_tareas_registradas;

void resilience_hardfault_c(const uint32_t *marco) __attribute__((used, noreturn));

/* ---------------------------------------------------------------------------------------- */
/* Registros de respaldo                                                                     */
/* ---------------------------------------------------------------------------------------- */

static void bkp_habilitar_acceso(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
#if defined(RCC_APB1ENR1_RTCAPBEN)
    RCC->APB1ENR1 |= RCC_APB1ENR1_RTCAPBEN;
#endif
    (void)RCC->APB1ENR1;            /* lectura de vuelta: el reloj queda activo antes de seguir */
    PWR->CR1 |= PWR_CR1_DBP;
}

static void bkp_escribir(uint32_t indice, uint32_t valor)
{
    bkp_habilitar_acceso();
    (&RTC->BKP0R)[indice] = valor;
}

static uint32_t bkp_leer(uint32_t indice)
{
    return (&RTC->BKP0R)[indice];
}

/* ---------------------------------------------------------------------------------------- */
/* Causa del reset                                                                           */
/* ---------------------------------------------------------------------------------------- */

void resilience_capturar_causa_reset(void)
{
    csr_al_arrancar = RCC->CSR;
}

/* RCC->CSR acumula banderas: un BOR también activa PINRSTF (el pin NRST se lleva a bajo
 * internamente), por eso se evalúan en orden de especificidad */
static CausaReset_t decodificar_causa(uint32_t csr, bool respaldo_conservado, uint32_t motivo_sw)
{
    if ((csr & RCC_CSR_IWDGRSTF) != 0U)
    {
        return CAUSA_IWDG;
    }
    if ((csr & RCC_CSR_WWDGRSTF) != 0U)
    {
        return CAUSA_WWDG;
    }
    if ((csr & RCC_CSR_LPWRRSTF) != 0U)
    {
        return CAUSA_BAJO_CONSUMO;
    }
    if ((csr & RCC_CSR_FWRSTF) != 0U)
    {
        return CAUSA_FIREWALL;
    }
    if ((csr & RCC_CSR_OBLRSTF) != 0U)
    {
        return CAUSA_OPTION_BYTES;
    }
    if ((csr & RCC_CSR_SFTRSTF) != 0U)
    {
        if ((motivo_sw >> 16) == MAGIC_MOTIVO)
        {
            return (CausaReset_t)(motivo_sw & 0xFFFFU);
        }
        return CAUSA_SW_OTRO;
    }
    if ((csr & RCC_CSR_BORRSTF) != 0U)
    {
        /* En el STM32L4 el arranque en frío también es un BOR. Si los registros de respaldo
         * se conservaron, VDD solo bajó lo justo para el BOR: fue una caída de tensión. */
        return respaldo_conservado ? CAUSA_BROWNOUT : CAUSA_ENCENDIDO;
    }
    if ((csr & RCC_CSR_PINRSTF) != 0U)
    {
        return CAUSA_PIN_NRST;
    }
    return CAUSA_DESCONOCIDA;
}

static bool causa_no_planificada(CausaReset_t causa)
{
    switch (causa)
    {
    case CAUSA_IWDG:
    case CAUSA_WWDG:
    case CAUSA_BROWNOUT:
    case CAUSA_SW_HARDFAULT:
    case CAUSA_SW_DESBORDE_PILA:
    case CAUSA_SW_HEAP_AGOTADO:
    case CAUSA_SW_ERROR_HANDLER:
    case CAUSA_SW_NMI:
        return true;
    default:
        return false;
    }
}

static const char *texto_causa(CausaReset_t causa)
{
    switch (causa)
    {
    case CAUSA_ENCENDIDO:        return "encendido (POR)";
    case CAUSA_BROWNOUT:         return "caída de tensión (BOR)";
    case CAUSA_PIN_NRST:         return "pin NRST";
    case CAUSA_IWDG:             return "watchdog IWDG";
    case CAUSA_WWDG:             return "watchdog WWDG";
    case CAUSA_BAJO_CONSUMO:     return "bajo consumo";
    case CAUSA_OPTION_BYTES:     return "recarga de option bytes";
    case CAUSA_FIREWALL:         return "firewall";
    case CAUSA_SW_MODBUS:        return "orden remota Modbus (0xDEAD)";
    case CAUSA_SW_HARDFAULT:     return "HardFault";
    case CAUSA_SW_DESBORDE_PILA: return "desbordamiento de pila";
    case CAUSA_SW_HEAP_AGOTADO:  return "heap agotado";
    case CAUSA_SW_ERROR_HANDLER: return "Error_Handler";
    case CAUSA_SW_OTRO:          return "reinicio por software";
    case CAUSA_SW_NMI:           return "NMI (paridad de SRAM2 o ECC de la Flash)";
    default:                     return "desconocida";
    }
}

void resilience_registrar_causa_reset(void)
{
    bool respaldo_conservado = ((bkp_leer(BKP_CAUSA_RESET) >> 16) == MAGIC_CAUSA);
    uint32_t contador = respaldo_conservado ? bkp_leer(BKP_CONTADOR_REINICIOS) : 0U;
    char tarea[17];
    uint32_t i;

    causa_reset = decodificar_causa(csr_al_arrancar, respaldo_conservado, bkp_leer(BKP_MOTIVO_SOFTWARE));
    if (causa_no_planificada(causa_reset))
    {
        contador++;
    }

    bkp_escribir(BKP_CAUSA_RESET, ((uint32_t)MAGIC_CAUSA << 16) | (uint32_t)causa_reset);
    bkp_escribir(BKP_CONTADOR_REINICIOS, contador);
    bkp_escribir(BKP_MOTIVO_SOFTWARE, 0U);   /* consumido: no se reutiliza en el próximo reset */

    log_printf("[RES] causa del reset: %s (código %u), reinicios no planificados: %lu\r\n",
               texto_causa(causa_reset), (unsigned)causa_reset, (unsigned long)contador);

    switch (causa_reset)
    {
    case CAUSA_SW_HARDFAULT:
        log_printf("[RES] HardFault en PC=0x%08lX LR=0x%08lX CFSR=0x%08lX HFSR=0x%08lX\r\n",
                   (unsigned long)bkp_leer(BKP_FALLA_PC), (unsigned long)bkp_leer(BKP_FALLA_LR),
                   (unsigned long)bkp_leer(BKP_FALLA_CFSR), (unsigned long)bkp_leer(BKP_FALLA_HFSR));
        break;
    case CAUSA_SW_DESBORDE_PILA:
        for (i = 0U; i < 4U; i++)
        {
            uint32_t palabra = bkp_leer(BKP_TAREA_PILA + i);
            memcpy(&tarea[i * 4U], &palabra, sizeof(palabra));
        }
        tarea[16] = '\0';
        log_printf("[RES] la tarea \"%s\" desbordó su pila\r\n", tarea);
        break;
    case CAUSA_IWDG:
        log_printf("[RES] tareas sin pulso antes del reset (máscara): 0x%02lX\r\n",
                   (unsigned long)bkp_leer(BKP_TAREAS_SIN_PULSO));
        break;
    default:
        break;
    }

    __HAL_RCC_CLEAR_RESET_FLAGS();
}

CausaReset_t resilience_causa_reset(void)
{
    return causa_reset;
}

uint32_t resilience_contador_reinicios(void)
{
    return bkp_leer(BKP_CONTADOR_REINICIOS);
}

uint32_t resilience_pc_falla(void)
{
    return bkp_leer(BKP_FALLA_PC);
}

uint32_t resilience_segundos_activo(void)
{
    return segundos_activo;
}

void resilience_registrar_tarea(void *task_handle)
{
    if ((task_handle != NULL) && (num_tareas_registradas < MAX_TAREAS_REGISTRADAS))
    {
        tareas_registradas[num_tareas_registradas++] = (TaskHandle_t)task_handle;
    }
}

uint16_t resilience_pila_min_bytes(void)
{
    uint32_t min_bytes = UINT16_MAX;
    uint32_t i;

    if (num_tareas_registradas == 0U)
    {
        return 0U;
    }
    for (i = 0U; i < num_tareas_registradas; i++)
    {
        uint32_t libre = (uint32_t)uxTaskGetStackHighWaterMark(tareas_registradas[i]) * (uint32_t)sizeof(StackType_t);
        if (libre < min_bytes)
        {
            min_bytes = libre;
        }
    }
    return (min_bytes > UINT16_MAX) ? UINT16_MAX : (uint16_t)min_bytes;
}

uint16_t resilience_heap_min_bytes(void)
{
    size_t libre = xPortGetMinimumEverFreeHeapSize();

    return (libre > UINT16_MAX) ? UINT16_MAX : (uint16_t)libre;
}

void resilience_reiniciar(CausaReset_t motivo)
{
    bkp_escribir(BKP_MOTIVO_SOFTWARE, ((uint32_t)MAGIC_MOTIVO << 16) | (uint32_t)motivo);
    __DSB();
    NVIC_SystemReset();
}

/* ---------------------------------------------------------------------------------------- */
/* BOR y PVD                                                                                 */
/* ---------------------------------------------------------------------------------------- */

void resilience_configurar_bor(void)
{
    FLASH_OBProgramInitTypeDef ob = {0};
    uint32_t optr = FLASH->OPTR;
    bool bor_ok = ((optr & FLASH_OPTR_BOR_LEV) == OB_BOR_LEVEL_4);
    bool sram2_pe_ok = ((optr & FLASH_OPTR_SRAM2_PE) == OB_SRAM2_PARITY_ENABLE);
    bool sram2_rst_ok = ((optr & FLASH_OPTR_SRAM2_RST) == OB_SRAM2_RST_NOT_ERASE);

    if (bor_ok && sram2_pe_ok && sram2_rst_ok)
    {
        return;
    }
    log_printf("[RES] Option bytes (BOR=%lu, SRAM2_PE=%u, SRAM2_RST=%u): se programan BOR4 + paridad SRAM2\r\n",
               (unsigned long)((optr & FLASH_OPTR_BOR_LEV) >> FLASH_OPTR_BOR_LEV_Pos), sram2_pe_ok ? 1U : 0U,
               sram2_rst_ok ? 1U : 0U);

    if (HAL_FLASH_Unlock() != HAL_OK)
    {
        log_printf("[RES] no se pudo desbloquear la Flash\r\n");
        return;
    }
    if (HAL_FLASH_OB_Unlock() != HAL_OK)
    {
        log_printf("[RES] no se pudieron desbloquear los option bytes\r\n");
        (void)HAL_FLASH_Lock();
        return;
    }
    /* Errores previos (p. ej. OPTVERR tras grabar con el ST-LINK) bloquearían la programación */
    __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ALL_ERRORS);

    ob.OptionType = OPTIONBYTE_USER;
    ob.USERType = OB_USER_BOR_LEV | OB_USER_SRAM2_PE | OB_USER_SRAM2_RST;
    ob.USERConfig = OB_BOR_LEVEL_4 | OB_SRAM2_PARITY_ENABLE | OB_SRAM2_RST_NOT_ERASE;
    if (HAL_FLASHEx_OBProgram(&ob) == HAL_OK)
    {
        /* Aplica los option bytes: provoca un reset (causa OBL en el siguiente arranque) */
        (void)HAL_FLASH_OB_Launch();
    }
    log_printf("[RES] la programación de option bytes falló; se continúa con los actuales\r\n");
    (void)HAL_FLASH_OB_Lock();
    (void)HAL_FLASH_Lock();
}

void resilience_configurar_pvd(void)
{
    PWR_PVDTypeDef pvd = {0};

    /* PVDO = 1 cuando VDD < umbral. Flanco de subida de PVDO = VDD cae por debajo de 2.9 V;
     * flanco de bajada = VDD se recupera. */
    pvd.PVDLevel = PWR_PVDLEVEL_6;
    pvd.Mode = PWR_PVD_MODE_IT_RISING_FALLING;
    if (HAL_PWR_ConfigPVD(&pvd) != HAL_OK)
    {
        Error_Handler();
    }
    HAL_PWR_EnablePVD();

    energia_baja = (__HAL_PWR_GET_FLAG(PWR_FLAG_PVDO) != 0U);
    estado_asignar(EST_ENERGIA_BAJA, energia_baja);

    /* Prioridad 5: la más alta que aún permite usar la API ...FromISR() de FreeRTOS */
    HAL_NVIC_SetPriority(PVD_PVM_IRQn, 5, 0);
    HAL_NVIC_EnableIRQ(PVD_PVM_IRQn);
}

/* Llamada desde HAL_PWREx_PVD_PVM_IRQHandler(). Solo marca el estado: la tarea de almacenamiento
 * deja de iniciar escrituras en la microSD mientras dure. FatFs y el bus SPI no se pueden usar
 * desde una interrupción (no son reentrantes y el bus está protegido por un mutex). */
void HAL_PWR_PVDCallback(void)
{
    energia_baja = (__HAL_PWR_GET_FLAG(PWR_FLAG_PVDO) != 0U);
    estado_asignar(EST_ENERGIA_BAJA, energia_baja);
}

/* Llamada desde RCC_IRQHandler/TAMP_STAMP_IRQHandler si el cristal LSE se detiene en marcha.
 * El hardware detiene automáticamente el modo PLL del MSI; aquí se marca la falla para Zabbix. */
void HAL_RCCEx_LSECSS_Callback(void)
{
    HAL_RCCEx_DisableLSECSS();
    reloj_lse_activo = false;
    estado_marcar(EST_FALLA_LSE);
}

bool resilience_energia_baja(void)
{
    return energia_baja;
}

/* ---------------------------------------------------------------------------------------- */
/* Watchdog                                                                                  */
/* ---------------------------------------------------------------------------------------- */

void resilience_pulso(TareaSupervisada_t tarea)
{
    taskENTER_CRITICAL();
    g_task_alive_flags |= (1UL << (uint32_t)tarea);
    taskEXIT_CRITICAL();
}

/* Cada segundo recoge los pulsos y los limpia. El IWDG solo se refresca si TODAS las tareas
 * dieron señal de vida dentro de su plazo. Si alguna lo excede (bloqueo, deadlock, bucle
 * infinito), se deja de refrescar para siempre: el IWDG reinicia el micro a los 3.2 s. */
void Task_WatchdogManager(void *argumento)
{
    TickType_t ultimo_despertar = xTaskGetTickCount();
    TickType_t visto[TAREA_NUM_SUPERVISADAS];
    TickType_t ahora;
    uint32_t pulsos;
    uint32_t sin_pulso;
    bool refrescando = true;
    uint32_t i;

    (void)argumento;

    for (i = 0U; i < TAREA_NUM_SUPERVISADAS; i++)
    {
        visto[i] = ultimo_despertar;
    }

    for (;;)
    {
        vTaskDelayUntil(&ultimo_despertar, pdMS_TO_TICKS(PERIODO_SUPERVISOR_MS));
        segundos_activo++;

        taskENTER_CRITICAL();
        pulsos = g_task_alive_flags;
        g_task_alive_flags = 0U;
        taskEXIT_CRITICAL();

        ahora = xTaskGetTickCount();
        sin_pulso = 0U;
        for (i = 0U; i < TAREA_NUM_SUPERVISADAS; i++)
        {
            if ((pulsos & (1UL << i)) != 0U)
            {
                visto[i] = ahora;
            }
            else if ((ahora - visto[i]) > pdMS_TO_TICKS(plazo_ms[i]))
            {
                sin_pulso |= (1UL << i);
            }
        }

        if (!refrescando)
        {
            continue;   /* esperando el reset del IWDG */
        }
        if (sin_pulso == 0U)
        {
            if (HAL_IWDG_Refresh(&hiwdg) != HAL_OK)
            {
                log_printf("[WDG] HAL_IWDG_Refresh falló\r\n");
            }
            continue;
        }

        refrescando = false;
        bkp_escribir(BKP_TAREAS_SIN_PULSO, sin_pulso);
        for (i = 0U; i < TAREA_NUM_SUPERVISADAS; i++)
        {
            if ((sin_pulso & (1UL << i)) != 0U)
            {
                log_printf("[WDG] la tarea %s no responde: el IWDG reiniciará el nodo\r\n", nombre_tarea[i]);
            }
        }
    }
}

/* ---------------------------------------------------------------------------------------- */
/* Excepciones y hooks de FreeRTOS                                                           */
/* ---------------------------------------------------------------------------------------- */

/* Selecciona la pila activa en el momento de la falla (bit 2 de EXC_RETURN en LR:
 * 0 = MSP, 1 = PSP) y pasa el marco apilado a la parte en C */
__attribute__((naked)) void HardFault_Handler(void)
{
    __asm volatile(
        "tst   lr, #4                 \n"
        "ite   eq                     \n"
        "mrseq r0, msp                \n"
        "mrsne r0, psp                \n"
        "b     resilience_hardfault_c \n");
}

/* Marco de pila de la excepción: R0, R1, R2, R3, R12, LR, PC, xPSR */
void resilience_hardfault_c(const uint32_t *marco)
{
    bkp_escribir(BKP_FALLA_PC, marco[6]);
    bkp_escribir(BKP_FALLA_LR, marco[5]);
    bkp_escribir(BKP_FALLA_CFSR, SCB->CFSR);
    bkp_escribir(BKP_FALLA_HFSR, SCB->HFSR);
    resilience_reiniciar(CAUSA_SW_HARDFAULT);
}

void vApplicationStackOverflowHook(TaskHandle_t tarea, char *nombre)
{
    uint32_t palabras[4] = {0U, 0U, 0U, 0U};
    uint32_t i;

    (void)tarea;
    /* El nombre puede estar dañado si la pila desbordada lo pisó: se copian como mucho 16 bytes */
    for (i = 0U; (i < sizeof(palabras)) && (nombre != NULL) && (nombre[i] != '\0'); i++)
    {
        ((char *)palabras)[i] = nombre[i];
    }
    for (i = 0U; i < 4U; i++)
    {
        bkp_escribir(BKP_TAREA_PILA + i, palabras[i]);
    }
    resilience_reiniciar(CAUSA_SW_DESBORDE_PILA);
}

void vApplicationMallocFailedHook(void)
{
    resilience_reiniciar(CAUSA_SW_HEAP_AGOTADO);
}

/* ---------------------------------------------------------------------------------------- */
/* Recuperación del bus I2C1                                                                 */
/* ---------------------------------------------------------------------------------------- */

/* Retardos de microsegundos con el contador de ciclos del DWT (no depende de interrupciones).
 * El DWT pertenece al dominio de depuración: un depurador puede desactivarlo en cualquier momento.
 * Para que la espera termine siempre, el bucle tiene además un límite de iteraciones: cada
 * iteración dura al menos un ciclo, así que con el contador parado se espera algo más, nunca
 * para siempre (se ejecuta antes de arrancar el IWDG). */
static void retardo_us(uint32_t us)
{
    uint32_t inicio = DWT->CYCCNT;
    uint32_t ciclos = us * (SystemCoreClock / 1000000U);
    uint32_t iteraciones;

    for (iteraciones = 0U; iteraciones < ciclos; iteraciones++)
    {
        if ((DWT->CYCCNT - inicio) >= ciclos)
        {
            break;
        }
    }
}

/* TRCENA y CYCCNTENA se activan siempre, sin suponer su estado: los registros del DWT no se
 * reinician con un reset del sistema, y un depurador puede haber borrado TRCENA (que detiene
 * el contador) dejando CYCCNTENA a 1 */
static void dwt_iniciar(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

static bool sda_alta(void)
{
    return HAL_GPIO_ReadPin(I2C1_SDA_PORT, I2C1_SDA_PIN) == GPIO_PIN_SET;
}

/* Sube SCL y respeta el clock stretching del esclavo (SCL retenida en bajo) */
static void scl_alta(void)
{
    uint32_t espera;

    HAL_GPIO_WritePin(I2C1_SCL_PORT, I2C1_SCL_PIN, GPIO_PIN_SET);
    for (espera = 0U; espera < I2C_ESPERA_STRETCH_US; espera++)
    {
        if (HAL_GPIO_ReadPin(I2C1_SCL_PORT, I2C1_SCL_PIN) == GPIO_PIN_SET)
        {
            break;
        }
        retardo_us(1U);
    }
}

/* Si un corte deja al ADS1115 a mitad de un byte transmitiendo un '0', el esclavo mantiene
 * SDA en bajo esperando más pulsos de reloj y el maestro ve el bus ocupado para siempre.
 * Se generan 9 pulsos en SCL (el esclavo termina el byte y suelta SDA en el bit de ACK) y una
 * condición de STOP para devolver el bus al reposo. */
bool I2C1_Bus_Recovery(void)
{
    GPIO_InitTypeDef gpio = {0};
    uint32_t i;

    __HAL_RCC_GPIOA_CLK_ENABLE();
    dwt_iniciar();

    /* 1) SCL y SDA como GPIO de drenador abierto, en reposo (alto) */
    HAL_GPIO_WritePin(GPIOA, I2C1_SCL_PIN | I2C1_SDA_PIN, GPIO_PIN_SET);
    gpio.Pin = I2C1_SCL_PIN | I2C1_SDA_PIN;
    gpio.Mode = GPIO_MODE_OUTPUT_OD;
    gpio.Pull = GPIO_PULLUP;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOA, &gpio);
    retardo_us(2U * I2C_SEMIPERIODO_US);

    /* 2) Bus libre: no hay nada que hacer */
    if (sda_alta())
    {
        return true;
    }

    /* 3) 9 pulsos de reloj a ~100 kHz */
    for (i = 0U; i < I2C_PULSOS_RECUPERACION; i++)
    {
        HAL_GPIO_WritePin(I2C1_SCL_PORT, I2C1_SCL_PIN, GPIO_PIN_RESET);
        retardo_us(I2C_SEMIPERIODO_US);
        scl_alta();
        retardo_us(I2C_SEMIPERIODO_US);
    }

    /* 4) STOP: SDA sube mientras SCL está en alto */
    HAL_GPIO_WritePin(I2C1_SCL_PORT, I2C1_SCL_PIN, GPIO_PIN_RESET);
    retardo_us(I2C_SEMIPERIODO_US);
    HAL_GPIO_WritePin(I2C1_SDA_PORT, I2C1_SDA_PIN, GPIO_PIN_RESET);
    retardo_us(I2C_SEMIPERIODO_US);
    scl_alta();
    retardo_us(I2C_SEMIPERIODO_US);
    HAL_GPIO_WritePin(I2C1_SDA_PORT, I2C1_SDA_PIN, GPIO_PIN_SET);
    retardo_us(I2C_SEMIPERIODO_US);

    /* 5) La función alternativa I2C1 la configura HAL_I2C_MspInit() dentro de HAL_I2C_Init() */
    return sda_alta();
}

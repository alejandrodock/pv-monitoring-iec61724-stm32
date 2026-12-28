/*
 * Puerto de ioLibrary_Driver al STM32L432KC + FreeRTOS, y tarea de comunicaciones.
 *
 * Exclusión mutua del bus SPI1: ioLibrary envuelve cada acceso a registros o búferes del W5500
 * entre WIZCHIP_CRITICAL_ENTER() y WIZCHIP_CRITICAL_EXIT(), con la selección de chip dentro.
 * Esos dos callbacks se registran aquí como xSemaphoreTake/xSemaphoreGive de xSPIMutex, así que
 * cada transacción del W5500 es atómica frente a la microSD sin modificar la biblioteca.
 *
 * Exclusión mutua de la API de sockets (mutex_red): ioLibrary guarda el modo y el estado de envío
 * de los 8 sockets en dos máscaras de bits globales (sock_io_mode, sock_is_sending) que actualiza
 * con lectura-modificación-escritura no atómica. Como el socket Modbus (tarea Modbus) y el socket
 * SNTP (tarea de almacenamiento) se usan desde tareas distintas, una expropiación a mitad de esa
 * actualización perdería el bit del otro socket. Toda llamada a la API de sockets se hace con
 * mutex_red tomado. Orden de toma: mutex_red y después xSPIMutex (nunca al revés).
 */
#include "network.h"
#include "config.h"
#include "estado_sistema.h"
#include "log.h"
#include "main.h"
#include "modbus_server.h"
#include "resilience.h"
#include "spi1_bus.h"
#include "socket.h"
#include "wizchip_conf.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"
#include <stdbool.h>
#include <string.h>

#define W5500_VERSION_ESPERADA  0x04U
#define W5500_RESET_BAJO_MS     10U     /* pulso de reset físico (la hoja de datos pide >= 500 us) */
#define W5500_ESPERA_PLL_MS     60U     /* bloqueo del PLL interno tras el reset (< 50 ms) */
#define REINTENTO_INICIO_MS     2000U
#define FALLOS_SUPERVISION_MAX  3U      /* lecturas de VERSIONR erróneas seguidas antes del reset */

/* Estado de la tarea de red entre ciclos */
typedef struct
{
    bool chip_ok;
    bool enlace;
    bool enlace_anterior;
    uint32_t fallos_supervision;
    TickType_t ultima_supervision;
} EstadoRed_t;

static SemaphoreHandle_t mutex_red;

void network_iniciar(void)
{
    mutex_red = xSemaphoreCreateMutex();
    if (mutex_red == NULL)
    {
        Error_Handler();
    }
}

bool network_tomar(uint32_t timeout_ms)
{
    return xSemaphoreTake(mutex_red, pdMS_TO_TICKS(timeout_ms)) == pdTRUE;
}

void network_soltar(void)
{
    (void)xSemaphoreGive(mutex_red);
}

/* ---------------------------------------------------------------------------------------- */
/* Callbacks para ioLibrary                                                                  */
/* ---------------------------------------------------------------------------------------- */

/* Los callbacks de ioLibrary no pueden devolver error. Si xSPIMutex no se obtiene en 500 ms,
 * la transacción se anula: sin el bus, ni la selección de chip ni las transferencias tocan
 * los pines (spi1_bus_soy_dueno), las lecturas devuelven 0xFF y la supervisión periódica
 * (VERSIONR) decide si hay que reiniciar el W5500. */
static void w5500_entrar_critica(void)
{
    (void)spi1_bus_tomar(SPI1_DISP_W5500);
}

static void w5500_salir_critica(void)
{
    if (spi1_bus_soy_dueno())
    {
        spi1_bus_liberar();
    }
}

static void w5500_seleccionar(void)
{
    if (spi1_bus_soy_dueno())
    {
        HAL_GPIO_WritePin(W5500_CS_PORT, W5500_CS_PIN, GPIO_PIN_RESET);
    }
}

static void w5500_deseleccionar(void)
{
    HAL_GPIO_WritePin(W5500_CS_PORT, W5500_CS_PIN, GPIO_PIN_SET);
}

static uint8_t w5500_leer_byte(void)
{
    return spi1_byte(0xFFU);
}

static void w5500_escribir_byte(uint8_t dato)
{
    (void)spi1_byte(dato);
}

static void w5500_leer_rafaga(uint8_t *bufer, uint16_t longitud)
{
    (void)spi1_recibir(bufer, longitud);
}

static void w5500_escribir_rafaga(uint8_t *bufer, uint16_t longitud)
{
    (void)spi1_enviar(bufer, longitud);
}

/* ---------------------------------------------------------------------------------------- */
/* Inicialización                                                                            */
/* ---------------------------------------------------------------------------------------- */

/* MAC administrada localmente (bit 1 del primer octeto) derivada del UID de 96 bits del
 * STM32, para que cada nodo tenga una dirección distinta sin configurarla a mano */
static void generar_mac(uint8_t mac[6])
{
    uint32_t uid0 = HAL_GetUIDw0();
    uint32_t uid1 = HAL_GetUIDw1();
    uint32_t uid2 = HAL_GetUIDw2();
    uint32_t mezcla = uid0 ^ (uid1 << 7) ^ (uid1 >> 25) ^ (uid2 << 13) ^ (uid2 >> 19);

    mac[0] = 0x02U;
    mac[1] = (uint8_t)(uid2 & 0xFFU);
    mac[2] = (uint8_t)(mezcla >> 24);
    mac[3] = (uint8_t)(mezcla >> 16);
    mac[4] = (uint8_t)(mezcla >> 8);
    mac[5] = (uint8_t)(mezcla & 0xFFU);
}

static bool w5500_iniciar(void)
{
    /* 2 KB de TX y RX para cada uno de los 8 sockets (16 KB + 16 KB del W5500) */
    uint8_t tam_bufer[2][8] = {{2, 2, 2, 2, 2, 2, 2, 2}, {2, 2, 2, 2, 2, 2, 2, 2}};
    wiz_NetInfo red = {
        .ip = RED_IP,
        .sn = RED_MASCARA,
        .gw = RED_GATEWAY,
        .dns = RED_DNS,
        .dhcp = NETINFO_STATIC,
    };
    wiz_NetInfo leida;
    wiz_NetTimeout tiempos = {.retry_cnt = W5500_RCR, .time_100us = W5500_RTR_100US};
    uint8_t version;

    generar_mac(red.mac);

    /* Reset por hardware */
    w5500_deseleccionar();
    HAL_GPIO_WritePin(W5500_RST_PORT, W5500_RST_PIN, GPIO_PIN_RESET);
    vTaskDelay(pdMS_TO_TICKS(W5500_RESET_BAJO_MS));
    HAL_GPIO_WritePin(W5500_RST_PORT, W5500_RST_PIN, GPIO_PIN_SET);
    vTaskDelay(pdMS_TO_TICKS(W5500_ESPERA_PLL_MS));

    reg_wizchip_cris_cbfunc(w5500_entrar_critica, w5500_salir_critica);
    reg_wizchip_cs_cbfunc(w5500_seleccionar, w5500_deseleccionar);
    reg_wizchip_spi_cbfunc(w5500_leer_byte, w5500_escribir_byte);
    reg_wizchip_spiburst_cbfunc(w5500_leer_rafaga, w5500_escribir_rafaga);

    /* VERSIONR = 0x04 identifica al W5500: si no responde así, el SPI o el chip fallan */
    version = getVERSIONR();
    if (version != W5500_VERSION_ESPERADA)
    {
        log_printf("[RED] W5500 no responde (VERSIONR = 0x%02X)\r\n", version);
        return false;
    }
    if (wizchip_init(tam_bufer[0], tam_bufer[1]) != 0)
    {
        log_printf("[RED] wizchip_init() falló\r\n");
        return false;
    }

    wizchip_setnetinfo(&red);
    wizchip_getnetinfo(&leida);
    if ((memcmp(red.ip, leida.ip, sizeof(red.ip)) != 0) || (memcmp(red.mac, leida.mac, sizeof(red.mac)) != 0) ||
        (memcmp(red.gw, leida.gw, sizeof(red.gw)) != 0) || (memcmp(red.sn, leida.sn, sizeof(red.sn)) != 0))
    {
        log_printf("[RED] la configuración IP no se escribió correctamente\r\n");
        return false;
    }
    wizchip_settimeout(&tiempos);

    log_printf("[RED] W5500 listo: IP %u.%u.%u.%u  MAC %02X:%02X:%02X:%02X:%02X:%02X\r\n", red.ip[0], red.ip[1],
               red.ip[2], red.ip[3], red.mac[0], red.mac[1], red.mac[2], red.mac[3], red.mac[4], red.mac[5]);
    return true;
}

/* ---------------------------------------------------------------------------------------- */
/* Tarea                                                                                     */
/* ---------------------------------------------------------------------------------------- */

/* Comprueba que el chip sigue respondiendo, conserva su IP (detecta POR aislado del módulo
 * W5500 que no reinició al STM32) y lee el estado del enlace físico */
static bool supervisar(bool *enlace)
{
    static const uint8_t ip_esperada[4] = RED_IP;
    uint8_t ip_actual[4];

    if (getVERSIONR() != W5500_VERSION_ESPERADA)
    {
        return false;
    }
    getSIPR(ip_actual);
    if (memcmp(ip_actual, ip_esperada, sizeof(ip_esperada)) != 0)
    {
        return false;
    }
    *enlace = (wizphy_getphylink() == PHY_LINK_ON);
    return true;
}

/* Un ciclo de la tarea, con mutex_red tomado. Devuelve la espera hasta el siguiente ciclo en ms
 * (0 = periodo normal de PERIODO_MODBUS_MS). */
static uint32_t ciclo_red(EstadoRed_t *r)
{
    /* Autocuración: pulso de reset físico de 10 ms, reconfiguración de MAC, IP, máscara,
     * gateway y búferes, y el socket Modbus se reabre en el siguiente ciclo (socket + listen) */
    if (!r->chip_ok)
    {
        r->chip_ok = w5500_iniciar();
        if (!r->chip_ok)
        {
            estado_marcar(EST_FALLA_W5500 | EST_SIN_ENLACE);
            return REINTENTO_INICIO_MS;
        }
        estado_limpiar(EST_FALLA_W5500);
        modbus_server_cerrar();
        r->enlace = false;
        r->enlace_anterior = false;
        r->fallos_supervision = 0U;
        r->ultima_supervision = xTaskGetTickCount() - pdMS_TO_TICKS(PERIODO_SUPERVISION_MS);
    }

    if ((xTaskGetTickCount() - r->ultima_supervision) >= pdMS_TO_TICKS(PERIODO_SUPERVISION_MS))
    {
        r->ultima_supervision = xTaskGetTickCount();
        /* Un fallo aislado puede ser un plazo vencido de xSPIMutex (la microSD ocupó el bus):
         * se exigen varios seguidos antes de reiniciar el chip */
        if (!supervisar(&r->enlace))
        {
            if (++r->fallos_supervision >= FALLOS_SUPERVISION_MAX)
            {
                log_printf("[RED] el W5500 dejó de responder: reset físico y reconfiguración\r\n");
                estado_marcar(EST_FALLA_W5500 | EST_SIN_ENLACE);
                r->chip_ok = false;
            }
            return 0U;
        }
        r->fallos_supervision = 0U;
        estado_asignar(EST_SIN_ENLACE, !r->enlace);
        if (r->enlace != r->enlace_anterior)
        {
            log_printf("[RED] enlace Ethernet %s\r\n", r->enlace ? "activo" : "caído");
            if (!r->enlace)
            {
                modbus_server_cerrar();
            }
            r->enlace_anterior = r->enlace;
        }
    }

    /* El servidor pide el reset del chip si el socket queda atascado (CLOSE_WAIT persistente)
     * o el W5500 informa datos imposibles */
    if (r->enlace && !modbus_server_atender())
    {
        log_printf("[RED] socket Modbus atascado: reset físico del W5500\r\n");
        estado_marcar(EST_FALLA_W5500 | EST_SIN_ENLACE);
        r->chip_ok = false;
    }
    return 0U;
}

void vTaskModbus(void *argumento)
{
    TickType_t ultimo_despertar;
    EstadoRed_t red = {0};
    uint32_t espera_ms;

    (void)argumento;

    /* Hasta comprobar lo contrario, la red no está disponible */
    estado_marcar(EST_FALLA_W5500 | EST_SIN_ENLACE);

    ultimo_despertar = xTaskGetTickCount();
    for (;;)
    {
        resilience_pulso(TAREA_MODBUS);

        /* Si otra tarea retuviera mutex_red para siempre, ambas dejarían de dar su pulso
         * de vida y el IWDG reiniciaría el nodo */
        (void)xSemaphoreTake(mutex_red, portMAX_DELAY);
        espera_ms = ciclo_red(&red);
        network_soltar();

        if (espera_ms > 0U)
        {
            vTaskDelay(pdMS_TO_TICKS(espera_ms));
            ultimo_despertar = xTaskGetTickCount();
        }
        else
        {
            vTaskDelayUntil(&ultimo_despertar, pdMS_TO_TICKS(PERIODO_MODBUS_MS));
        }
    }
}

/*
 * Driver de microSD en modo SPI, según la especificación SD Physical Layer Simplified (cap. 7).
 *
 * Comandos: trama de 6 bytes = 01 | índice(6) | argumento(32) | CRC7(7) | 1.
 * En modo SPI el CRC solo se comprueba en CMD0 y CMD8 (valores fijos 0x95 y 0x87).
 * Respuesta R1: bit 7 = 0; bit 0 = "in idle state"; los demás bits son errores.
 *
 * Bus compartido: tras cada transacción se sube CS y se envía un byte extra de reloj para que
 * la tarjeta libere MISO antes de que el W5500 use el bus. La espera de "tarjeta ocupada" tras
 * una escritura se hace al principio de la siguiente orden, no al final, para no retener el bus.
 */
#include "sd_spi.h"
#include "main.h"
#include "spi1_bus.h"
#include "FreeRTOS.h"
#include "task.h"

#define CMD0    0U      /* GO_IDLE_STATE */
#define CMD1    1U      /* SEND_OP_COND (MMC) */
#define CMD8    8U      /* SEND_IF_COND */
#define CMD9    9U      /* SEND_CSD */
#define CMD12   12U     /* STOP_TRANSMISSION */
#define CMD16   16U     /* SET_BLOCKLEN */
#define CMD17   17U     /* READ_SINGLE_BLOCK */
#define CMD18   18U     /* READ_MULTIPLE_BLOCK */
#define CMD24   24U     /* WRITE_BLOCK */
#define CMD25   25U     /* WRITE_MULTIPLE_BLOCK */
#define CMD55   55U     /* APP_CMD */
#define CMD58   58U     /* READ_OCR */
#define ACMD    0x80U   /* marca de comando de aplicación (precedido de CMD55) */
#define ACMD23  (ACMD | 23U)  /* SET_WR_BLK_ERASE_COUNT */
#define ACMD41  (ACMD | 41U)  /* SD_SEND_OP_COND */

#define TIPO_MMC        0x01U
#define TIPO_SD1        0x02U
#define TIPO_SD2        0x04U
#define TIPO_BLOQUE     0x08U   /* direccionamiento por sector (SDHC/SDXC) */

#define TOKEN_DATOS             0xFEU   /* inicio de bloque (lectura, escritura simple y CMD18) */
#define TOKEN_DATOS_MULTIPLE    0xFCU   /* inicio de bloque en CMD25 */
#define TOKEN_FIN_MULTIPLE      0xFDU   /* fin de CMD25 */
#define RESPUESTA_DATOS_OK      0x05U

#define TAM_SECTOR              512U
#define TIMEOUT_INICIO_MS       1000U
#define TIMEOUT_TOKEN_MS        200U
#define TIMEOUT_OCUPADA_MS      500U
#define INTENTOS_CMD0           10U

static uint8_t tipo_tarjeta;
static volatile bool inicializada;
static Spi1Dispositivo_t velocidad_actual = SPI1_DISP_SD_LENTO;

/* ---------------------------------------------------------------------------------------- */
/* Bajo nivel                                                                                */
/* ---------------------------------------------------------------------------------------- */

static TickType_t ms_desde(TickType_t inicio)
{
    return (xTaskGetTickCount() - inicio) * portTICK_PERIOD_MS;
}

static bool tomar_bus(Spi1Dispositivo_t velocidad)
{
    if (!spi1_bus_tomar(velocidad))
    {
        return false;
    }
    velocidad_actual = velocidad;
    return true;
}

/* Solo se devuelve el bus si se tiene: tras un ceder_bus() fallido la tarea ya no es la dueña */
static void soltar_bus(void)
{
    if (spi1_bus_soy_dueno())
    {
        spi1_bus_liberar();
    }
}

static void deseleccionar(void)
{
    HAL_GPIO_WritePin(SD_CS_PORT, SD_CS_PIN, GPIO_PIN_SET);
    (void)spi1_byte(0xFFU);   /* un ciclo extra para que la tarjeta suelte MISO */
}

/* Esperas largas (inicialización, tarjeta ocupada): se suelta el bus durante un tick con la
 * tarjeta deseleccionada, para que el W5500 no agote el plazo de xSPIMutex. Con CS en alto la
 * tarjeta ignora el reloj y conserva su estado. Devuelve false si no se recupera el bus. */
static bool ceder_bus(void)
{
    deseleccionar();
    soltar_bus();
    vTaskDelay(1U);
    return tomar_bus(velocidad_actual);
}

/* La tarjeta mantiene MISO en 0x00 mientras está ocupada programando la Flash.
 * puede_ceder = true solo entre comandos (con la tarjeta recién seleccionada); dentro de una
 * escritura múltiple se espera sin soltar el bus. */
static bool esperar_lista(uint32_t timeout_ms, bool puede_ceder)
{
    TickType_t inicio = xTaskGetTickCount();

    do
    {
        if (!spi1_bus_soy_dueno())
        {
            return false;
        }
        if (spi1_byte(0xFFU) == 0xFFU)
        {
            return true;
        }
        if (ms_desde(inicio) > 1U)
        {
            if (!puede_ceder)
            {
                vTaskDelay(1U);   /* cede la CPU (el bus sigue tomado) */
            }
            else
            {
                if (!ceder_bus())
                {
                    return false;
                }
                HAL_GPIO_WritePin(SD_CS_PORT, SD_CS_PIN, GPIO_PIN_RESET);
                (void)spi1_byte(0xFFU);
            }
        }
    } while (ms_desde(inicio) < timeout_ms);
    return false;
}

static bool seleccionar(void)
{
    if (!spi1_bus_soy_dueno())
    {
        return false;
    }
    HAL_GPIO_WritePin(SD_CS_PORT, SD_CS_PIN, GPIO_PIN_RESET);
    (void)spi1_byte(0xFFU);
    if (esperar_lista(TIMEOUT_OCUPADA_MS, true))
    {
        return true;
    }
    deseleccionar();
    return false;
}

/* Envía un comando y devuelve la respuesta R1 (0xFF = sin respuesta / error de bus) */
static uint8_t enviar_comando(uint8_t comando, uint32_t argumento)
{
    uint8_t trama[6];
    uint8_t r1;
    uint8_t intentos;

    if ((comando & ACMD) != 0U)
    {
        comando &= (uint8_t)~ACMD;
        r1 = enviar_comando(CMD55, 0U);
        if (r1 > 1U)
        {
            return r1;
        }
    }

    /* CMD12 se envía en mitad de una lectura múltiple: no se vuelve a seleccionar */
    if (comando != CMD12)
    {
        deseleccionar();
        if (!seleccionar())
        {
            return 0xFFU;
        }
    }

    trama[0] = (uint8_t)(0x40U | comando);
    trama[1] = (uint8_t)(argumento >> 24);
    trama[2] = (uint8_t)(argumento >> 16);
    trama[3] = (uint8_t)(argumento >> 8);
    trama[4] = (uint8_t)argumento;
    trama[5] = (comando == CMD0) ? 0x95U : ((comando == CMD8) ? 0x87U : 0x01U);
    if (!spi1_enviar(trama, sizeof(trama)))
    {
        return 0xFFU;
    }
    if (comando == CMD12)
    {
        (void)spi1_byte(0xFFU);   /* byte de relleno tras CMD12 */
    }

    /* R1 llega en un máximo de 8 bytes (NCR) */
    intentos = 10U;
    do
    {
        r1 = spi1_byte(0xFFU);
    } while (((r1 & 0x80U) != 0U) && (--intentos > 0U));
    return r1;
}

static bool recibir_bloque(uint8_t *bufer, uint16_t longitud)
{
    TickType_t inicio = xTaskGetTickCount();
    uint8_t token;
    uint8_t crc[2];

    do
    {
        token = spi1_byte(0xFFU);
        if (token != 0xFFU)
        {
            break;
        }
        if (ms_desde(inicio) > 1U)
        {
            vTaskDelay(1U);
        }
    } while (ms_desde(inicio) < TIMEOUT_TOKEN_MS);

    if (token != TOKEN_DATOS)
    {
        return false;
    }
    if (!spi1_recibir(bufer, longitud))
    {
        return false;
    }
    return spi1_recibir(crc, sizeof(crc));   /* CRC16 descartado (no se habilita en SPI) */
}

static bool enviar_bloque(const uint8_t *bufer, uint8_t token)
{
    uint8_t crc[2] = {0xFFU, 0xFFU};
    uint8_t respuesta;

    if (!esperar_lista(TIMEOUT_OCUPADA_MS, false))
    {
        return false;
    }
    if (!spi1_enviar(&token, 1U))
    {
        return false;
    }
    if (token == TOKEN_FIN_MULTIPLE)
    {
        return true;   /* el token de fin no lleva datos */
    }
    if (!spi1_enviar(bufer, TAM_SECTOR) || !spi1_enviar(crc, sizeof(crc)))
    {
        return false;
    }
    respuesta = spi1_byte(0xFFU);
    return (respuesta & 0x1FU) == RESPUESTA_DATOS_OK;
}

/* ---------------------------------------------------------------------------------------- */
/* Inicialización                                                                            */
/* ---------------------------------------------------------------------------------------- */

static uint8_t detectar_tarjeta(void)
{
    uint8_t ocr[4];
    uint8_t tipo = 0U;
    uint8_t comando;
    uint8_t intentos;
    TickType_t inicio;

    for (intentos = 0U; intentos < INTENTOS_CMD0; intentos++)
    {
        if (enviar_comando(CMD0, 0U) == 1U)
        {
            break;
        }
    }
    if (intentos == INTENTOS_CMD0)
    {
        return 0U;
    }

    inicio = xTaskGetTickCount();
    if (enviar_comando(CMD8, 0x1AAU) == 1U)
    {
        /* SD v2: R7 debe devolver el patrón de comprobación y el rango 2.7-3.6 V */
        if (!spi1_recibir(ocr, sizeof(ocr)) || (ocr[2] != 0x01U) || (ocr[3] != 0xAAU))
        {
            return 0U;
        }
        /* ACMD41 con HCS = 1 hasta que la tarjeta sale del estado idle */
        while ((ms_desde(inicio) < TIMEOUT_INICIO_MS) && (enviar_comando(ACMD41, 1UL << 30) != 0U))
        {
            if (!ceder_bus())
            {
                return 0U;
            }
        }
        if ((ms_desde(inicio) >= TIMEOUT_INICIO_MS) || (enviar_comando(CMD58, 0U) != 0U))
        {
            return 0U;
        }
        if (!spi1_recibir(ocr, sizeof(ocr)))
        {
            return 0U;
        }
        /* CCS (bit 30 del OCR) = 1: SDHC/SDXC, direcciones en sectores */
        tipo = ((ocr[0] & 0x40U) != 0U) ? (TIPO_SD2 | TIPO_BLOQUE) : TIPO_SD2;
    }
    else
    {
        /* SD v1 o MMC v3 */
        if (enviar_comando(ACMD41, 0U) <= 1U)
        {
            tipo = TIPO_SD1;
            comando = ACMD41;
        }
        else
        {
            tipo = TIPO_MMC;
            comando = CMD1;
        }
        while ((ms_desde(inicio) < TIMEOUT_INICIO_MS) && (enviar_comando(comando, 0U) != 0U))
        {
            if (!ceder_bus())
            {
                return 0U;
            }
        }
        /* Las tarjetas de capacidad estándar necesitan fijar el bloque a 512 bytes */
        if ((ms_desde(inicio) >= TIMEOUT_INICIO_MS) || (enviar_comando(CMD16, TAM_SECTOR) != 0U))
        {
            tipo = 0U;
        }
    }
    return tipo;
}

bool sd_spi_iniciar(void)
{
    uint8_t relleno[10];
    uint8_t i;

    if (!tomar_bus(SPI1_DISP_SD_LENTO))
    {
        return false;
    }

    /* >= 74 ciclos de reloj con CS en alto y MOSI en alto para entrar en modo nativo listo */
    HAL_GPIO_WritePin(SD_CS_PORT, SD_CS_PIN, GPIO_PIN_SET);
    for (i = 0U; i < sizeof(relleno); i++)
    {
        relleno[i] = 0xFFU;
    }
    (void)spi1_enviar(relleno, sizeof(relleno));

    tipo_tarjeta = detectar_tarjeta();
    deseleccionar();

    inicializada = (tipo_tarjeta != 0U);
    soltar_bus();
    return inicializada;
}

bool sd_spi_lista(void)
{
    return inicializada;
}

void sd_spi_invalidar(void)
{
    inicializada = false;
}

/* ---------------------------------------------------------------------------------------- */
/* Lectura y escritura                                                                       */
/* ---------------------------------------------------------------------------------------- */

bool sd_spi_leer(uint8_t *bufer, uint32_t sector, uint32_t cantidad)
{
    bool ok = false;

    if (!inicializada || (cantidad == 0U))
    {
        return false;
    }
    if ((tipo_tarjeta & TIPO_BLOQUE) == 0U)
    {
        sector *= TAM_SECTOR;   /* SDSC: dirección en bytes */
    }
    if (!tomar_bus(SPI1_DISP_SD_RAPIDO))
    {
        return false;
    }

    if (cantidad == 1U)
    {
        ok = (enviar_comando(CMD17, sector) == 0U) && recibir_bloque(bufer, TAM_SECTOR);
    }
    else if (enviar_comando(CMD18, sector) == 0U)
    {
        do
        {
            if (!recibir_bloque(bufer, TAM_SECTOR))
            {
                break;
            }
            bufer += TAM_SECTOR;
        } while (--cantidad > 0U);
        (void)enviar_comando(CMD12, 0U);
        ok = (cantidad == 0U);
    }
    deseleccionar();
    soltar_bus();

    if (!ok)
    {
        inicializada = false;
    }
    return ok;
}

bool sd_spi_escribir(const uint8_t *bufer, uint32_t sector, uint32_t cantidad)
{
    bool ok = false;

    if (!inicializada || (cantidad == 0U))
    {
        return false;
    }
    if ((tipo_tarjeta & TIPO_BLOQUE) == 0U)
    {
        sector *= TAM_SECTOR;
    }
    if (!tomar_bus(SPI1_DISP_SD_RAPIDO))
    {
        return false;
    }

    if (cantidad == 1U)
    {
        ok = (enviar_comando(CMD24, sector) == 0U) && enviar_bloque(bufer, TOKEN_DATOS);
    }
    else
    {
        /* Pre-borrado de los bloques (solo SD): acelera la escritura múltiple */
        if ((tipo_tarjeta & (TIPO_SD1 | TIPO_SD2)) != 0U)
        {
            (void)enviar_comando(ACMD23, cantidad);
        }
        if (enviar_comando(CMD25, sector) == 0U)
        {
            do
            {
                if (!enviar_bloque(bufer, TOKEN_DATOS_MULTIPLE))
                {
                    break;
                }
                bufer += TAM_SECTOR;
            } while (--cantidad > 0U);
            ok = enviar_bloque(NULL, TOKEN_FIN_MULTIPLE) && (cantidad == 0U);
        }
    }
    deseleccionar();
    soltar_bus();

    if (!ok)
    {
        inicializada = false;
    }
    return ok;
}

bool sd_spi_sincronizar(void)
{
    bool ok;

    if (!inicializada)
    {
        return false;
    }
    if (!tomar_bus(SPI1_DISP_SD_RAPIDO))
    {
        return false;
    }
    ok = seleccionar();   /* seleccionar() ya espera a que la tarjeta quede libre */
    deseleccionar();
    soltar_bus();
    return ok;
}

bool sd_spi_num_sectores(uint32_t *sectores)
{
    uint8_t csd[16];
    bool ok;

    if (!inicializada)
    {
        return false;
    }
    if (!tomar_bus(SPI1_DISP_SD_RAPIDO))
    {
        return false;
    }
    ok = (enviar_comando(CMD9, 0U) == 0U) && recibir_bloque(csd, sizeof(csd));
    deseleccionar();
    soltar_bus();
    if (!ok)
    {
        return false;
    }

    if ((csd[0] >> 6) == 1U)
    {
        /* CSD v2.0 (SDHC/SDXC): capacidad = (C_SIZE + 1) * 512 KB */
        uint32_t c_size = (uint32_t)csd[9] | ((uint32_t)csd[8] << 8) | ((uint32_t)(csd[7] & 0x3FU) << 16);
        *sectores = (c_size + 1U) << 10;
    }
    else
    {
        /* CSD v1.0 (SDSC/MMC): capacidad = (C_SIZE + 1) * 2^(C_SIZE_MULT + 2) * 2^READ_BL_LEN */
        uint32_t read_bl_len = csd[5] & 0x0FU;
        uint32_t c_size_mult = (uint32_t)((csd[10] & 0x80U) >> 7) | ((uint32_t)(csd[9] & 0x03U) << 1);
        uint32_t c_size = (uint32_t)(csd[8] >> 6) | ((uint32_t)csd[7] << 2) | ((uint32_t)(csd[6] & 0x03U) << 10);

        /* Bloques de menos de 512 bytes no existen en una tarjeta válida: CSD corrupto */
        if ((read_bl_len + c_size_mult + 2U) < 9U)
        {
            return false;
        }
        *sectores = (c_size + 1U) << (read_bl_len + c_size_mult + 2U - 9U);
    }
    return true;
}

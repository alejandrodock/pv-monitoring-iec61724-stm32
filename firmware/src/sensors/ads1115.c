/*
 * Driver del ADS1115. Solo lo usa la tarea de sensores, por eso no necesita mutex de bus.
 * La espera de conversión se hace con vTaskDelay (no bloquea a las demás tareas) y después
 * se sondea el bit OS hasta que el conversor vuelve a reposo.
 */
#include "ads1115.h"
#include "resilience.h"
#include "FreeRTOS.h"
#include "task.h"

#define ADS1115_REG_CONVERSION  0x00U
#define ADS1115_REG_CONFIG      0x01U

#define ADS1115_OS_INICIAR      (1U << 15)
#define ADS1115_MODO_UNICO      (1U << 8)
#define ADS1115_COMP_DESHAB     0x0003U

/* Valor del registro de configuración tras el reset (hoja de datos, tabla 8) */
#define ADS1115_CONFIG_RESET    0x8583U

#define ADS1115_TIMEOUT_I2C_MS  10U
#define ADS1115_SONDEOS_MAX     10U

static I2C_HandleTypeDef *bus;
static uint16_t direccion_hal;          /* dirección de 7 bits desplazada (formato HAL) */

/* Tiempo de conversión en ms para cada DR, con un 10 % de margen por la tolerancia
 * del oscilador interno del ADS1115, redondeado hacia arriba */
static const uint8_t tiempo_conversion_ms[8] = {138U, 69U, 35U, 18U, 9U, 5U, 3U, 2U};

/* Fondo de escala de cada PGA en voltios */
static const float fondo_escala_v[6] = {6.144f, 4.096f, 2.048f, 1.024f, 0.512f, 0.256f};

static Ads1115Resultado_t escribir_registro(uint8_t registro, uint16_t valor)
{
    /* El ADS1115 recibe los registros de 16 bits con el byte más significativo primero */
    uint8_t datos[2] = {(uint8_t)(valor >> 8), (uint8_t)(valor & 0xFFU)};

    if (HAL_I2C_Mem_Write(bus, direccion_hal, registro, I2C_MEMADD_SIZE_8BIT, datos, 2U,
                          ADS1115_TIMEOUT_I2C_MS) != HAL_OK)
    {
        return ADS1115_ERROR_I2C;
    }
    return ADS1115_OK;
}

static Ads1115Resultado_t leer_registro(uint8_t registro, uint16_t *valor)
{
    uint8_t datos[2];

    if (HAL_I2C_Mem_Read(bus, direccion_hal, registro, I2C_MEMADD_SIZE_8BIT, datos, 2U,
                         ADS1115_TIMEOUT_I2C_MS) != HAL_OK)
    {
        return ADS1115_ERROR_I2C;
    }
    *valor = (uint16_t)(((uint16_t)datos[0] << 8) | datos[1]);
    return ADS1115_OK;
}

Ads1115Resultado_t ads1115_iniciar(I2C_HandleTypeDef *hi2c, uint8_t direccion)
{
    uint16_t config;

    bus = hi2c;
    direccion_hal = (uint16_t)(direccion << 1);

    if (HAL_I2C_IsDeviceReady(bus, direccion_hal, 3U, ADS1115_TIMEOUT_I2C_MS) != HAL_OK)
    {
        return ADS1115_ERROR_I2C;
    }
    /* Deja el conversor en su configuración por defecto. Se escribe con OS = 0 para no lanzar
     * una conversión (en escritura, OS = 1 inicia una conversión única). */
    if (escribir_registro(ADS1115_REG_CONFIG, ADS1115_CONFIG_RESET & ~ADS1115_OS_INICIAR) != ADS1115_OK)
    {
        return ADS1115_ERROR_I2C;
    }
    if (leer_registro(ADS1115_REG_CONFIG, &config) != ADS1115_OK)
    {
        return ADS1115_ERROR_I2C;
    }
    /* Comprobación de identidad: el registro debe leerse tal como se escribió
     * (OS se ignora: en lectura indica si hay una conversión en curso) */
    if ((config & ~ADS1115_OS_INICIAR) != (ADS1115_CONFIG_RESET & ~ADS1115_OS_INICIAR))
    {
        return ADS1115_ERROR_I2C;
    }
    return ADS1115_OK;
}

Ads1115Resultado_t ads1115_leer(Ads1115Mux_t mux, Ads1115Pga_t pga, Ads1115Dr_t dr, int16_t *crudo)
{
    uint16_t config = (uint16_t)(ADS1115_OS_INICIAR | ((uint16_t)mux << 12) | ((uint16_t)pga << 9) |
                                 ADS1115_MODO_UNICO | ((uint16_t)dr << 5) | ADS1115_COMP_DESHAB);
    uint16_t estado;
    uint16_t resultado;
    uint32_t sondeos;

    if (bus == NULL)
    {
        return ADS1115_ERROR_I2C;
    }
    if (escribir_registro(ADS1115_REG_CONFIG, config) != ADS1115_OK)
    {
        return ADS1115_ERROR_I2C;
    }

    /* Libera la CPU mientras el ADS1115 convierte */
    vTaskDelay(pdMS_TO_TICKS(tiempo_conversion_ms[dr]));

    /* OS = 1 al leer: conversión terminada */
    for (sondeos = 0U; sondeos < ADS1115_SONDEOS_MAX; sondeos++)
    {
        if (leer_registro(ADS1115_REG_CONFIG, &estado) != ADS1115_OK)
        {
            return ADS1115_ERROR_I2C;
        }
        if ((estado & ADS1115_OS_INICIAR) != 0U)
        {
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(1U));
    }
    if (sondeos == ADS1115_SONDEOS_MAX)
    {
        return ADS1115_ERROR_TIMEOUT;
    }

    if (leer_registro(ADS1115_REG_CONVERSION, &resultado) != ADS1115_OK)
    {
        return ADS1115_ERROR_I2C;
    }
    *crudo = (int16_t)resultado;
    return ADS1115_OK;
}

float ads1115_a_voltios(int16_t crudo, Ads1115Pga_t pga)
{
    return ((float)crudo * fondo_escala_v[pga]) / 32768.0f;
}

bool ads1115_saturado(int16_t crudo)
{
    return (crudo == INT16_MAX) || (crudo == INT16_MIN);
}

void ads1115_recuperar_bus(void)
{
    if (bus == NULL)
    {
        return;
    }
    /* DeInit/Init pasa por HAL_I2C_MspDeInit/MspInit: libera los pines y reinicia el periférico.
     * Entre ambos, con los pines como GPIO, se desbloquea SDA si el ADS1115 la retiene. */
    (void)HAL_I2C_DeInit(bus);
    (void)I2C1_Bus_Recovery();
    if (HAL_I2C_Init(bus) != HAL_OK)
    {
        return;
    }
    (void)HAL_I2CEx_ConfigAnalogFilter(bus, I2C_ANALOGFILTER_ENABLE);
}

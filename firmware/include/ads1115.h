/*
 * Driver del ADC delta-sigma ADS1115 (16 bits, I2C) en modo de conversión única.
 * Registro de configuración (0x01):
 *   OS[15]       escribir 1 inicia una conversión; al leer, 1 = conversor en reposo
 *   MUX[14:12]   par de entradas
 *   PGA[11:9]    fondo de escala
 *   MODE[8]      1 = conversión única (single-shot)
 *   DR[7:5]      velocidad de muestreo
 *   COMP_QUE[1:0] 11 = comparador deshabilitado (pin ALERT en alta impedancia)
 */
#ifndef ADS1115_H
#define ADS1115_H

#include <stdbool.h>
#include <stdint.h>
#include "main.h"

#define ADS1115_DIRECCION       0x48U   /* ADDR a GND */

/* Peso del LSB con PGA +/-0.256 V: 0.256 V / 2^15 = 7.8125 uV */
#define ADS1115_LSB_UV_PGA_0V256    7.8125f

typedef enum
{
    ADS1115_MUX_AIN0_AIN1 = 0x0,        /* diferencial A0 - A1 */
    ADS1115_MUX_AIN0_AIN3 = 0x1,
    ADS1115_MUX_AIN1_AIN3 = 0x2,
    ADS1115_MUX_AIN2_AIN3 = 0x3,
    ADS1115_MUX_AIN0_GND  = 0x4,        /* single-ended */
    ADS1115_MUX_AIN1_GND  = 0x5,
    ADS1115_MUX_AIN2_GND  = 0x6,
    ADS1115_MUX_AIN3_GND  = 0x7
} Ads1115Mux_t;

typedef enum
{
    ADS1115_PGA_6V144 = 0x0,            /* 187.5 uV/LSB */
    ADS1115_PGA_4V096 = 0x1,            /* 125 uV/LSB */
    ADS1115_PGA_2V048 = 0x2,            /* 62.5 uV/LSB */
    ADS1115_PGA_1V024 = 0x3,            /* 31.25 uV/LSB */
    ADS1115_PGA_0V512 = 0x4,            /* 15.625 uV/LSB */
    ADS1115_PGA_0V256 = 0x5             /* 7.8125 uV/LSB */
} Ads1115Pga_t;

typedef enum
{
    ADS1115_DR_8SPS   = 0x0,
    ADS1115_DR_16SPS  = 0x1,
    ADS1115_DR_32SPS  = 0x2,
    ADS1115_DR_64SPS  = 0x3,
    ADS1115_DR_128SPS = 0x4,
    ADS1115_DR_250SPS = 0x5,
    ADS1115_DR_475SPS = 0x6,
    ADS1115_DR_860SPS = 0x7
} Ads1115Dr_t;

typedef enum
{
    ADS1115_OK = 0,
    ADS1115_ERROR_I2C,                  /* NACK, error de bus o timeout de la HAL */
    ADS1115_ERROR_TIMEOUT               /* la conversión no terminó a tiempo */
} Ads1115Resultado_t;

/* Comprueba que el ADS1115 responde y deja el bus listo */
Ads1115Resultado_t ads1115_iniciar(I2C_HandleTypeDef *hi2c, uint8_t direccion);

/* Lanza una conversión única, espera con vTaskDelay y devuelve el código crudo (complemento a 2) */
Ads1115Resultado_t ads1115_leer(Ads1115Mux_t mux, Ads1115Pga_t pga, Ads1115Dr_t dr, int16_t *crudo);

/* Convierte el código crudo a voltios según el fondo de escala */
float ads1115_a_voltios(int16_t crudo, Ads1115Pga_t pga);

/* true si el código está en el tope de la escala (entrada saturada) */
bool ads1115_saturado(int16_t crudo);

/* Reinicia el periférico I2C tras un error de bus */
void ads1115_recuperar_bus(void);

#endif /* ADS1115_H */

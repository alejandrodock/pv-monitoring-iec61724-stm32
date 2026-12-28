#ifndef MAIN_H
#define MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32l4xx_hal.h"
#include <stdbool.h>

/* LED verde LD3 de la NUCLEO-L432KC (pin D13) */
#define LD3_PIN         GPIO_PIN_3
#define LD3_GPIO_PORT   GPIOB

/* USART2 conectado al ST-LINK como puerto COM virtual (VCP) */
#define VCP_TX_PIN      GPIO_PIN_2
#define VCP_TX_PORT     GPIOA
#define VCP_RX_PIN      GPIO_PIN_15
#define VCP_RX_PORT     GPIOA

/* SPI1 compartido entre W5500 y microSD (AF5).
 * No se usan PA5/PA6: en la placa están puenteados a PB7/PB6 (SB16/SB18). */
#define SPI1_SCK_PIN    GPIO_PIN_1      /* A1  */
#define SPI1_SCK_PORT   GPIOA
#define SPI1_MISO_PIN   GPIO_PIN_4      /* D12 */
#define SPI1_MISO_PORT  GPIOB
#define SPI1_MOSI_PIN   GPIO_PIN_5      /* D11 */
#define SPI1_MOSI_PORT  GPIOB

/* W5500: selección de chip y reset */
#define W5500_CS_PIN    GPIO_PIN_4      /* A3 */
#define W5500_CS_PORT   GPIOA
#define W5500_RST_PIN   GPIO_PIN_1      /* D6 */
#define W5500_RST_PORT  GPIOB

/* microSD: selección de chip */
#define SD_CS_PIN       GPIO_PIN_0      /* D3 */
#define SD_CS_PORT      GPIOB

/* I2C1 -> ADS1115 (AF4) */
#define I2C1_SCL_PIN    GPIO_PIN_9      /* D1 */
#define I2C1_SCL_PORT   GPIOA
#define I2C1_SDA_PIN    GPIO_PIN_10     /* D0 */
#define I2C1_SDA_PORT   GPIOA

/* Entrada analógica auxiliar / UV: ADC1_IN5 */
#define UV_ADC_PIN      GPIO_PIN_0      /* A0 */
#define UV_ADC_PORT     GPIOA

/* USART1 -> Transceptor RS-485 MAX3485 (Huawei SUN2000, Modbus RTU, AF7) */
#define RS485_TX_PIN    GPIO_PIN_6      /* D5 */
#define RS485_TX_PORT   GPIOB
#define RS485_RX_PIN    GPIO_PIN_7      /* D4 */
#define RS485_RX_PORT   GPIOB
#define RS485_DE_PIN    GPIO_PIN_8      /* D9: DE y /RE unidos (HIGH = TX, LOW = RX) */
#define RS485_DE_PORT   GPIOA

extern UART_HandleTypeDef huart1;
extern UART_HandleTypeDef huart2;
extern SPI_HandleTypeDef hspi1;
extern I2C_HandleTypeDef hi2c1;
extern ADC_HandleTypeDef hadc1;
extern RTC_HandleTypeDef hrtc;
extern IWDG_HandleTypeDef hiwdg;

/* true si el RTC funciona con el cristal LSE; false si usa el LSI de respaldo */
extern bool reloj_lse_activo;

void Error_Handler(void);

#ifdef __cplusplus
}
#endif

#endif /* MAIN_H */

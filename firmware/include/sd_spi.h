/*
 * Driver de tarjeta microSD en modo SPI (SDSC v1, SDSC v2, SDHC/SDXC y MMC v3), sectores de 512 bytes.
 * Cada función toma xSPIMutex durante toda su transacción con la tarjeta.
 */
#ifndef SD_SPI_H
#define SD_SPI_H

#include <stdbool.h>
#include <stdint.h>

/* Inicializa la tarjeta: 80 ciclos de reloj con CS en alto, CMD0, CMD8, ACMD41, CMD58 */
bool sd_spi_iniciar(void);

bool sd_spi_lista(void);

/* Marca la tarjeta como no inicializada (tras un error o si se retira) */
void sd_spi_invalidar(void);

bool sd_spi_leer(uint8_t *bufer, uint32_t sector, uint32_t cantidad);
bool sd_spi_escribir(const uint8_t *bufer, uint32_t sector, uint32_t cantidad);

/* Espera a que la tarjeta termine la programación interna pendiente */
bool sd_spi_sincronizar(void);

/* Número de sectores de 512 bytes leído del registro CSD */
bool sd_spi_num_sectores(uint32_t *sectores);

#endif /* SD_SPI_H */

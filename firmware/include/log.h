/*
 * Consola de depuración por USART2 (VCP del ST-LINK) segura entre tareas,
 * y formateo de números con decimales sin printf de coma flotante.
 */
#ifndef LOG_H
#define LOG_H

#include <stddef.h>
#include <stdint.h>

/* Crea el mutex de la consola. Llamar una vez antes de crear las tareas. */
void log_iniciar(void);

/* printf con exclusión mutua; antes de arrancar el planificador escribe directamente */
void log_printf(const char *formato, ...) __attribute__((format(printf, 1, 2)));

/* Escribe "valor" con "decimales" cifras decimales (redondeo al más cercano).
 * Devuelve el número de caracteres escritos (sin el '\0') o 0 si no cabe. */
size_t formatear_decimal(char *destino, size_t tamano, float valor, uint8_t decimales);

#endif /* LOG_H */

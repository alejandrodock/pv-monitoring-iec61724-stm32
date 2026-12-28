/*
 * Red Ethernet con el W5500 (pila TCP/IP por hardware) sobre SPI1.
 * La tarea vTaskModbus inicializa el chip, supervisa el enlace PHY y atiende el servidor
 * Modbus TCP. El estado de la red se publica con estado_red_lista() (estado_sistema.h).
 */
#ifndef NETWORK_H
#define NETWORK_H

#include <stdbool.h>
#include <stdint.h>

/* Crea el mutex de la API de sockets. Llamar una vez antes de crear las tareas. */
void network_iniciar(void);

/* Exclusión mutua de la API de sockets de ioLibrary entre tareas. Cualquier tarea distinta de
 * vTaskModbus que use sockets (el cliente SNTP) debe envolver cada llamada entre ambas. */
bool network_tomar(uint32_t timeout_ms);
void network_soltar(void);

void vTaskModbus(void *argumento);

#endif /* NETWORK_H */

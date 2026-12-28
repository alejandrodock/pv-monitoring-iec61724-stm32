/*
 * Cola circular en SRAM2 (ver cola_sram2.h).
 *
 * Consistencia ante un reset en cualquier instante: el índice de lectura y la cantidad se
 * guardan juntos en una sola palabra de 32 bits (escritura atómica en Cortex-M4). Para insertar
 * se escribe primero el registro y después se publica la nueva cantidad; un reset entre ambos
 * pasos simplemente pierde ese registro.
 */
#include "cola_sram2.h"
#include <stddef.h>
#include <string.h>

#define COLA_MAGIC          0x51A2C02BUL
#define COLA_TAM_SRAM2      (16U * 1024U)
#define COLA_TAM_CABECERA   16U
#define COLA_CAPACIDAD      ((COLA_TAM_SRAM2 - COLA_TAM_CABECERA) / sizeof(RegistroCola_t))

typedef struct
{
    uint32_t magic;
    volatile uint32_t posicion;     /* bits 31..16 = índice de lectura, bits 15..0 = cantidad */
    volatile uint32_t perdidos;
    uint32_t reservado;
} CabeceraCola_t;

typedef struct
{
    CabeceraCola_t cabecera;
    RegistroCola_t registros[COLA_CAPACIDAD];
} ColaSram2_t;

_Static_assert(sizeof(CabeceraCola_t) == COLA_TAM_CABECERA, "cabecera de la cola de 16 bytes");
_Static_assert(sizeof(ColaSram2_t) <= COLA_TAM_SRAM2, "la cola debe caber en los 16 KB de SRAM2");

static ColaSram2_t cola __attribute__((section(".sram2")));

/* ---------------------------------------------------------------------------------------- */

static uint16_t indice_lectura(uint32_t posicion)
{
    return (uint16_t)(posicion >> 16);
}

static uint16_t cantidad(uint32_t posicion)
{
    return (uint16_t)(posicion & 0xFFFFU);
}

static uint32_t posicion_de(uint32_t lectura, uint32_t n)
{
    return (lectura << 16) | n;
}

/* Suma de comprobación de 8 bits (con semilla, para que un registro todo a cero no sea válido) */
static uint8_t suma_comprobacion(const RegistroCola_t *registro)
{
    const uint8_t *p = (const uint8_t *)registro;
    uint8_t suma = 0xA5U;
    size_t i;

    for (i = 0U; i < offsetof(RegistroCola_t, suma); i++)
    {
        suma = (uint8_t)((uint8_t)(suma << 1) | (uint8_t)(suma >> 7));   /* rotación */
        suma ^= p[i];
    }
    return suma;
}

static void reiniciar_cola(void)
{
    cola.cabecera.posicion = 0U;
    cola.cabecera.perdidos = 0U;
    cola.cabecera.reservado = 0U;
    cola.cabecera.magic = COLA_MAGIC;
}

bool cola_iniciar(bool arranque_en_frio)
{
    uint32_t posicion;

    if (arranque_en_frio)
    {
        /* Tras un encendido, option bytes o NMI la SRAM2 puede contener basura o errores de paridad:
         * se borran los 16 KB completos en palabras de 32 bits para inicializar todos los bits de
         * paridad hardware (OB_SRAM2_PARITY_ENABLE) antes de cualquier lectura. */
        volatile uint32_t *sram2 = (volatile uint32_t *)0x10000000UL;
        uint32_t i;

        for (i = 0U; i < (COLA_TAM_SRAM2 / sizeof(uint32_t)); i++)
        {
            sram2[i] = 0U;
        }
        reiniciar_cola();
        return false;
    }

    posicion = cola.cabecera.posicion;
    if ((cola.cabecera.magic != COLA_MAGIC) || (indice_lectura(posicion) >= COLA_CAPACIDAD) ||
        (cantidad(posicion) > COLA_CAPACIDAD))
    {
        reiniciar_cola();
        return false;
    }
    return cantidad(posicion) > 0U;
}

void cola_insertar(RegistroCola_t *registro)
{
    uint32_t posicion = cola.cabecera.posicion;
    uint32_t lectura = indice_lectura(posicion);
    uint32_t n = cantidad(posicion);

    registro->suma = suma_comprobacion(registro);

    if (n >= COLA_CAPACIDAD)
    {
        /* Llena: se descarta el más antiguo antes de reutilizar su hueco */
        lectura = (lectura + 1U) % COLA_CAPACIDAD;
        n = COLA_CAPACIDAD - 1U;
        cola.cabecera.posicion = posicion_de(lectura, n);
        cola.cabecera.perdidos = cola.cabecera.perdidos + 1U;
    }

    cola.registros[(lectura + n) % COLA_CAPACIDAD] = *registro;
    cola.cabecera.posicion = posicion_de(lectura, n + 1U);   /* publicación atómica */
}

ColaLectura_t cola_leer(uint16_t k, RegistroCola_t *registro)
{
    uint32_t posicion = cola.cabecera.posicion;

    if (k >= cantidad(posicion))
    {
        return COLA_FUERA_DE_RANGO;
    }
    *registro = cola.registros[(indice_lectura(posicion) + k) % COLA_CAPACIDAD];
    if (registro->suma != suma_comprobacion(registro))
    {
        return COLA_CORRUPTO;
    }
    return COLA_OK;
}

void cola_descartar(uint16_t n)
{
    uint32_t posicion = cola.cabecera.posicion;
    uint32_t pendientes = cantidad(posicion);

    if (n > pendientes)
    {
        n = (uint16_t)pendientes;
    }
    cola.cabecera.posicion =
        posicion_de((indice_lectura(posicion) + n) % COLA_CAPACIDAD, pendientes - n);
}

uint16_t cola_pendientes(void)
{
    return cantidad(cola.cabecera.posicion);
}

uint32_t cola_perdidos(void)
{
    return cola.cabecera.perdidos;
}

/* bits 31..26 año - 2000, 25..22 mes, 21..17 día, 16..12 hora, 11..6 minuto, 5..0 segundo */
uint32_t cola_empaquetar_fecha(const FechaHora_t *fecha)
{
    return ((uint32_t)(fecha->anio - 2000U) << 26) | ((uint32_t)fecha->mes << 22) | ((uint32_t)fecha->dia << 17) |
           ((uint32_t)fecha->hora << 12) | ((uint32_t)fecha->minuto << 6) | (uint32_t)fecha->segundo;
}

void cola_desempaquetar_fecha(uint32_t empaquetada, FechaHora_t *fecha)
{
    fecha->anio = (uint16_t)(2000U + ((empaquetada >> 26) & 0x3FU));
    fecha->mes = (uint8_t)((empaquetada >> 22) & 0x0FU);
    fecha->dia = (uint8_t)((empaquetada >> 17) & 0x1FU);
    fecha->hora = (uint8_t)((empaquetada >> 12) & 0x1FU);
    fecha->minuto = (uint8_t)((empaquetada >> 6) & 0x3FU);
    fecha->segundo = (uint8_t)(empaquetada & 0x3FU);
}

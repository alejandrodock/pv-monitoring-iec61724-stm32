/*
 * Mapa de bits de fallas del sistema.
 * Se usa <stdatomic.h>: en Cortex-M4 las operaciones de 32 bits son lock-free (LDREX/STREX),
 * así que no hace falta sección crítica de FreeRTOS y funciona antes del planificador.
 */
#include "estado_sistema.h"
#include <stdatomic.h>

/* Al arrancar, el inversor no tiene fuente de datos (no hay maestro Modbus RTU todavía)
 * y el RTC no se ha sincronizado con SNTP. */
static atomic_uint_fast32_t estado = EST_INVERSOR_NO_DISP | EST_RTC_NO_SINCRONIZADO;

void estado_marcar(uint32_t bits)
{
    atomic_fetch_or(&estado, bits);
}

void estado_limpiar(uint32_t bits)
{
    atomic_fetch_and(&estado, ~bits);
}

void estado_asignar(uint32_t bits, bool activo)
{
    if (activo)
    {
        estado_marcar(bits);
    }
    else
    {
        estado_limpiar(bits);
    }
}

uint32_t estado_obtener(void)
{
    return (uint32_t)atomic_load(&estado);
}

/* health_status = 1 solo si I2C (ADS1115), SPI (microSD) y W5500 funcionan */
bool estado_salud_ok(void)
{
    return (estado_obtener() & EST_MASCARA_SALUD) == 0U;
}

/* La red se puede usar si el W5500 responde y el PHY tiene enlace */
bool estado_red_lista(void)
{
    return (estado_obtener() & (EST_FALLA_W5500 | EST_SIN_ENLACE)) == 0U;
}

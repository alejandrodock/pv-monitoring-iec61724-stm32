/*
 * Capa de acceso a disco de FatFs (diskio) sobre el driver sd_spi.
 * Una sola unidad física (0) = la microSD. La exclusión del bus SPI1 la hace sd_spi.
 */
#include "ff.h"
#include "diskio.h"
#include "rtc_sntp.h"
#include "sd_spi.h"

#define UNIDAD_SD   0U

DSTATUS disk_status(BYTE pdrv)
{
    if (pdrv != UNIDAD_SD)
    {
        return STA_NOINIT;
    }
    return sd_spi_lista() ? 0U : STA_NOINIT;
}

DSTATUS disk_initialize(BYTE pdrv)
{
    if (pdrv != UNIDAD_SD)
    {
        return STA_NOINIT;
    }
    return sd_spi_iniciar() ? 0U : STA_NOINIT;
}

DRESULT disk_read(BYTE pdrv, BYTE *buff, LBA_t sector, UINT count)
{
    if ((pdrv != UNIDAD_SD) || (count == 0U))
    {
        return RES_PARERR;
    }
    if (!sd_spi_lista())
    {
        return RES_NOTRDY;
    }
    return sd_spi_leer(buff, (uint32_t)sector, count) ? RES_OK : RES_ERROR;
}

#if FF_FS_READONLY == 0
DRESULT disk_write(BYTE pdrv, const BYTE *buff, LBA_t sector, UINT count)
{
    if ((pdrv != UNIDAD_SD) || (count == 0U))
    {
        return RES_PARERR;
    }
    if (!sd_spi_lista())
    {
        return RES_NOTRDY;
    }
    return sd_spi_escribir(buff, (uint32_t)sector, count) ? RES_OK : RES_ERROR;
}
#endif

DRESULT disk_ioctl(BYTE pdrv, BYTE cmd, void *buff)
{
    if (pdrv != UNIDAD_SD)
    {
        return RES_PARERR;
    }
    if (!sd_spi_lista())
    {
        return RES_NOTRDY;
    }

    switch (cmd)
    {
    case CTRL_SYNC:
        return sd_spi_sincronizar() ? RES_OK : RES_ERROR;

    case GET_SECTOR_COUNT:
    {
        uint32_t sectores;

        if (!sd_spi_num_sectores(&sectores))
        {
            return RES_ERROR;
        }
        *(LBA_t *)buff = sectores;
        return RES_OK;
    }

    case GET_SECTOR_SIZE:
        *(WORD *)buff = 512U;
        return RES_OK;

    case GET_BLOCK_SIZE:
        *(DWORD *)buff = 1U;   /* tamaño de bloque de borrado desconocido */
        return RES_OK;

    default:
        return RES_PARERR;
    }
}

/* Marca de tiempo de los archivos FAT a partir del RTC:
 * bits 31-25 año desde 1980, 24-21 mes, 20-16 día, 15-11 hora, 10-5 minuto, 4-0 segundos/2 */
DWORD get_fattime(void)
{
    FechaHora_t f;

    if (!rtc_obtener(&f) || (f.anio < 1980U))
    {
        return ((DWORD)(2026U - 1980U) << 25) | ((DWORD)1U << 21) | ((DWORD)1U << 16);
    }
    return ((DWORD)(f.anio - 1980U) << 25) | ((DWORD)f.mes << 21) | ((DWORD)f.dia << 16) |
           ((DWORD)f.hora << 11) | ((DWORD)f.minuto << 5) | ((DWORD)f.segundo >> 1);
}

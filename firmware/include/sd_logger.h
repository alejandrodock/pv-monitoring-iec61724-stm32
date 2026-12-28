/*
 * Registro de telemetría en la microSD (FatFs, rotación diaria PVYYMMDD.CSV / respaldo DATA_LOG.CSV) y sincronización del RTC.
 *
 * Cada PERIODO_REGISTRO_S la tarea vTaskStorage escribe una línea con el promedio del intervalo:
 *   YYYY-MM-DD HH:MM:SS,G_POA,T_mod,T_amb,V_PV1,I_PV1,P_AC
 * (W/m2, °C, °C, V, A, W). El registro es continuo, con y sin red: cubre en particular los
 * periodos sin enlace Ethernet o sin tráfico en el socket Modbus.
 * Un campo vacío indica que no hubo ninguna muestra válida en el intervalo (o que la variable
 * no tiene fuente, como las del inversor mientras no exista el maestro Modbus RTU).
 */
#ifndef SD_LOGGER_H
#define SD_LOGGER_H

/* Crea el mutex del registrador. Llamar antes de crear las tareas. */
void sd_logger_iniciar(void);

void vTaskStorage(void *argumento);

/* Espera a que termine la escritura en curso y bloquea el registrador para siempre.
 * Se usa justo antes de NVIC_SystemReset() para no cortar una escritura de la FAT. */
void sd_logger_bloquear_para_reinicio(void);

#endif /* SD_LOGGER_H */

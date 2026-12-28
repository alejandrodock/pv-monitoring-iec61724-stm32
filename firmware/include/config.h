/*
 * Parámetros de configuración del nodo: red, calibración de sensores, periodos y escalas Modbus.
 * Todo lo que se ajusta en campo o al cambiar de sensor está aquí, en un solo sitio.
 */
#ifndef CONFIG_H
#define CONFIG_H

#include <stdint.h>

/* ------------------------------------------------------------------ */
/* Red (W5500, IP estática)                                            */
/* ------------------------------------------------------------------ */
#define RED_IP              {192, 168, 0, 50}
#define RED_MASCARA         {255, 255, 255, 0}
#define RED_GATEWAY         {192, 168, 0, 1}
#define RED_DNS             {192, 168, 0, 1}

/* Sockets del W5500 (0..7): 3 sockets TCP concurrentes para Modbus 502 + 1 socket UDP para SNTP */
#define SOCK_MODBUS_INICIO  0U
#define MODBUS_NUM_SOCKETS  3U      /* sockets 0, 1 y 2 en paralelo (Zabbix + modbus-writer + debug) */
#define SOCK_MODBUS         SOCK_MODBUS_INICIO
#define SOCK_SNTP           3U

#define MODBUS_TCP_PUERTO   502U

/* Temporizador de keep-alive TCP del W5500 en unidades de 5 s (2 -> 10 s).
 * Cierra solo las conexiones "medio abiertas" de clientes que desaparecieron. */
#define MODBUS_KEEPALIVE_5S 2U

/* Reintentos de la capa TCP/ARP del W5500: RTR en unidades de 100 us, RCR = número de reintentos */
#define W5500_RTR_100US     2000U   /* 200 ms */
#define W5500_RCR           3U

/* ------------------------------------------------------------------ */
/* Tiempo: SNTP y zona horaria                                         */
/* ------------------------------------------------------------------ */
#define SNTP_SERVIDOR_IP        {192, 168, 0, 1}
#define SNTP_PUERTO_SERVIDOR    123U
#define SNTP_PUERTO_LOCAL       50123U
#define SNTP_TIMEOUT_MS         2000U
#define SNTP_PERIODO_S          3600U       /* resincronización cada hora */
#define ZONA_HORARIA_S          (-4L * 3600L) /* Bolivia (BOT) = UTC-4, sin horario de verano */

/* ------------------------------------------------------------------ */
/* Periodos de las tareas                                              */
/* ------------------------------------------------------------------ */
#define PERIODO_SENSORES_MS     1000U   /* muestreo (IEC 61724-1: <= 3 s para irradiancia) */
#define PERIODO_REGISTRO_S      60U     /* intervalo de registro en la microSD (promedio de 1 min) */
#define PERIODO_MODBUS_MS       10U     /* sondeo de la máquina de estados del socket */
#define PERIODO_SUPERVISION_MS  1000U   /* comprobación de enlace PHY y del chip W5500 */

/* ------------------------------------------------------------------ */
/* Piranómetro Kipp & Zonen SP Lite2 (ADS1115 diferencial A0-A1)       */
/* ------------------------------------------------------------------ */
/* Sensibilidad de la etiqueta de calibración del sensor instalado, en uV/(W/m2) */
#define PIRANOMETRO_SENSIBILIDAD_UV_WM2   65.3f
/* Conexión: AIN1 = (+), AIN0 = (-). El ADS1115 solo mide AIN0 - AIN1, así que la lectura
 * se invierte en software (-1). Si se recablea con AIN0 = (+), poner 1. */
#define PIRANOMETRO_POLARIDAD             (-1)
/* Rango plausible de irradiancia; fuera de él la muestra se marca inválida (sensor o cableado) */
#define IRRADIANCIA_MIN_WM2               (-20.0f)
#define IRRADIANCIA_MAX_WM2               2000.0f
/* Filtro de cero nocturno: por debajo de este valor la irradiancia se fuerza a 0 W/m2 */
#define IRRADIANCIA_UMBRAL_NOCHE_WM2      5.0f

/* ------------------------------------------------------------------ */
/* PT100 con transmisor lineal GTP-SG (ADS1115 A2 = T_mod, A3 = T_amb)*/
/*                                                                    */
/*   PT100 ---[ Transmisor GTP-SG ]---> V_out (0..V_MAX) ---> AINx    */
/*                                                                    */
/*   T (°C) = GTP_SG_TEMP_MIN_C +                                     */
/*            ((V - GTP_SG_VMIN_V) / (GTP_SG_VMAX_V - GTP_SG_VMIN_V)) */
/*            * GTP_SG_TEMP_SPAN_C                                    */
/*                                                                    */
/* Nota eléctrica: el transmisor instalado Greisinger GTP-SG (Opción FM)
 * entrega Ausgangssignal = 0..4,0 V para -50..+150 °C (3 hilos: +Uv/S+/-Uv).
 * Como el ADS1115 se alimenta a VDD = 3,3 V (máx. absoluto 3,6 V en AINx),
 * la placa carrier v3.0 intercala un divisor SMD 1206 1 % de 3,3 kΩ / 10 kΩ
 * (ganancia 10 / 13,3 = 0,751880), mapeando 0..4,0 V -> 0..3,0075 V en AINx
 * (incluso ante saturación por sonda abierta a 4,6 V queda en 3,46 V < 3,6 V). */
#define GTP_SG_VMIN_V               0.0f      /* Tensión en AINx a -50 °C (0,00 V en GTP-SG) */
#define GTP_SG_VMAX_V               3.0075f   /* Tensión en AINx a +150 °C (4,00 V * 10k / 13.3k) */
#define GTP_SG_TEMP_MIN_C           (-50.0f)  /* Límite inferior del transmisor GTP-SG (°C) */
#define GTP_SG_TEMP_SPAN_C          200.0f    /* Span del transmisor (-50..+150 °C = 200 °C) */
#define GTP_SG_V_MIN_VALIDO_V       (-0.05f)  /* Margen de ruido cerca de 0 V antes de fallo */
#define GTP_SG_V_MAX_VALIDO_V       3.25f     /* >3,25 V (>4,32 V en GTP-SG) indica sonda PT100 abierta */

/* Rango plausible: fuera de él la sonda/transmisor se marca en falla. */
#define PT100_T_MIN_VALIDA_C        (-50.0f)
#define PT100_T_MAX_VALIDA_C        150.0f

/* ------------------------------------------------------------------ */
/* Inversor Huawei SUN2000-(2KTL-6KTL)-L1 (RS-485 / Modbus RTU)       */
/* USART1: PB6 (TX), PB7 (RX), PA8 (DE/RE en MAX3485)                 */
/* ------------------------------------------------------------------ */
#define SUN2000_BAUDRATE            9600U     /* 9600 bps, 8N1 (por defecto en SUN2000-L1) */
#define SUN2000_SLAVE_ID            1U        /* Dirección Modbus RTU del inversor */
#define SUN2000_PERIODO_BLOQUE_MS   2000U     /* Pausa entre bloques (4 bloques = ciclo cada 8 s) */
#define SUN2000_TX_TIMEOUT_MS       50U       /* Timeout transmisión trama de 8 bytes */
#define SUN2000_RX_TIMEOUT_MS       600U      /* Timeout espera respuesta del inversor */
#define SUN2000_RTO_BITS            60U       /* Receiver Timeout hardware USART1 (~6.25 ms > t3.5 = 38 bits) */
#define SUN2000_BACKOFF_BUSY_MS     3000U     /* Espera adicional ante excepción 0x06 (Busy) */
#define SUN2000_FALLOS_NO_DISP      3U        /* Rondas fallidas consecutivas -> EST_INVERSOR_NO_DISP */

/* ------------------------------------------------------------------ */
/* Entrada radiométrica auxiliar / UV (ADC1 interno, PA0)              */
/* UV = (V - UV_V_OFFSET) * UV_INDICE_POR_V                            */
/* ------------------------------------------------------------------ */
#define UV_V_OFFSET         0.0f
#define UV_INDICE_POR_V     10.0f
#define UV_MAX_INDICE       30.0f

/* ------------------------------------------------------------------ */
/* Arreglo fotovoltaico y Performance Ratio (IEC 61724-1)             */
/* ------------------------------------------------------------------ */
#define PV_POTENCIA_NOMINAL_W   1940.0f     /* P0: 1.94 kWp (4 x 485 Wp monofacial) */
#define PV_COEF_TEMP_POTENCIA   (-0.0035f)  /* gamma, 1/°C */
#define PV_T_REFERENCIA_C       25.0f       /* STC */
#define PV_G_REFERENCIA_WM2     1000.0f     /* STC */

/* ------------------------------------------------------------------ */
/* Escalas de los registros Modbus (valor_registro = magnitud * escala) */
/* ------------------------------------------------------------------ */
/* La especificación pide x100 para la irradiancia y x10000 para el UV, pero no caben en
 * 16 bits: 1000 W/m2 * 100 = 100000 > 65535 (con x100 el registro se satura a 655.35 W/m2)
 * y UV 20 * 10000 = 200000 > 65535 (se satura en UV 6.55).
 * Se usan escalas que cubren todo el rango físico sin desbordar; x10 cumple la resolución
 * <= 1 W/m2 de la IEC 61724-1. */
#define REG_ESCALA_IRRADIANCIA  10.0f   /* 0.1 W/m2 por cuenta, hasta 6553.4 W/m2 */
/* Temperaturas: 0.01 °C por cuenta. Se envían como int16 (complemento a 2, -327.67..327.67 °C):
 * un uint16 no puede representar las temperaturas bajo cero del altiplano. */
#define REG_ESCALA_TEMPERATURA  100.0f
#define REG_ESCALA_UV           100.0f  /* hasta 655.34 */

/* Valores centinela para "dato no válido" */
#define REG_INVALIDO_U16        0xFFFFU
#define REG_INVALIDO_I16        0x8000U

/* Unit ID aceptados por el servidor Modbus TCP */
#define MODBUS_UNIT_ID          1U
#define MODBUS_UNIT_ID_ANY      255U

/* Registro de control y clave de reinicio remoto (dirección PDU, FC06) */
#define MODBUS_REG_CONTROL      0x0064U
#define MODBUS_CLAVE_RESET      0xDEADU
#define MODBUS_RETARDO_RESET_MS 300U

/* ------------------------------------------------------------------ */
/* Pantalla local OLED I2C 0.96" 128x64 Amarillo-Azul (SSD1306)        */
/* ------------------------------------------------------------------ */
#define OLED_I2C_DIRECCION      0x3CU   /* Dirección I2C 7 bits (LCD-020: VCC-GND-SCL-SDA) */
#define OLED_PERIODO_S          2U      /* Refresco de pantalla cada 2 s desde vTaskSensors */

/* ------------------------------------------------------------------ */
/* microSD (rotación diaria en formato 8.3: PVYYMMDD.CSV)              */
/* ------------------------------------------------------------------ */
#define SD_PREFIJO_LOG          "PV"
#define SD_ARCHIVO_LOG          "DATA_LOG.CSV"   /* respaldo si el RTC aún no tiene fecha válida */

#endif /* CONFIG_H */

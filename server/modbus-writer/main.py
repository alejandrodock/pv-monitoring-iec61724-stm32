import inspect
import logging
import os
from typing import Optional

from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pymodbus.client import ModbusTcpClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_KEY = os.getenv("MODBUS_WRITER_API_KEY", "")
DEFAULT_NODE_IP = os.getenv("PV_NODE_IP", "192.168.0.50")
DEFAULT_NODE_PORT = int(os.getenv("PV_NODE_PORT", "502"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("MODBUS_WRITER_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if origin.strip()
]

# Dirección PDU 0x0064 (decimal 100) y clave 0xDEAD definidas en firmware/include/config.h
MODBUS_REG_CONTROL = 0x0064
MODBUS_CLAVE_RESET = 0xDEAD
MODBUS_UNIT_ID = 1

app = FastAPI(title="Modbus Writer Microservice — Nodo PV UMSA", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
)


class ResetRequest(BaseModel):
    device_ip: Optional[str] = DEFAULT_NODE_IP
    port: Optional[int] = DEFAULT_NODE_PORT
    unit_id: Optional[int] = MODBUS_UNIT_ID
    key: Optional[str] = None


def _write_single_register(client: ModbusTcpClient, address: int, value: int, unit_id: int):
    """Compatibilidad con pymodbus 3.5..3.9 (slave=) y 3.10+ (device_id=)."""
    params = inspect.signature(client.write_register).parameters
    if "device_id" in params:
        return client.write_register(address=address, value=value, device_id=unit_id)
    if "slave" in params:
        return client.write_register(address=address, value=value, slave=unit_id)
    return client.write_register(address=address, value=value)


@app.get("/health")
def health():
    return {"status": "ok", "service": "modbus-writer", "target": f"{DEFAULT_NODE_IP}:{DEFAULT_NODE_PORT}"}


@app.post("/api/v1/node/reset")
def reset_node(req: ResetRequest, x_api_key: Optional[str] = Header(default=None)):
    provided_key = x_api_key or req.key
    if API_KEY and provided_key != API_KEY:
        logger.warning("Intento de reinicio remoto rechazado: clave inválida o ausente (FCAPS-S)")
        return JSONResponse(
            status_code=401,
            content={"status": "error", "message": "No autorizado: clave de autenticación inválida"},
        )

    device_ip = req.device_ip or DEFAULT_NODE_IP
    port = req.port or DEFAULT_NODE_PORT
    unit_id = req.unit_id if req.unit_id is not None else MODBUS_UNIT_ID

    client = ModbusTcpClient(device_ip, port=port, timeout=3.0)
    try:
        logger.info("Conectando a Modbus TCP %s:%s (Unit ID %s)", device_ip, port, unit_id)
        if not client.connect():
            logger.error("No se pudo conectar al nodo STM32 en %s:%s", device_ip, port)
            return JSONResponse(
                status_code=504,
                content={"status": "error", "message": "No se pudo conectar con el nodo STM32L432KC"},
            )

        logger.info(
            "Enviando FC06 reg=0x%04X val=0x%04X unit_id=%d",
            MODBUS_REG_CONTROL,
            MODBUS_CLAVE_RESET,
            unit_id,
        )
        response = _write_single_register(client, MODBUS_REG_CONTROL, MODBUS_CLAVE_RESET, unit_id)

        if response.isError():
            logger.error("Respuesta de error Modbus: %s", response)
            return JSONResponse(
                status_code=500,
                content={"status": "error", "message": f"Error Modbus al escribir registro de control: {response}"},
            )

        logger.info("Orden de reinicio remoto (0xDEAD) aceptada por el nodo")
        return {
            "status": "success",
            "message": "Comando de reinicio remoto (0xDEAD) enviado exitosamente",
            "target": f"{device_ip}:{port}",
            "unit_id": unit_id,
        }
    except Exception:
        logger.exception("Excepción inesperada durante la comunicación Modbus TCP")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": "Excepción interna durante comunicación Modbus"},
        )
    finally:
        client.close()

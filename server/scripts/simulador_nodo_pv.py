#!/usr/bin/env python3
"""
Simulador Modbus TCP (FC03 + FC06) del nodo embebido NUCLEO-L432KC + Huawei SUN2000-L1
Mapa exacto de 52 Holding Registers (PDU 0..51) + registro de reinicio remoto FC06 (0x0064 = 0xDEAD).

Permite probar Zabbix, Grafana y Modbus-Writer en vivo sin hardware conectado.
Uso:
  python3 simulador_nodo_pv.py --host 0.0.0.0 --port 502 --daytime-demo
  python3 simulador_nodo_pv.py --host 0.0.0.0 --port 1502 --real-clock
"""
import argparse
import asyncio
import math
import random
import struct
import time

P0_W = 1940.0
GAMMA = -0.0035
REG_INVALIDO_U16 = 0xFFFF
REG_INVALIDO_I16 = 0x8000


def to_u16(val: float, scale: float, valid: bool = True) -> int:
    if not valid:
        return REG_INVALIDO_U16
    x = int(round(val * scale))
    return max(0, min(65534, x))


def to_i16(val: float, scale: float, valid: bool = True) -> int:
    if not valid:
        return REG_INVALIDO_I16
    x = int(round(val * scale))
    x = max(-32767, min(32767, x))
    return x & 0xFFFF


class SimuladorNodoPV:
    def __init__(self, daytime_demo: bool = True):
        self.daytime_demo = daytime_demo
        self.start_ts = time.time()
        self.last_energy_ts = self.start_ts
        self.e_today_kwh = 4.82 if daytime_demo else 0.0
        self.e_total_kwh = 1428.50
        self.unplanned_reboots = 0
        self.reset_cause = 1  # 1 = Power-On Reset
        self.rs485_errors = 0
        self.cloud_phase = 0.0

    def remote_reset(self):
        print("[SIM] Orden FC06 0x0064 = 0xDEAD recibida -> simulando reinicio software del STM32")
        self.start_ts = time.time()
        self.reset_cause = 2  # Software reset remoto

    def build_registers(self) -> list[int]:
        now = time.time()
        dt_h = max(0.0, (now - self.last_energy_ts) / 3600.0)
        self.last_energy_ts = now
        elapsed = now - self.start_ts

        if self.daytime_demo:
            # Curva solar realista de mediodía en el Altiplano (La Paz 3600 msnm) con paso suave de nubes
            cloud = 0.88 + 0.12 * math.sin(elapsed / 95.0) - (0.22 if math.sin(elapsed / 210.0) > 0.85 else 0.0)
            g_poa = max(0.0, 960.0 * cloud + random.uniform(-12.0, 12.0))
            t_amb = 16.8 + 1.2 * math.sin(elapsed / 300.0) + random.uniform(-0.15, 0.15)
        else:
            # Reloj local (Bolivia UTC-4 si TZ=America/La_Paz)
            lt = time.localtime(now)
            hour = lt.tm_hour + lt.tm_min / 60.0
            if 6.2 <= hour <= 18.2:
                elev = math.sin(math.pi * (hour - 6.2) / 12.0)
                g_poa = max(0.0, 1080.0 * (elev ** 1.15) + random.uniform(-15.0, 15.0))
            else:
                g_poa = 0.0
            t_amb = 11.0 + 7.5 * math.sin(math.pi * max(0.0, min(12.0, hour - 7.0)) / 12.0)

        t_mod = t_amb + (g_poa / 800.0) * 26.5 + random.uniform(-0.2, 0.2)
        uv_idx = max(0.0, (g_poa / 100.0) * 1.15)

        # Modelo eléctrico realista Huawei SUN2000-2KTL-L1 con 4 x 485 Wp (1.94 kWp)
        temp_factor = 1.0 + GAMMA * (t_mod - 25.0)
        if g_poa >= 50.0:
            p_dc = P0_W * (g_poa / 1000.0) * temp_factor * 0.905  # pérdidas ópticas/cableado/soiling
            eta_inv = 0.968 - 0.008 * abs(0.5 - p_dc / P0_W)
            p_ac = max(0.0, p_dc * eta_inv)
            v_pv1 = 162.0 - 0.35 * (t_mod - 25.0) + random.uniform(-0.6, 0.6)
            i_pv1 = p_dc / max(1.0, v_pv1)
            v_ac = 228.5 + random.uniform(-1.5, 1.5)
            pf = 0.994 + random.uniform(-0.004, 0.004)
            i_ac = p_ac / max(1.0, v_ac * pf)
            inv_status = 0x0200  # On-grid normal
            pr_valid = True
            pr = (p_ac / (P0_W * (g_poa / 1000.0))) * 100.0
            pr25 = (p_ac / (P0_W * temp_factor * (g_poa / 1000.0))) * 100.0
        else:
            p_dc = 0.0
            p_ac = 0.0
            v_pv1 = 0.0
            i_pv1 = 0.0
            v_ac = 229.0 + random.uniform(-1.0, 1.0)
            pf = 1.000
            i_ac = 0.0
            inv_status = 0x0000  # Standby nocturno
            pr_valid = False
            pr = 0.0
            pr25 = 0.0

        grid_freq = 50.00 + random.uniform(-0.04, 0.04)
        t_inv = t_amb + 12.0 + (p_ac / P0_W) * 14.0

        self.e_today_kwh += (p_ac / 1000.0) * dt_h
        self.e_total_kwh += (p_ac / 1000.0) * dt_h
        e_tot_x100 = int(round(self.e_total_kwh * 100.0))
        uptime_min = int(elapsed // 60)

        regs = [0] * 52
        regs[0] = to_u16(g_poa, 10.0)
        regs[1] = to_i16(t_mod, 100.0)
        regs[2] = to_i16(t_amb, 100.0)
        regs[3] = to_u16(uv_idx, 100.0)
        regs[4] = 1  # Health OK
        regs[5] = to_i16(v_pv1, 10.0)
        regs[6] = to_i16(i_pv1, 100.0)
        regs[7] = to_i16(p_ac, 1.0)
        regs[8] = to_u16(self.e_today_kwh, 100.0)
        regs[9] = to_u16(grid_freq, 100.0)
        regs[10] = to_i16(t_inv, 10.0)
        regs[11] = inv_status
        regs[12] = 0  # system_alarms
        regs[13] = to_i16(0.0, 10.0)   # V_PV2 sin string conectado
        regs[14] = to_i16(0.0, 100.0)  # I_PV2
        regs[15] = to_i16(p_dc, 1.0)
        regs[16] = to_u16(v_ac, 10.0)
        regs[17] = to_i16(i_ac, 100.0)
        regs[18] = 0  # Alarm 1 Huawei
        regs[19] = 0  # Alarm 2 Huawei
        regs[20] = self.reset_cause
        regs[21] = self.unplanned_reboots
        regs[22] = 0  # HardFault PC Hi
        regs[23] = 0  # HardFault PC Lo
        regs[24] = 0  # SRAM2 pending
        regs[25] = 0  # SRAM2 lost
        regs[26] = 0  # SPI1 errors
        regs[27] = (uptime_min >> 16) & 0xFFFF
        regs[28] = uptime_min & 0xFFFF
        regs[29] = (e_tot_x100 >> 16) & 0xFFFF
        regs[30] = e_tot_x100 & 0xFFFF
        regs[31] = 348   # Pila mínima libre FreeRTOS (bytes)
        regs[32] = 5240  # Heap mínimo libre FreeRTOS (bytes)
        regs[33] = self.rs485_errors
        # Extensión IEC 61724-1:2021 Clase B (PDU 34..43)
        regs[34] = to_i16(pf, 1000.0)
        regs[35] = to_u16(g_poa, 10.0)
        regs[36] = to_i16(t_mod, 100.0)
        regs[37] = to_i16(t_amb, 100.0)
        regs[38] = to_i16(p_ac, 1.0)
        regs[39] = to_u16(v_ac, 10.0)
        regs[40] = to_i16(i_ac, 100.0)
        regs[41] = to_u16(pr, 100.0, pr_valid)
        regs[42] = to_u16(pr25, 100.0, pr_valid)
        regs[43] = to_u16(100.0, 100.0)  # 100.00 % completitud de muestras
        return regs


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, sim: SimuladorNodoPV):
    peer = writer.get_extra_info("peername")
    try:
        while True:
            mbap = await reader.readexactly(7)
            tx_id, proto_id, length, unit_id = struct.unpack(">HHHB", mbap)
            if proto_id != 0 or length < 2 or length > 250:
                break
            pdu = await reader.readexactly(length - 1)
            fc = pdu[0]

            if fc == 0x03 and len(pdu) == 5:
                addr, qty = struct.unpack(">HH", pdu[1:5])
                regs = sim.build_registers()
                if addr + qty <= len(regs) and qty > 0:
                    slice_regs = regs[addr : addr + qty]
                    payload = bytes([0x03, qty * 2]) + struct.pack(f">{qty}H", *slice_regs)
                else:
                    payload = bytes([0x83, 0x02])  # Illegal Data Address
            elif fc == 0x06 and len(pdu) == 5:
                addr, val = struct.unpack(">HH", pdu[1:5])
                if addr == 0x0064 and val == 0xDEAD:
                    sim.remote_reset()
                    payload = pdu
                else:
                    payload = bytes([0x86, 0x02])
            else:
                payload = bytes([fc | 0x80, 0x01])  # Illegal Function

            resp = struct.pack(">HHHB", tx_id, 0, len(payload) + 1, unit_id) + payload
            writer.write(resp)
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def main():
    parser = argparse.ArgumentParser(description="Simulador Modbus TCP NUCLEO-L432KC (IEC 61724-1 Clase B)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=502)
    parser.add_argument("--daytime-demo", action="store_true", help="Simula mediodía solar continuo para pruebas")
    parser.add_argument("--real-clock", action="store_true", help="Sigue el reloj real local")
    args = parser.parse_args()

    demo = args.daytime_demo or (not args.real_clock)
    sim = SimuladorNodoPV(daytime_demo=demo)
    server = await asyncio.start_server(lambda r, w: handle_client(r, w, sim), args.host, args.port)
    print(f"[SIM] Simulador Modbus TCP NUCLEO-L432KC activo en {args.host}:{args.port} (daytime_demo={demo})")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())

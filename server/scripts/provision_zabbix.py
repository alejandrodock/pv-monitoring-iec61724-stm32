#!/usr/bin/env python3
"""
Auto-aprovisionamiento de Zabbix 6.4 vía JSON-RPC API (sin dependencias externas).
1. Espera a que Zabbix Web (:8080) responda.
2. Importa server/zabbix/templates/template_nodo_pv_stm32.yaml.
3. Crea el Host Group "Planta Fotovoltaica UMSA".
4. Crea o actualiza el Host "Nodo_Fotovoltaico_STM32" (exacto al usado en Grafana),
   enlazado al template y apuntando a pv-simulator (modo sim) o 192.168.0.50 (modo prod).
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request


class ZabbixAPI:
    def __init__(self, url: str):
        self.url = url
        self.auth_token = None
        self._id = 0

    def call(self, method: str, params: dict):
        self._id += 1
        payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": self._id}
        headers = {"Content-Type": "application/json-rpc"}
        if self.auth_token and method not in ("apiinfo.version", "user.login"):
            headers["Authorization"] = f"Bearer {self.auth_token}"
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        if "error" in body:
            raise RuntimeError(f"Zabbix API error en {method}: {body['error']}")
        return body["result"]

    def wait_ready(self, timeout_s: int = 120):
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                ver = self.call("apiinfo.version", {})
                print(f"[ZBX] Zabbix API lista (versión {ver})")
                return
            except Exception:
                time.sleep(3)
        raise TimeoutError(f"Zabbix API no respondió en {self.url} tras {timeout_s} s")

    def login(self, user: str, password: str):
        self.auth_token = self.call("user.login", {"username": user, "password": password})
        print(f"[ZBX] Autenticado como {user}")


def main():
    parser = argparse.ArgumentParser(description="Auto-aprovisionamiento Zabbix UMSA PV")
    parser.add_argument("--url", default="http://localhost:8080/api_jsonrpc.php")
    parser.add_argument("--user", default="Admin")
    parser.add_argument("--password", default="zabbix")
    parser.add_argument("--mode", choices=["sim", "prod"], default="sim")
    parser.add_argument("--node-ip", default=None, help="Sobrescribe IP del nodo Modbus TCP")
    parser.add_argument(
        "--template",
        default=str(pathlib.Path(__file__).resolve().parents[1] / "zabbix" / "templates" / "template_nodo_pv_stm32.yaml"),
    )
    args = parser.parse_args()

    node_ip = args.node_ip or ("pv-simulator" if args.mode == "sim" else "192.168.0.50")
    api = ZabbixAPI(args.url)
    api.wait_ready(timeout_s=150)
    api.login(args.user, args.password)

    # 1. Importar template YAML
    yaml_text = pathlib.Path(args.template).read_text(encoding="utf-8")
    api.call(
        "configuration.import",
        {
            "format": "yaml",
            "source": yaml_text,
            "rules": {
                "template_groups": {"createMissing": True, "updateExisting": True},
                "templates": {"createMissing": True, "updateExisting": True},
                "items": {"createMissing": True, "updateExisting": True, "deleteMissing": True},
                "triggers": {"createMissing": True, "updateExisting": True, "deleteMissing": True},
                "valueMaps": {"createMissing": True, "updateExisting": True},
            },
        },
    )
    print(f"[ZBX] Template importado correctamente desde {args.template}")

    # 2. Obtener ID del template
    templates = api.call("template.get", {"filter": {"host": ["Nodo Fotovoltaico STM32L432KC Modbus TCP"]}})
    if not templates:
        raise RuntimeError("No se encontró el template importado")
    template_id = templates[0]["templateid"]

    # 3. Crear/obtener Host Group
    group_name = "Planta Fotovoltaica UMSA"
    groups = api.call("hostgroup.get", {"filter": {"name": [group_name]}})
    if groups:
        group_id = groups[0]["groupid"]
    else:
        group_id = api.call("hostgroup.create", {"name": group_name})["groupids"][0]
        print(f"[ZBX] Host Group creado: {group_name}")

    # 4. Crear o actualizar Host Nodo_Fotovoltaico_STM32 (coincide 100 % con dashboard Grafana)
    host_name = "Nodo_Fotovoltaico_STM32"
    hosts = api.call("host.get", {"filter": {"host": [host_name]}, "selectMacros": "extend"})
    macros = [{"macro": "{$PV_NODE_IP}", "value": node_ip}]

    if not hosts:
        api.call(
            "host.create",
            {
                "host": host_name,
                "name": "Nodo Fotovoltaico STM32L432KC (UMSA 1.94 kWp)",
                "groups": [{"groupid": group_id}],
                "templates": [{"templateid": template_id}],
                "interfaces": [
                    {
                        "type": 1,  # Zabbix Agent 2 (ejecuta modbus.get)
                        "main": 1,
                        "useip": 0,
                        "ip": "",
                        "dns": "zabbix-agent2",
                        "port": "10050",
                    }
                ],
                "macros": macros,
            },
        )
        print(f"[ZBX] Host creado: {host_name} -> Modbus TCP {{$PV_NODE_IP}} = {node_ip}")
    else:
        host_id = hosts[0]["hostid"]
        api.call(
            "host.update",
            {
                "hostid": host_id,
                "templates": [{"templateid": template_id}],
                "macros": macros,
            },
        )
        print(f"[ZBX] Host actualizado: {host_name} -> Modbus TCP {{$PV_NODE_IP}} = {node_ip}")

    print("[ZBX] Aprovisionamiento completado. Zabbix: http://localhost:8080 | Grafana: http://localhost:3000")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ZBX] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

# On-Premise Supervision Server Stack

## Containers (`docker/docker-compose.yml`)
1. **PostgreSQL 15**: Zabbix backend time-series database.
2. **Zabbix Server 6.4 & Web UI**: FCAPS monitoring (`ITU-T M.3400`) with custom Modbus template (`zabbix/templates/template_nodo_pv_stm32.yaml`).
3. **Zabbix Agent 2**: Native Modbus TCP polling plugin querying the field node on port `502`.
4. **Grafana**: Pre-provisioned dashboards for irradiance, inverter power, Performance Ratio (PR), and node resilience.
5. **FastAPI `modbus-writer`**: Authenticated REST microservice executing remote `FC06` node reset commands.
6. **Chrony NTP & Optional PV Simulator**: Local stratum time server + Python Modbus TCP simulator (`scripts/simulador_nodo_pv.py`) for testing without physical hardware.

## Deployment
```bash
cd docker
cp .env.example .env
# Populate strong unique secrets in .env (POSTGRES_PASSWORD, GF_SECURITY_ADMIN_PASSWORD, MODBUS_WRITER_API_KEY)
docker compose up -d
```

# Abre los puertos del stack de monitoreo fotovoltaico en el Firewall de Windows (solo red Privada)
# Ejecutar como Administrador en PowerShell

$rules = @(
    @{ Name = "UMSA-PV Grafana Web (3000)";       Port = 3000;  Protocol = "TCP" },
    @{ Name = "UMSA-PV Zabbix Web (8080)";        Port = 8080;  Protocol = "TCP" },
    @{ Name = "UMSA-PV Modbus-Writer API (5000)"; Port = 5000;  Protocol = "TCP" },
    @{ Name = "UMSA-PV Simulador Modbus (1502)";  Port = 1502;  Protocol = "TCP" },
    @{ Name = "UMSA-PV Zabbix Agent2 (10050)";    Port = 10050; Protocol = "TCP" },
    @{ Name = "UMSA-PV Zabbix Server (10051)";    Port = 10051; Protocol = "TCP" },
    @{ Name = "UMSA-PV NTP Chrony (123/UDP)";     Port = 123;   Protocol = "UDP" }
)

foreach ($r in $rules) {
    $existing = Get-NetFirewallRule -DisplayName $r.Name -ErrorAction SilentlyContinue
    if ($existing) {
        Remove-NetFirewallRule -DisplayName $r.Name
    }
    New-NetFirewallRule `
        -DisplayName $r.Name `
        -Direction Inbound `
        -Action Allow `
        -Protocol $r.Protocol `
        -LocalPort $r.Port `
        -Profile Private | Out-Null
    Write-Host "[OK] Regla Firewall (Privada) creada: $($r.Name) [$($r.Protocol)/$($r.Port)]"
}

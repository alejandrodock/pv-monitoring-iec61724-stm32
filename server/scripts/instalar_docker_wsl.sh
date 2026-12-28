#!/usr/bin/env bash
# Instalador automático de Docker Engine CE + Compose v2 en Debian/Ubuntu sobre WSL2
# Uso dentro de WSL2: bash /mnt/d/DOCS\ UMSA/10\ SEM/ETN1040\ PROYECTO\ DE\ GRADO/proy-grado-umsa/server/scripts/instalar_docker_wsl.sh
set -euo pipefail

echo "=== [1/4] Configurando systemd en /etc/wsl.conf ==="
sudo tee /etc/wsl.conf >/dev/null <<'EOF'
[boot]
systemd=true
EOF

echo "=== [2/4] Instalando dependencias y repositorio oficial de Docker CE ==="
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl gnupg lsb-release python3
sudo install -m 0755 -d /etc/apt/keyrings

. /etc/os-release
DISTRO_ID="${ID}"
CODENAME="${VERSION_CODENAME}"

curl -fsSL "https://download.docker.com/linux/${DISTRO_ID}/gpg" | sudo gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${DISTRO_ID} ${CODENAME} stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list >/dev/null

echo "=== [3/4] Instalando docker-ce, docker-ce-cli y docker-compose-plugin ==="
sudo apt-get update -y
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

echo "=== [4/4] Habilitando servicio Docker y permisos del usuario ==="
sudo usermod -aG docker "$USER" || true
sudo systemctl enable docker || sudo service docker start || true
sudo systemctl start docker || sudo service docker start || true

docker --version
docker compose version
echo "=== LISTO: Docker Engine + Compose v2 instalado en WSL2 (${DISTRO_ID} ${CODENAME}) ==="

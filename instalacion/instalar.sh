#!/bin/sh
# Se corre en el SERVIDOR DEL CLIENTE, dentro de la carpeta del paquete. No necesita internet.
# Carga las imágenes, crea el .env con contraseñas aleatorias, pregunta los datos de la empresa,
# levanta todo y crea el primer administrador.
# Uso:  sudo ./instalar.sh
set -eu
cd "$(dirname "$0")"
[ -f version.txt ] && . ./version.txt || VERSION=latest
export VERSION

command -v docker >/dev/null 2>&1 || { echo "Falta Docker. Instálalo antes de continuar."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Falta el plugin 'docker compose'."; exit 1; }

echo "== Cargando imágenes (sin internet)"
gunzip -c imagenes.tar.gz | docker load

gen() { openssl rand -base64 "${1:-24}" | tr -d '/+=' | cut -c1-"${2:-32}"; }
pregunta() { printf "%s" "$1" >&2; read -r _r; echo "${_r:-$2}"; }

if [ -f .env ]; then
  echo "== Ya existe .env; lo respeto y no lo cambio"
else
  echo "== Primer arranque: configura la empresa"
  EMPRESA=$(pregunta "Nombre de la empresa [${EMPRESA:-Mi Empresa}]: " "${EMPRESA:-Mi Empresa}")
  ZONA=$(pregunta "Zona horaria [America/Tijuana]: " "America/Tijuana")
  NTP=$(pregunta "Servidor NTP del cliente (IP o nombre) [pool.ntp.org]: " "pool.ntp.org")
  ADMIN_EMAIL=$(pregunta "Correo del administrador [admin]: " "admin")
  ADMIN_PWD=$(pregunta "Contraseña del administrador (vacío = generar una): " "")
  [ -n "$ADMIN_PWD" ] || { ADMIN_PWD=$(gen 18 16); GENERADA=1; }

  umask 077
  cat > .env <<EOF
PREFIJO=checador
VERSION=$VERSION
POSTGRES_PASSWORD=$(gen 24 32)
JWT_SECRET_KEY=$(gen 48 64)
RESPALDO_CLAVE=$(gen 32 40)
BACKEND_PORT=${BACKEND_PORT:-8110}
FRONTEND_PORT=${FRONTEND_PORT:-80}
MODO_DEMO=false
KIOSCO_HABILITADO=false
ACEPTAR_DISPOSITIVOS_NUEVOS=false
EMPRESA_NOMBRE=$EMPRESA
ADMIN_EMAIL=$ADMIN_EMAIL
SEED_ADMIN_PASSWORD=$ADMIN_PWD
ZONA_HORARIA=$ZONA
NTP_SERVIDORES=$NTP
CORTE_DIA_OPERATIVO_HORA=6
DESCONTAR_COMIDA=true
CORTE_POR_TURNO=true
USA_BIOMETRIA=true
INICIO_SEMANA=0
RESPALDO_HORA=03
RETENCION_DIARIA_DIAS=35
RETENCION_SEMANAL_DIAS=1900
# Copia de respaldos fuera del servidor: descomenta y apunta a un USB o carpeta de red montada
# RESPALDO_MONTAJE_EXTERNO=/mnt/respaldos
# RESPALDO_DESTINO_EXTERNO=/externo
EOF
  echo "== .env creado con contraseñas aleatorias"
fi

echo "== Levantando el sistema"
docker compose up -d

echo "== Esperando a la base de datos"
i=0; while [ $i -lt 60 ]; do
  docker compose exec -T checador-db pg_isready -U postgres -d smartops_attendance >/dev/null 2>&1 && break
  i=$((i+1)); sleep 1
done

echo "== Creando la empresa y el primer administrador"
docker compose exec -T checador-backend python seed.py --init

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo ""
echo "============================================================"
echo " Checador instalado."
echo " Entra desde la red local:  http://${IP:-IP-DEL-SERVIDOR}/"
. ./.env 2>/dev/null || true
echo " Usuario: ${ADMIN_EMAIL:-admin}"
[ "${GENERADA:-0}" = 1 ] && echo " Contraseña (anótala, no se vuelve a mostrar): $ADMIN_PWD"
echo ""
echo " IMPORTANTE: guarda FUERA del servidor el archivo .env (tiene la"
echo " clave RESPALDO_CLAVE; sin ella no se pueden abrir los respaldos)."
echo " Para que el servidor tome su hora del NTP del cliente:"
echo "   sudo ./configurar_ntp.sh <ip-del-ntp>"
echo "============================================================"

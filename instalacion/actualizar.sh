#!/bin/sh
# Actualiza una instalación existente durante la póliza. Respalda ANTES de tocar nada.
# Uso: pon el nuevo paquete junto a la instalación y, desde la carpeta instalada:
#   sudo ./actualizar.sh /ruta/al/nuevo/checador-<version>/imagenes.tar.gz [nueva-version]
set -eu
cd "$(dirname "$0")"
IMG="${1:?Indica la ruta al imagenes.tar.gz del paquete nuevo}"
NUEVA="${2:-}"
[ -f .env ] || { echo "No veo .env aquí; corre esto en la carpeta donde está instalado el checador."; exit 1; }

echo "== 1/4 Respaldo previo (por si hay que regresar)"
docker compose exec -T checador-respaldo respaldar.sh || { echo "El respaldo falló; no actualizo."; exit 1; }

echo "== 2/4 Cargando las imágenes nuevas"
gunzip -c "$IMG" | docker load

if [ -n "$NUEVA" ]; then
  if grep -q '^VERSION=' .env; then sed -i "s/^VERSION=.*/VERSION=$NUEVA/" .env; else echo "VERSION=$NUEVA" >> .env; fi
fi

echo "== 3/4 Reiniciando con la versión nueva (las migraciones corren solas al arrancar)"
docker compose up -d

echo "== 4/4 Verificando la cadena de integridad"
i=0; while [ $i -lt 60 ]; do
  docker compose exec -T checador-db pg_isready -U postgres -d smartops_attendance >/dev/null 2>&1 && break
  i=$((i+1)); sleep 1
done
docker compose ps
echo "== Listo. Revisa en el panel: Auditoría → la cadena debe seguir íntegra."

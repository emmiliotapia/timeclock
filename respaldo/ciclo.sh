#!/bin/sh
# Respaldo diario a la hora RESPALDO_HORA (zona TZ). Al arrancar respalda si hoy aún no hay respaldo.
set -eu
HORA="${RESPALDO_HORA:-03}"
hoy() { date +%Y%m%d; }
if ! ls /respaldos/diario/checador_"$(hoy)"_*.dump.enc >/dev/null 2>&1; then
  respaldar.sh || echo "[respaldo] Falló el respaldo inicial"
fi
while true; do
  ahora=$(date +%s)
  objetivo=$(date -d "$(date +%Y-%m-%d) ${HORA}:00:00" +%s 2>/dev/null || echo 0)
  [ "$objetivo" -le "$ahora" ] && objetivo=$((objetivo + 86400))
  sleep $((objetivo - ahora))
  respaldar.sh || echo "[respaldo] Falló el respaldo programado"
done

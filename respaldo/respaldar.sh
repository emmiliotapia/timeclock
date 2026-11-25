#!/bin/sh
# Respaldo cifrado de la base del checador (S07).
#  - Diario: /respaldos/diario, se conservan RETENCION_DIARIA_DIAS (35 por defecto)
#  - Semanal (domingo): copia en /respaldos/semanal, se conservan RETENCION_SEMANAL_DIAS
#    (1900 por defecto ≈ 5 años: plazo fiscal; validar con el contador y el abogado)
#  - Cifrado AES-256-CBC con PBKDF2; la clave es RESPALDO_CLAVE (guárdala FUERA del servidor)
#  - Cada archivo lleva su .sha256 para comprobar que no se alteró
set -euo pipefail  # pipefail: si pg_dump falla, no se guarda un respaldo vacío como bueno
: "${RESPALDO_CLAVE:?Falta RESPALDO_CLAVE}"
export PGPASSWORD="$POSTGRES_PASSWORD"
D=/respaldos/diario; S=/respaldos/semanal
mkdir -p "$D" "$S"
f="$D/checador_$(date +%Y%m%d_%H%M).dump.enc"
trap 'rm -f "$f.tmp"' EXIT
pg_dump -h "${DB_HOST:-checador-db}" -U postgres -d smartops_attendance -Fc \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:RESPALDO_CLAVE -out "$f.tmp"
mv "$f.tmp" "$f"
( cd "$D" && sha256sum "$(basename "$f")" > "$(basename "$f").sha256" )
if [ "$(date +%u)" = "7" ]; then
  cp "$f" "$f.sha256" "$S/"
fi
# Copia fuera del servidor (USB o NAS montado en /externo). Si no está montado, se avisa y no se falla:
# el respaldo local ya quedó bien y el aviso sale en los logs del contenedor.
if [ -n "${RESPALDO_DESTINO_EXTERNO:-}" ]; then
  if [ -d "$RESPALDO_DESTINO_EXTERNO" ] && [ -w "$RESPALDO_DESTINO_EXTERNO" ]; then
    cp "$f" "$f.sha256" "$RESPALDO_DESTINO_EXTERNO/" && echo "[respaldo] Copia externa OK en $RESPALDO_DESTINO_EXTERNO"
    find "$RESPALDO_DESTINO_EXTERNO" -name 'checador_*' -mtime +"${RETENCION_EXTERNA_DIAS:-90}" -delete 2>/dev/null || true
  else
    echo "[respaldo] AVISO: destino externo $RESPALDO_DESTINO_EXTERNO no montado o sin permiso; solo quedó la copia local"
  fi
fi
find "$D" -name 'checador_*' -mtime +"${RETENCION_DIARIA_DIAS:-35}" -delete
find "$S" -name 'checador_*' -mtime +"${RETENCION_SEMANAL_DIAS:-1900}" -delete
echo "[respaldo] $(date '+%F %T') OK $(basename "$f") $(du -h "$f" | cut -f1)"

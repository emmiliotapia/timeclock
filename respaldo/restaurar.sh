#!/bin/sh
# Prueba de restauración: descifra un respaldo y lo carga en una base TEMPORAL
# (checador_restauracion), cuenta checadas y la borra. No toca la base en uso.
# Uso: docker exec checador_demo_respaldo restaurar.sh /respaldos/diario/checador_AAAAMMDD_HHMM.dump.enc
set -eu
f="${1:?Indica el archivo .dump.enc}"
: "${RESPALDO_CLAVE:?Falta RESPALDO_CLAVE}"
export PGPASSWORD="$POSTGRES_PASSWORD"
H="${DB_HOST:-checador-db}"
( cd "$(dirname "$f")" && sha256sum -c "$(basename "$f").sha256" )
psql -h "$H" -U postgres -qc "DROP DATABASE IF EXISTS checador_restauracion" -c "CREATE DATABASE checador_restauracion"
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:RESPALDO_CLAVE -in "$f" \
  | pg_restore -h "$H" -U postgres -d checador_restauracion --no-owner
psql -h "$H" -U postgres -d checador_restauracion -tc \
  "SELECT 'checadas=' || (SELECT count(*) FROM registros) || ' correcciones=' || (SELECT count(*) FROM correcciones) || ' acuerdos=' || (SELECT count(*) FROM acuerdos_empleado)"
psql -h "$H" -U postgres -qc "DROP DATABASE checador_restauracion"
echo "[restauracion] OK: el respaldo se puede restaurar"

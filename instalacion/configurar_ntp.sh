#!/bin/sh
# Hace que este servidor (Linux) tome su hora del NTP del cliente. El checador corre en Docker y usa
# la hora del sistema operativo: aquí es donde la hora se corrige; la pantalla "Relojes y hora" solo la revisa.
# Uso: sudo ./instalacion/configurar_ntp.sh 192.168.1.10 [otro-servidor ...]
# Funciona con chrony (si está instalado) o con systemd-timesyncd (Ubuntu y Debian por defecto).
set -eu
[ $# -ge 1 ] || { echo "Uso: sudo $0 <ip-o-nombre-del-ntp> [otro ...]"; exit 1; }
[ "$(id -u)" = 0 ] || { echo "Corre este script con sudo"; exit 1; }
for s in "$@"; do
  echo "$s" | grep -Eq '^[A-Za-z0-9.:-]{1,253}$' || { echo "Servidor inválido: $s"; exit 1; }
done

CHRONY_CONF=""
for f in /etc/chrony/chrony.conf /etc/chrony.conf; do [ -f "$f" ] && CHRONY_CONF="$f" && break; done

if command -v chronyc >/dev/null 2>&1 && [ -n "$CHRONY_CONF" ]; then
  # Bloque propio entre marcas: se reemplaza en cada corrida y no toca el resto del archivo
  tmp="$(mktemp)"
  sed '/^# >>> checador ntp/,/^# <<< checador ntp/d' "$CHRONY_CONF" > "$tmp"
  {
    echo "# >>> checador ntp (configurar_ntp.sh)"
    for s in "$@"; do echo "server $s iburst prefer"; done
    echo "# <<< checador ntp"
  } >> "$tmp"
  cat "$tmp" > "$CHRONY_CONF" && rm -f "$tmp"
  systemctl restart chrony 2>/dev/null || systemctl restart chronyd
  sleep 3
  chronyc -n sources
  echo "Listo: chrony usa $* (archivo $CHRONY_CONF)"
elif command -v timedatectl >/dev/null 2>&1; then
  mkdir -p /etc/systemd/timesyncd.conf.d
  printf '[Time]\nNTP=%s\n' "$*" > /etc/systemd/timesyncd.conf.d/checador.conf
  timedatectl set-ntp true
  systemctl restart systemd-timesyncd
  sleep 3
  timedatectl timesync-status 2>/dev/null || timedatectl status
  echo "Listo: systemd-timesyncd usa $*"
else
  echo "No encontré chrony ni systemd-timesyncd. Instala uno (p. ej. apt install chrony) y vuelve a correr."
  exit 1
fi
echo "Después, en el checador: Relojes y hora → Servidor de hora → Probar y Guardar con el mismo servidor."

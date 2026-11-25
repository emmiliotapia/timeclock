"""Bridge local para relojes ZKTeco que no empujan por ADMS (se consultan por el puerto 4370 con pyzk).

Cada POLL_INTERVAL segundos:
  1. Lee las checadas del reloj y su hora actual.
  2. Las manda al servidor con la hora del reloj (para medir cuánto se desvía). Aunque no haya
     checadas manda el latido, así el panel sabe que el reloj sigue vivo.
  3. Si el servidor responde 200, borra las checadas del reloj. Si responde 403 (reloj sin
     autorizar) o hay error, NO borra nada: se reintenta en la siguiente vuelta.
  4. Si el servidor pide ajustar_hora, pone en el reloj la hora del servidor.

Variables: DEVICE_IP, DEVICE_PORT, VPS_URL (URL del servidor del checador), BRIDGE_TOKEN, POLL_INTERVAL.
"""
import os
import time
from datetime import datetime

import requests
from zk import ZK

DEVICE_IP = os.environ.get('DEVICE_IP', '192.168.1.201')
DEVICE_PORT = int(os.environ.get('DEVICE_PORT', '4370'))
VPS_URL = os.environ.get('VPS_URL', 'http://localhost:8110/api/v1/bridge/sync')
BRIDGE_TOKEN = os.environ.get('BRIDGE_TOKEN', '')
POLL_INTERVAL = int(os.environ.get('POLL_INTERVAL', '60'))


def sync_data():
    zk = ZK(DEVICE_IP, port=DEVICE_PORT, timeout=5, password=0, force_udp=False, ommit_ping=False)
    conn = None
    try:
        print(f"[{datetime.now()}] Conectando al reloj {DEVICE_IP}:{DEVICE_PORT}...")
        conn = zk.connect()
        conn.disable_device()  # que nadie cheque mientras leemos

        sn = conn.get_sn()
        attendance = conn.get_attendance() or []
        records = [{
            "user_id": str(e.user_id),
            "timestamp": e.timestamp.isoformat(),
            "punch": str(getattr(e, "punch", "0")),
        } for e in attendance]
        payload = {"sn": sn, "records": records, "hora_reloj": conn.get_time().isoformat()}

        response = requests.post(VPS_URL, json=payload, timeout=15, headers={'X-Bridge-Token': BRIDGE_TOKEN})
        if response.status_code == 200:
            datos = response.json()
            print(f"OK: {datos.get('processed')} de {len(records)} checadas guardadas en el servidor.")
            if records:
                conn.clear_attendance()  # solo después de que el servidor confirmó
            if datos.get("ajustar_hora") and datos.get("hora_servidor"):
                nueva = datetime.fromisoformat(datos["hora_servidor"]).replace(tzinfo=None)
                conn.set_time(nueva)
                print(f"Hora del reloj ajustada a {nueva:%Y-%m-%d %H:%M:%S} (hora del servidor).")
        else:
            print(f"El servidor respondió {response.status_code}: {response.text}. Las checadas se quedan en el reloj.")
    except Exception as e:  # noqa: BLE001 — sin red o reloj apagado: se reintenta en la siguiente vuelta
        print(f"ERROR: {e}")
    finally:
        if conn:
            try:
                conn.enable_device()
            finally:
                conn.disconnect()


if __name__ == "__main__":
    print("--- Bridge local de relojes ZKTeco ---")
    while True:
        sync_data()
        time.sleep(POLL_INTERVAL)

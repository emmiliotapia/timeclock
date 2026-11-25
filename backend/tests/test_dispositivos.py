"""El ajuste de hora lleva la hora del servidor del momento en que el reloj recoge el comando."""
import unittest
from datetime import datetime

from fastapi import HTTPException

from app import dispositivos, integridad


class TestHoraAlEntregar(unittest.TestCase):
    def test_marcador_se_reemplaza_por_la_hora_actual(self):
        antes = dispositivos._zk_timestamp(integridad.ahora_servidor())
        cmd = dispositivos.preparar_comando(f"SET OPTIONS DateTime={dispositivos.HORA_AL_ENTREGAR},TimeZone=-08:00")
        valor = int(cmd.split("DateTime=")[1].split(",")[0])
        self.assertLessEqual(abs(valor - antes), 1)
        self.assertTrue(cmd.endswith(",TimeZone=-08:00"))

    def test_hora_manual_no_se_toca(self):
        manual = f"SET OPTIONS DateTime={dispositivos._zk_timestamp(datetime(2026, 1, 1, 8))},TimeZone=-08:00"
        self.assertEqual(dispositivos.preparar_comando(manual), manual)
        self.assertEqual(dispositivos.preparar_comando("REBOOT"), "REBOOT")


class TestValidarNTP(unittest.TestCase):
    def test_acepta_ip_nombre_e_ipv6(self):
        self.assertEqual(dispositivos.validar_servidores("192.168.1.10, pool.ntp.org fe80::1"),
                         ["192.168.1.10", "pool.ntp.org", "fe80::1"])

    def test_rechaza_vacio_demasiados_y_texto_raro(self):
        for malo in ("", "a,b,c,d", "10.0.0.1;rm -rf /", "http://x/y", "$(id)"):
            with self.assertRaises(HTTPException, msg=malo):
                dispositivos.validar_servidores(malo)


if __name__ == "__main__":
    unittest.main()

"""El ajuste de hora lleva la hora del servidor del momento en que el reloj recoge el comando."""
import unittest
from datetime import datetime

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


if __name__ == "__main__":
    unittest.main()

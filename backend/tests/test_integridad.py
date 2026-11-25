"""Pruebas de la cadena de hashes: detecta checadas alteradas o borradas.
Correr: python -m unittest discover -s tests   (desde backend/)"""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace as NS

from app import integridad


def cadena(n=3):
    filas, anterior = [], integridad.GENESIS
    for i in range(1, n + 1):
        ts = datetime(2026, 11, 25, 7) + timedelta(hours=i)
        r = NS(secuencia=i, id=f"id{i}", tenant_id="T", empleado_id="E", timestamp_checada=ts, hora_dispositivo=ts,
               hora_servidor=ts, tipo_registro="0", dispositivo_sn="SN", origen="reloj", payload_crudo=f"linea {i}")
        r.hash_anterior = anterior
        r.hash = integridad.calcular_hash(anterior, r)
        anterior = r.hash
        filas.append(r)
    return filas


class TestCadena(unittest.TestCase):
    def test_cadena_intacta(self):
        r = integridad.verificar_filas(cadena())
        self.assertTrue(r["integra"])
        self.assertEqual(r["total"], 3)

    def test_detecta_checada_alterada(self):
        filas = cadena()
        filas[1].timestamp_checada -= timedelta(minutes=30)  # alguien "adelanta" una entrada
        r = integridad.verificar_filas(filas)
        self.assertFalse(r["integra"])
        self.assertEqual(r["secuencia"], 2)
        self.assertIn("alterada", r["problema"])

    def test_detecta_checada_borrada(self):
        filas = cadena()
        del filas[1]
        r = integridad.verificar_filas(filas)
        self.assertFalse(r["integra"])
        self.assertEqual(r["secuencia"], 3)
        self.assertIn("Falta", r["problema"])


if __name__ == "__main__":
    unittest.main()

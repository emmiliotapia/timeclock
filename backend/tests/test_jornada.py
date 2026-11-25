"""Pruebas del motor de jornada: lo que se paga como ordinario, extra doble y extra triple.
Sin base de datos: se arman empleados y checadas con objetos simples.
Correr: python -m unittest discover -s tests   (desde backend/)"""
import unittest
from datetime import date, datetime
from types import SimpleNamespace as NS

from app import config, jornada


def horario(entrada, salida, comida=None):
    return NS(nombre="T", hora_entrada=entrada, hora_salida=salida, tolerancia_entrada=10,
              inicio_comida=comida[0] if comida else None, fin_comida=comida[1] if comida else None)


def empleado(h):
    return NS(id="E1", nombre_completo="PRUEBA", id_reloj="1", puesto="", area=None, horario=h)


def semana(emp, checadas, dia_de_la_semana):
    """Agrupa las checadas por día operativo (como calcular_periodo) y calcula la semana que contiene ese día."""
    por_dia = {}
    for ts in checadas:
        por_dia.setdefault((emp.id, jornada.fecha_operativa(ts, emp.horario)), []).append(
            NS(timestamp_checada=ts, diferida=False, origen="reloj"))
    rachas = jornada._rachas(sorted(f for (_, f) in por_dia))
    return jornada._calcular_semana(emp, jornada.inicio_semana(dia_de_la_semana), por_dia, {}, rachas)


def dt(s):
    return datetime.fromisoformat(s)


class TestJornada(unittest.TestCase):
    def setUp(self):
        config.CORTE_POR_TURNO = True
        config.DESCONTAR_COMIDA = True
        config.INICIO_SEMANA = 0

    def test_dia_de_13_horas_paga_4_dobles_1_triple_y_alerta(self):
        emp = empleado(horario("07:00", "15:00"))
        r = semana(emp, [dt("2026-11-25 07:00"), dt("2026-11-25 20:00")], date(2026, 11, 25))
        d = r["dias"][0]
        self.assertEqual((d["ordinarias"], d["extra_dobles"], d["extra_triples"]), (8, 4, 1))
        self.assertTrue(any("supera el máximo de 12" in a for a in d["alertas"]))
        self.assertFalse(r["resumen"]["cumple"])

    def test_sin_salida_solo_se_alerta_cuando_cerro_el_dia(self):
        emp = empleado(horario("07:00", "15:00"))
        original = jornada.integridad.ahora_servidor
        try:
            jornada.integridad.ahora_servidor = lambda: dt("2026-11-25 12:00")  # sigue en turno
            d = semana(emp, [dt("2026-11-25 07:00")], date(2026, 11, 25))["dias"][0]
            self.assertFalse(any("Sin checada de salida" in a for a in d["alertas"]))
            jornada.integridad.ahora_servidor = lambda: dt("2026-11-27 12:00")  # el día ya cerró
            d = semana(emp, [dt("2026-11-25 07:00")], date(2026, 11, 25))["dias"][0]
            self.assertTrue(any("Sin checada de salida" in a for a in d["alertas"]))
        finally:
            jornada.integridad.ahora_servidor = original

    def test_tope_semanal_depende_del_anio(self):
        emp = empleado(horario("07:00", "15:00"))
        def seis_dias(lunes):
            return [dt(f"{lunes[:8]}{int(lunes[8:]) + i:02d} {h}") for i in range(6) for h in ("07:00", "15:00")]
        r26 = semana(emp, seis_dias("2026-11-23"), date(2026, 11, 23))["resumen"]   # 48 h con tope 48
        self.assertEqual((r26["ordinarias"], r26["extra_dobles"], r26["extra_triples"]), (48, 0, 0))
        r30 = semana(emp, seis_dias("2030-11-25"), date(2030, 11, 25))["resumen"]   # 48 h con tope 40
        self.assertEqual(r30["tope_semanal"], 40)
        # el 6.º día entero (8 h) es extra: 4 dobles (máximo diario) y 4 triples
        self.assertEqual((r30["ordinarias"], r30["extra_dobles"], r30["extra_triples"]), (40, 4, 4))

    def test_minutos_sueltos_no_son_extra(self):
        emp = empleado(horario("07:00", "15:00"))
        d = semana(emp, [dt("2026-11-25 07:00"), dt("2026-11-25 15:20")], date(2026, 11, 25))["dias"][0]
        self.assertEqual((d["ordinarias"], d["extra_dobles"], d["no_computable"]), (8, 0, 0.33))

    def test_se_descuenta_la_comida(self):
        emp = empleado(horario("07:00", "15:30", ("11:00", "11:30")))
        checadas = [dt("2026-11-25 07:00"), dt("2026-11-25 11:00"), dt("2026-11-25 11:30"), dt("2026-11-25 15:30")]
        d = semana(emp, checadas, date(2026, 11, 25))["dias"][0]
        self.assertEqual((d["horas_trabajadas"], d["minutos_comida"], d["extra_dobles"]), (8, 30, 0))

    def test_turno_nocturno_no_se_parte_en_dos_dias(self):
        emp = empleado(horario("22:00", "05:00"))
        r = semana(emp, [dt("2026-11-24 22:00"), dt("2026-11-25 05:00")], date(2026, 11, 24))
        self.assertEqual(len(r["dias"]), 1)
        d = r["dias"][0]
        self.assertEqual((d["fecha"], d["tipo_jornada"], d["ordinarias"], d["extra_dobles"]), ("2026-11-24", "nocturna", 7, 0))


if __name__ == "__main__":
    unittest.main()

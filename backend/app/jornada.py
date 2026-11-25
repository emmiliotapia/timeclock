"""Motor de reglas de jornada (S05): reforma LFT 2026–2030.

Todo número legal sale de reglas_jornada.json (por año). Aquí solo está el método:

1. Agrupa las checadas vigentes por día operativo (corte configurable).
2. Clasifica la jornada pactada como diurna, nocturna o mixta (art. 60): las horas
   entre 20:00 y 06:00 son nocturnas; mixta si tiene nocturnas pero menos de 3.5 h.
3. Por día: ordinarias hasta el límite diario de su tipo (art. 61); el resto es extra.
4. Por semana: lo ordinario que pase del tope semanal del año (48 → 40 h) también es extra.
5. La extra se paga doble mientras esté dentro de los límites (semanal, diario y días
   por semana); lo que los exceda, triple (arts. 66 y 68).
6. Alertas: más de 12 h en un día, domingo trabajado (prima dominical, art. 71),
   más de 6 días seguidos sin descanso (art. 69), salida sin checar, checadas diferidas.

El tope semanal se toma del año en que termina la semana (si una semana cruza el
1 de enero, aplica el tope nuevo, que es el más favorable al trabajador).
"""
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from . import models, config, integridad

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


# ---------- Reglas ----------

@lru_cache(maxsize=1)
def _reglas_archivo() -> dict:
    with open(config.REGLAS_JORNADA_PATH, encoding="utf-8") as f:
        return json.load(f)


def regla_para(anio: int) -> dict:
    data = _reglas_archivo()
    anios = {int(k): v for k, v in data["anios"].items()}
    if anio in anios:
        elegido = anio
    elif anio > max(anios) and data.get("anio_maximo_aplica_siguientes", True):
        elegido = max(anios)
    else:
        elegido = min(anios)
    regla = dict(data["base"])
    regla.update(anios[elegido])
    regla["anio"] = anio
    regla["anio_tabla"] = elegido
    return regla


def tabla_reglas() -> List[dict]:
    data = _reglas_archivo()
    return [regla_para(int(a)) for a in sorted(data["anios"])]


# ---------- Utilidades de tiempo ----------

def inicio_ventana_min(h: Optional[models.Horario] = None) -> int:
    """Minutos desde la medianoche del día D en que empieza la ventana del día operativo D.

    Con CORTE_POR_TURNO y horario: la ventana se centra en el turno pactado, empezando a
    la mitad del tiempo libre previo a la entrada (puede ser negativo: empieza la noche
    anterior). Ej.: 22:00–05:00 → ventana desde las 13:30; 07:00–15:30 → desde las 23:15 del día previo.
    """
    if config.CORTE_POR_TURNO and h and h.hora_entrada and h.hora_salida:
        e = _hm(h.hora_entrada)
        s = _hm(h.hora_salida)
        e_min, s_min = e.hour * 60 + e.minute, s.hour * 60 + s.minute
        duracion = (s_min - e_min) % 1440 or 1440
        libre = 1440 - duracion
        return e_min - libre // 2
    return config.CORTE_DIA_OPERATIVO_HORA * 60


def fecha_operativa(dt: datetime, h: Optional[models.Horario] = None) -> date:
    return (dt - timedelta(minutes=inicio_ventana_min(h))).date()


def ventana(f: date, h: Optional[models.Horario] = None):
    """(inicio, fin) del día operativo f."""
    ini = datetime.combine(f, time()) + timedelta(minutes=inicio_ventana_min(h))
    return ini, ini + timedelta(days=1)


def inicio_semana(f: date) -> date:
    return f - timedelta(days=(f.weekday() - config.INICIO_SEMANA) % 7)


def _hm(s: Optional[str]) -> Optional[time]:
    if not s:
        return None
    h, m = s.split(":")[:2]
    return time(int(h), int(m))


def _h(segundos: float) -> float:
    return round(segundos / 3600, 2)


def hhmm(horas: float) -> str:
    m = int(round(horas * 60))
    return f"{m // 60:02d}:{m % 60:02d}"


def _horas_nocturnas(inicio: datetime, fin: datetime, regla: dict) -> float:
    """Horas del intervalo que caen en la franja nocturna (por defecto 20:00–06:00)."""
    n_ini, n_fin = (_hm(x) for x in regla["horas_nocturnas"])
    total = 0.0
    d = inicio.date() - timedelta(days=1)
    while d <= fin.date():
        a = datetime.combine(d, n_ini)
        b = datetime.combine(d + timedelta(days=1), n_fin)
        solape = (min(fin, b) - max(inicio, a)).total_seconds()
        if solape > 0:
            total += solape
        d += timedelta(days=1)
    return total / 3600


def clasificar(inicio: datetime, fin: datetime, regla: dict) -> str:
    total = (fin - inicio).total_seconds() / 3600
    noct = _horas_nocturnas(inicio, fin, regla)
    if noct <= 0.01:
        return "diurna"
    if total - noct <= 0.01 or noct >= regla["mixta_max_nocturnas"]:
        return "nocturna"
    return "mixta"


def pactada(h: Optional[models.Horario], f: date):
    """Entrada y salida pactadas como datetime para el día operativo f."""
    if not h:
        return None, None
    e, s = _hm(h.hora_entrada), _hm(h.hora_salida)
    ent = datetime.combine(f, e)
    if not config.CORTE_POR_TURNO and e < time(config.CORTE_DIA_OPERATIVO_HORA, 0):
        ent += timedelta(days=1)
    sal = datetime.combine(ent.date(), s)
    if sal <= ent:
        sal += timedelta(days=1)
    return ent, sal


# ---------- Día ----------

def resumen_dia(regs: List[models.Registro]) -> dict:
    regs = sorted(regs, key=lambda r: r.timestamp_checada)
    n = len(regs)
    entrada = regs[0].timestamp_checada
    salida = regs[-1].timestamp_checada if n > 1 else None
    sale_comer = regs[1].timestamp_checada if n >= 3 else None
    regresa = regs[2].timestamp_checada if n >= 4 else None
    trabajado = 0.0
    comida = 0.0
    if salida:
        trabajado = (salida - entrada).total_seconds()
        if config.DESCONTAR_COMIDA and sale_comer and regresa:
            comida = (regresa - sale_comer).total_seconds()
            trabajado = max(0.0, trabajado - comida)
    return {
        "entrada": entrada, "salida_comida": sale_comer, "regreso_comida": regresa, "salida": salida,
        "segundos": trabajado, "minutos_comida": int(comida // 60), "checadas": n,
        "diferidas": sum(1 for r in regs if r.diferida),
        "por_correccion": sum(1 for r in regs if r.origen == "correccion"),
    }


# ---------- Cálculo del periodo ----------

def calcular_periodo(db: Session, tenant_id, fecha_inicio: date, fecha_fin: date,
                     area_id=None, empleado_id=None, sucursal: Optional[str] = None) -> dict:
    """Calcula días y semanas completas que cubren [fecha_inicio, fecha_fin].

    Devuelve {"dias": [...], "semanas": [...]}; los días fuera del rango pedido se
    usan para los totales semanales y las rachas, pero no se listan.
    """
    sem_ini = inicio_semana(fecha_inicio)
    sem_fin = inicio_semana(fecha_fin) + timedelta(days=6)
    # 6 días antes para detectar rachas sin descanso que empiezan en la semana previa
    lectura_ini = sem_ini - timedelta(days=config_max_racha())
    v_ini = datetime.combine(lectura_ini - timedelta(days=1), time())  # las ventanas por turno pueden empezar la víspera
    v_fin = datetime.combine(sem_fin + timedelta(days=2), time())

    emp_q = db.query(models.Empleado).options(joinedload(models.Empleado.horario), joinedload(models.Empleado.area)) \
        .filter(models.Empleado.tenant_id == tenant_id)
    if area_id:
        emp_q = emp_q.filter(models.Empleado.area_id == area_id)
    if empleado_id:
        emp_q = emp_q.filter(models.Empleado.id == empleado_id)
    if sucursal:
        emp_q = emp_q.join(models.Area, models.Empleado.area_id == models.Area.id).filter(models.Area.sucursal == sucursal)
    empleados = {e.id: e for e in emp_q.all()}
    if not empleados:
        return {"dias": [], "semanas": []}

    q = db.query(models.Registro).filter(
        models.Registro.tenant_id == tenant_id,
        models.Registro.empleado_id.in_(list(empleados)),
        models.Registro.timestamp_checada >= v_ini,
        models.Registro.timestamp_checada < v_fin,
    )
    q = integridad.solo_vigentes(q, db, tenant_id)
    por_dia: Dict[tuple, list] = defaultdict(list)
    for r in q.all():
        por_dia[(r.empleado_id, fecha_operativa(r.timestamp_checada, empleados[r.empleado_id].horario))].append(r)

    notas = _notas_correcciones(db, tenant_id, v_ini, v_fin)

    dias_out, semanas_out = [], []
    for emp_id, emp in sorted(empleados.items(), key=lambda kv: kv[1].nombre_completo):
        fechas_trab = sorted(f for (e, f) in por_dia if e == emp_id)
        if not any(sem_ini <= f <= sem_fin for f in fechas_trab):
            continue
        rachas = _rachas(fechas_trab)
        s = sem_ini
        while s <= sem_fin:
            semana = _calcular_semana(emp, s, por_dia, notas, rachas)
            if semana["dias_trabajados"]:
                semanas_out.append(semana["resumen"])
                dias_out.extend(d for d in semana["dias"] if fecha_inicio <= date.fromisoformat(d["fecha"]) <= fecha_fin)
            s += timedelta(days=7)
    return {"dias": dias_out, "semanas": semanas_out}


def config_max_racha() -> int:
    return int(_reglas_archivo()["base"].get("max_dias_consecutivos", 6))


def _rachas(fechas: List[date]) -> Dict[date, int]:
    """Para cada fecha trabajada, cuántos días seguidos lleva trabajando (incluida)."""
    out, prev, n = {}, None, 0
    for f in fechas:
        n = n + 1 if prev and (f - prev).days == 1 else 1
        out[f] = n
        prev = f
    return out


def _notas_correcciones(db: Session, tenant_id, v_ini: datetime, v_fin: datetime) -> Dict[tuple, List[str]]:
    out: Dict[tuple, List[str]] = defaultdict(list)
    q = db.query(models.Correccion).options(joinedload(models.Correccion.usuario)).filter(
        models.Correccion.tenant_id == tenant_id)
    for c in q.all():
        ref = c.valor_nuevo or c.valor_anterior
        if not ref or not (v_ini <= ref < v_fin):
            continue
        quien = c.usuario.email if c.usuario else "?"
        if c.accion == "ALTA":
            txt = f"Alta de checada olvidada {c.valor_nuevo:%H:%M}"
        elif c.accion == "MODIFICA":
            txt = f"Corregida {c.valor_anterior:%H:%M} → {c.valor_nuevo:%H:%M}"
        else:
            txt = f"Anulada {c.valor_anterior:%H:%M}"
        out[(c.empleado_id, fecha_operativa(ref, c.empleado.horario if c.empleado else None))].append(f"{txt} · {quien} · {c.fecha:%d/%m %H:%M} · {c.motivo}")
    return out


def _calcular_semana(emp: models.Empleado, s: date, por_dia, notas, rachas) -> dict:
    fin_semana = s + timedelta(days=6)
    regla = regla_para(fin_semana.year)
    h = emp.horario
    ord_acum = extra_acum = 0.0
    dias_con_extra = 0
    tot = defaultdict(float)
    alertas_sem: List[str] = []
    dias = []
    dias_trab = 0
    domingos = 0
    retardos = 0
    incumplimientos = 0

    for i in range(7):
        f = s + timedelta(days=i)
        regs = por_dia.get((emp.id, f))
        if not regs:
            continue
        dias_trab += 1
        r = resumen_dia(regs)
        p_ent, p_sal = pactada(h, f)
        if p_ent:
            tipo = clasificar(p_ent, p_sal, regla)
        elif r["salida"]:
            tipo = clasificar(r["entrada"], r["salida"], regla)
        else:
            tipo = "diurna"
        limite = regla["limites_diarios"][tipo]
        horas = r["segundos"] / 3600
        alertas: List[str] = []

        ordinaria = min(horas, limite)
        extra = horas - ordinaria
        # Minutos sueltos fuera del horario (llegar antes, salir un poco después) no son tiempo extra
        no_computable = 0.0
        if extra * 60 < regla.get("minutos_minimos_extra", 0):
            no_computable, extra = extra, 0.0
        # Tope semanal: lo que pase del tope del año se vuelve extra
        if ord_acum + ordinaria > regla["tope_semanal"]:
            exceso = ord_acum + ordinaria - regla["tope_semanal"]
            ordinaria -= exceso
            extra += exceso
        ord_acum += ordinaria

        dobles = triples = 0.0
        if extra > 0.005:
            if dias_con_extra < regla["extra_max_dias"]:
                dobles = max(0.0, min(extra, regla["extra_max_diaria"], regla["extra_max_semanal"] - extra_acum))
            triples = extra - dobles
            dias_con_extra += 1
            extra_acum += dobles
            if triples > 0.005:
                alertas.append(f"{hhmm(triples)} h extra fuera del límite permitido (se pagan al triple)")
                incumplimientos += 1
        if horas > regla["tope_diario_total"]:
            alertas.append(f"Jornada de {hhmm(horas)} h: supera el máximo de {regla['tope_diario_total']} h diarias")
            incumplimientos += 1
        # Si el día operativo aún no cierra, la persona sigue en turno: no es un olvido
        if not r["salida"] and ventana(f, h)[1] <= integridad.ahora_servidor():
            alertas.append("Sin checada de salida: no se pueden calcular horas")
        domingo = f.weekday() == 6
        if domingo:
            domingos += 1
        racha = rachas.get(f, 1)
        if racha > regla["max_dias_consecutivos"]:
            alertas.append(f"Lleva {racha} días seguidos sin descanso (mínimo 1 por cada {regla['max_dias_consecutivos']})")
            incumplimientos += 1
        if r["diferidas"]:
            alertas.append(f"{r['diferidas']} checada(s) diferida(s): llegaron tarde del reloj, revisar")
        retardo = 0
        if p_ent and h:
            retardo = max(0, int((r["entrada"] - p_ent).total_seconds() // 60))
            if retardo <= (h.tolerancia_entrada or 0):
                retardo = 0
            elif retardo > 0:
                retardos += 1

        for k, v in (("trabajadas", horas), ("ordinarias", ordinaria), ("dobles", dobles), ("triples", triples)):
            tot[k] += v
        alertas_sem.extend(alertas)

        hora = lambda dt: dt.strftime("%H:%M") if dt else ""
        dias.append({
            "empleado_id": str(emp.id),
            "empleado": emp.nombre_completo,
            "id_reloj": emp.id_reloj,
            "puesto": emp.puesto or "",
            "area": emp.area.nombre_area if emp.area else "",
            "sucursal": (emp.area.sucursal or "") if emp.area else "",
            "fecha": f.isoformat(),
            "dia": DIAS[f.weekday()],
            "tipo_jornada": tipo,
            "entrada_pactada": hora(p_ent), "salida_pactada": hora(p_sal),
            "entrada": hora(r["entrada"]), "salida_comida": hora(r["salida_comida"]),
            "regreso_comida": hora(r["regreso_comida"]), "salida": hora(r["salida"]),
            "minutos_comida": r["minutos_comida"],
            "horas_trabajadas": round(horas, 2),
            "ordinarias": round(ordinaria, 2),
            "extra_dobles": round(dobles, 2),
            "extra_triples": round(triples, 2),
            "no_computable": round(no_computable, 2),
            "domingo": domingo,
            "retardo_min": retardo,
            "checadas": r["checadas"],
            "diferidas": r["diferidas"],
            "notas": notas.get((emp.id, f), []),
            "alertas": alertas,
        })

    resumen = {
        "empleado_id": str(emp.id), "empleado": emp.nombre_completo, "id_reloj": emp.id_reloj,
        "area": emp.area.nombre_area if emp.area else "",
        "sucursal": (emp.area.sucursal or "") if emp.area else "",
        "semana_inicio": s.isoformat(), "semana_fin": fin_semana.isoformat(),
        "anio_regla": regla["anio_tabla"], "tope_semanal": regla["tope_semanal"],
        "dias_trabajados": dias_trab,
        "horas_trabajadas": round(tot["trabajadas"], 2),
        "ordinarias": round(tot["ordinarias"], 2),
        "extra_dobles": round(tot["dobles"], 2),
        "extra_triples": round(tot["triples"], 2),
        "domingos_trabajados": domingos,
        "prima_dominical_pct": regla["prima_dominical"] * 100,
        "retardos": retardos,
        "alertas": alertas_sem,
        "incumplimientos": incumplimientos,
        "cumple": incumplimientos == 0,
    }
    return {"dias": dias, "resumen": resumen, "dias_trabajados": dias_trab}

"""Seed de demo: empresa ficticia (hotel) con 4 áreas, 30 empleados y 4 semanas de checadas.

Ningún dato es real. Se genera con semilla fija, relativo a la fecha de hoy.
Incluye casos para mostrar el cumplimiento: checadas diferidas (un día sin internet),
correcciones con motivo, acuerdos vigentes/pendientes/desactualizados, jornadas largas
y una racha sin descanso.

Uso:  docker exec checador_demo_backend python seed.py          (no borra nada si ya hay datos)
      docker exec checador_demo_backend python seed.py --reset  (borra TODO el tenant de demo y regenera)
"""
import hashlib
import json
import os
import random
import sys
import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import text

from app import models, database, auth, config, integridad, migraciones

TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
DOMINIO = os.environ.get("EMPRESA_DOMINIO", "demo.smartopsia.com")
# Relojes de demo: uno por sucursal. El del taller va 95 s atrasado (lo detecta "Relojes y hora").
RELOJ_POR_SUCURSAL = {"Hotel Alameda Centro": "DEMO-RELOJ-01", "Taller y Almacén": "DEMO-RELOJ-02"}
ATRASO_RELOJ = {"DEMO-RELOJ-02": 95}
DISPOSITIVOS_DEMO = [
    # sn, nombre, sucursal, tipo, autorizado, horas desde el último latido (None = late solo en demo)
    ("DEMO-RELOJ-01", "Lobby de recepción", "Hotel Alameda Centro", "adms", True, None),
    ("DEMO-RELOJ-02", "Entrada del taller", "Taller y Almacén", "adms", True, None),
    ("DEMO-RELOJ-03", "Comedor de personal", "Hotel Alameda Centro", "bridge", True, 26),
    ("CKJF214560087", None, None, "adms", False, 0.02),
]
SEMANAS = 4

# Turnos: (nombre, entrada, salida, inicio_comida, fin_comida)
# Diurno 8 h, mixto 7.5 h, nocturno 7 h (límites diarios del art. 61 LFT)
HORARIOS = [
    ("Diurno", "07:00", "15:30", "11:00", "11:30"),
    ("Mixto", "14:30", "22:30", "18:00", "18:30"),
    ("Nocturno", "22:00", "05:00", None, None),
]

# Área -> (sucursal, [(nombre, puesto, turno)])
PLANTILLA = {
    "Recepción": ("Hotel Alameda Centro", [
        ("Mariana López Ortega", "Jefa de Recepción", "Diurno"),
        ("Carlos Ruiz Medina", "Recepcionista", "Diurno"),
        ("Andrea Salas Pineda", "Recepcionista", "Mixto"),
        ("Jorge Ibáñez Castro", "Recepcionista", "Mixto"),
        ("Luis Herrera Valdez", "Auditor Nocturno", "Nocturno"),
        ("Paola Núñez Rivas", "Botones", "Diurno"),
        ("Diego Campos Trejo", "Botones", "Mixto"),
    ]),
    "Ama de Llaves": ("Hotel Alameda Centro", [
        ("Rosa Martínez Aguilar", "Ama de Llaves", "Diurno"),
        ("Lucía Torres Bravo", "Camarista", "Diurno"),
        ("Verónica Mendoza Gil", "Camarista", "Diurno"),
        ("Elena Ríos Cárdenas", "Camarista", "Diurno"),
        ("Fernanda Cruz Olvera", "Camarista", "Diurno"),
        ("Teresa Vargas León", "Camarista", "Mixto"),
        ("Ana Sofía Prado Lara", "Lavandería", "Diurno"),
        ("Miguel Ángel Soto Ramos", "Mozo de Piso", "Mixto"),
    ]),
    "Alimentos y Bebidas": ("Hotel Alameda Centro", [
        ("Ricardo Fuentes Zamora", "Gerente de A&B", "Diurno"),
        ("Gabriela Ochoa Durán", "Chef", "Diurno"),
        ("Héctor Molina Sierra", "Cocinero", "Diurno"),
        ("Iván Delgado Rosas", "Cocinero", "Mixto"),
        ("Daniela Ponce Arias", "Mesera", "Diurno"),
        ("Óscar Cabrera Luna", "Mesero", "Mixto"),
        ("Karla Esquivel Mora", "Bartender", "Mixto"),
        ("Samuel Beltrán Ruiz", "Steward", "Nocturno"),
    ]),
    "Mantenimiento": ("Taller y Almacén", [
        ("Roberto Guzmán Peña", "Jefe de Mantenimiento", "Diurno"),
        ("Arturo Navarro Silva", "Técnico", "Diurno"),
        ("Emilio Cortés Rangel", "Técnico", "Mixto"),
        ("Javier Lozano Ávila", "Técnico", "Nocturno"),
        ("Alberto Ramírez Ochoa", "Jardinero", "Diurno"),
        ("Patricia Miranda Solís", "Limpieza Áreas Públicas", "Mixto"),
        ("Sergio Acosta Barrera", "Vigilante", "Nocturno"),
    ]),
}

USUARIOS = [("root", "ROOT"), ("admin", "ADMIN"), ("rrhh", "RRHH")]
SIN_DESCANSO = {"Héctor Molina Sierra"}          # trabaja 2 semanas seguidas: alerta del art. 69
DOBLE_TURNO = {"Óscar Cabrera Luna", "Arturo Navarro Silva"}  # un día de 13 h: alerta de 12 h y extra triple
SIN_ACUERDO = {"Diego Campos Trejo", "Samuel Beltrán Ruiz"}   # pendientes de firmar
ACUERDO_VIEJO = {"Teresa Vargas León"}                        # firmó con otro horario: desactualizado


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def _at(dia: date, hora: str, minutos: int = 0) -> datetime:
    """Fecha/hora del turno; si la hora es de madrugada, cae al día siguiente."""
    t = _hm(hora)
    base = datetime.combine(dia, t)
    if t < time(config.CORTE_DIA_OPERATIVO_HORA, 0):
        base += timedelta(days=1)
    return base + timedelta(minutes=minutos)


def _marcas_del_dia(rng: random.Random, dia: date, h, doble: bool) -> list:
    """[(hora, tipo)] con retardos, olvidos y horas extra realistas."""
    if not doble and rng.random() < 0.03:  # falta
        return []
    retardo = rng.choice([0] * 8 + [rng.randint(16, 45)])
    entrada = _at(dia, h.hora_entrada, retardo + rng.randint(-12, 4))
    extra = 300 if doble else rng.choice([0] * 10 + [60, 90, 120])
    salida = _at(dia, h.hora_salida, extra + rng.randint(-3, 12))
    if salida <= entrada:
        salida += timedelta(days=1)
    marcas = [(entrada, "0")]
    if h.inicio_comida and rng.random() > 0.05:
        sale = _at(dia, h.inicio_comida, rng.randint(-10, 10))
        marcas += [(sale, "2"), (sale + timedelta(minutes=rng.randint(28, 40)), "3")]
    if rng.random() > 0.04:  # a veces olvida checar la salida
        marcas.append((salida, "1"))
    return marcas


def _borrar_tenant(db):
    """Solo para demo: desactiva los triggers de solo-inserción en esta transacción (requiere superusuario)."""
    db.execute(text("SET LOCAL session_replication_role = replica"))
    t = {"t": str(TENANT_ID)}
    for sql in [
        "DELETE FROM correcciones WHERE tenant_id = :t",
        "DELETE FROM acuerdos_empleado WHERE tenant_id = :t",
        "DELETE FROM registros WHERE tenant_id = :t",
        "DELETE FROM checadas_sin_empleado WHERE tenant_id = :t",
        "UPDATE areas SET encargado_id = NULL WHERE tenant_id = :t",
        "UPDATE usuarios SET area_id = NULL WHERE tenant_id = :t",
        "DELETE FROM empleados WHERE tenant_id = :t",
        "DELETE FROM areas WHERE tenant_id = :t",
        "DELETE FROM horarios WHERE tenant_id = :t",
        "DELETE FROM comandos WHERE dispositivo_sn IN (SELECT sn FROM dispositivos WHERE tenant_id = :t) OR dispositivo_sn = 'TODOS'",
        "DELETE FROM dispositivos WHERE tenant_id = :t",
    ]:
        db.execute(text(sql), t)
    db.commit()


def seed_db(reset: bool = False):
    db = database.SessionLocal()
    rng = random.Random(42)
    try:
        tenant = db.get(models.Tenant, TENANT_ID)
        if not tenant:
            tenant = models.Tenant(id=TENANT_ID, nombre=config.EMPRESA_NOMBRE, activo=True)
            db.add(tenant)
        else:
            tenant.nombre = config.EMPRESA_NOMBRE
        db.commit()

        if reset:
            _borrar_tenant(db)
            print("Datos de demo borrados")

        pwd = os.environ.get("SEED_ADMIN_PASSWORD", "demo1234")
        usuarios = {}
        for email, rol in USUARIOS:
            u = db.query(models.Usuario).filter(models.Usuario.email == email).first()
            if not u:
                u = models.Usuario(tenant_id=TENANT_ID, email=email, hashed_password=auth.get_password_hash(pwd), rol=rol)
                db.add(u)
            else:
                u.hashed_password = auth.get_password_hash(pwd)
            usuarios[email] = u
        db.commit()

        if db.query(models.Empleado).filter(models.Empleado.tenant_id == TENANT_ID).count():
            print("Ya hay empleados; no genero más (usa --reset para regenerar)")
            return

        horarios = {}
        for nombre, ent, sal, ic, fc in HORARIOS:
            h = models.Horario(tenant_id=TENANT_ID, nombre=nombre, hora_entrada=ent, hora_salida=sal,
                               tolerancia_entrada=15, inicio_comida=ic, fin_comida=fc)
            db.add(h)
            horarios[nombre] = h
        db.commit()

        ahora = integridad.ahora_servidor()
        hoy = ahora.date()
        inicio = hoy - timedelta(weeks=SEMANAS)
        dia_sin_internet = hoy - timedelta(days=9)
        id_reloj = 101
        crudas = []  # (empleado, hora_dispositivo, tipo, hora_servidor)
        empleados = []
        for nombre_area, (sucursal, plantilla) in PLANTILLA.items():
            slug = nombre_area.lower().replace(" ", "").replace("ó", "o").replace("&", "")
            area = models.Area(tenant_id=TENANT_ID, nombre_area=nombre_area, sucursal=sucursal,
                               correo_responsable=f"{slug}@{DOMINIO}")
            db.add(area)
            db.commit()
            for i, (nombre, puesto, turno) in enumerate(plantilla):
                emp = models.Empleado(tenant_id=TENANT_ID, area_id=area.id, horario_id=horarios[turno].id,
                                      id_reloj=str(id_reloj), nombre_completo=nombre, puesto=puesto)
                id_reloj += 1
                db.add(emp)
                db.commit()
                empleados.append(emp)
                if i == 0:
                    area.encargado_id = emp.id
                descanso = rng.randint(0, 6)
                if nombre in DOBLE_TURNO:  # el día doble nunca cae en descanso
                    dia_doble = hoy - timedelta(days=5 + i % 3)
                    descanso = (dia_doble.weekday() + 3) % 7
                if nombre not in DOBLE_TURNO:
                    dia_doble = None
                dia = inicio
                while dia <= hoy:  # incluye hoy hasta la hora actual (gente "en turno")
                    semana_sin_descanso = nombre in SIN_DESCANSO and (hoy - dia).days in range(8, 22)
                    if dia.weekday() != descanso or semana_sin_descanso:
                        for ts, tipo in _marcas_del_dia(rng, dia, horarios[turno], dia == dia_doble):
                            if dia == hoy and ts > ahora:
                                continue  # aún no pasa: deja la entrada sin salida (sigue en turno)
                            if nombre_area == "Mantenimiento" and dia == dia_sin_internet and ts.hour < 19:
                                # El reloj se quedó sin internet: todo llega de golpe a las 19:05
                                srv = datetime.combine(dia, time(19, 5)) + timedelta(seconds=rng.randint(0, 40))
                            else:
                                srv = ts + timedelta(seconds=rng.randint(1, 20))
                            sn = RELOJ_POR_SUCURSAL[sucursal]
                            hora_reloj = ts - timedelta(seconds=ATRASO_RELOJ.get(sn, 0))
                            crudas.append((emp, hora_reloj, tipo, srv, sn))
                    dia += timedelta(days=1)
        db.commit()

        # Cadena de integridad en orden de llegada al servidor (como pasaría en la vida real)
        crudas.sort(key=lambda x: x[3])
        _dispositivos(db, hoy)
        secuencias = [s for (s,) in db.execute(text(
            "SELECT nextval('registros_secuencia_seq') FROM generate_series(1, :n)"), {"n": len(crudas)})]
        anterior = integridad.GENESIS
        por_empleado = {}
        for (emp, ts, tipo, srv, sn), sec in zip(crudas, secuencias):
            oficial, desfase, diferida = integridad.hora_oficial(ts, srv, "reloj")
            r = models.Registro(id=uuid.uuid4(), tenant_id=TENANT_ID, empleado_id=emp.id, timestamp_checada=oficial,
                                tipo_registro=tipo, dispositivo_sn=sn, hora_dispositivo=ts, hora_servidor=srv,
                                desfase_segundos=desfase, diferida=diferida, origen="reloj",
                                payload_crudo=f"{emp.id_reloj}\t{ts:%Y-%m-%d %H:%M:%S}\t{tipo}\t1\t0", secuencia=sec)
            r.hash_anterior = anterior
            r.hash = integridad.calcular_hash(anterior, r)
            anterior = r.hash
            db.add(r)
            por_empleado.setdefault(emp.id, []).append(r)
        db.commit()

        _correcciones_de_ejemplo(db, rng, empleados, por_empleado, usuarios, hoy)
        _acuerdos(db, empleados, usuarios["rrhh"], inicio)

        n = db.query(models.Registro).filter(models.Registro.tenant_id == TENANT_ID).count()
        print(f"Demo lista: {config.EMPRESA_NOMBRE}, {len(PLANTILLA)} áreas, {len(empleados)} empleados, "
              f"{n} checadas en {SEMANAS} semanas")
    finally:
        db.close()


def _dispositivos(db, hoy):
    ahora = integridad.ahora_servidor()
    for sn, nombre, sucursal, tipo, autorizado, horas in DISPOSITIVOS_DEMO:
        if db.query(models.Dispositivo).filter(models.Dispositivo.sn == sn).first():
            continue
        latido = ahora - timedelta(hours=horas) if horas is not None else ahora
        db.add(models.Dispositivo(
            tenant_id=TENANT_ID, sn=sn, nombre=nombre, sucursal=sucursal, tipo=tipo, autorizado=autorizado,
            creado_en=ahora - timedelta(days=0 if not autorizado else SEMANAS * 7 + 3), ultima_conexion=latido,
            ultima_checada=latido if autorizado else None, ip=f"192.168.10.{20 + len(sn) % 7}",
            info="ZKTeco SpeedFace-V5L · ver 3.1.2" if tipo == "adms" else "ZKTeco K40 (bridge pyzk)",
            desfase_estimado_seg=-3 if sn == "DEMO-RELOJ-03" else None))
    db.commit()


def _correcciones_de_ejemplo(db, rng, empleados, por_empleado, usuarios, hoy):
    """Unas cuantas correcciones como las haría RH, con motivo y autorizante."""
    from app import cumplimiento  # noqa: F401  (mismas reglas que la API)
    rrhh, admin = usuarios["rrhh"], usuarios["admin"]
    hechas = 0
    # 1. Salidas olvidadas: alta de checada con motivo
    for emp in empleados:
        if hechas >= 4:
            break
        regs = sorted(por_empleado.get(emp.id, []), key=lambda r: r.timestamp_checada)
        for i, r in enumerate(regs):
            dia_ok = (hoy - r.timestamp_checada.date()).days > 3
            siguiente = regs[i + 1] if i + 1 < len(regs) else None
            if dia_ok and r.tipo_registro == "3" and (not siguiente or siguiente.tipo_registro == "0"):
                h = emp.horario
                sal = datetime.combine(r.timestamp_checada.date(), _hm(h.hora_salida))
                if sal <= r.timestamp_checada:
                    sal += timedelta(days=1)
                nuevo = integridad.registrar_checada(db, emp, None, "1", None, "correccion",
                                                     payload_crudo=json.dumps({"alta": True}), oficial_forzada=sal,
                                                     hora_srv=sal + timedelta(days=1, hours=2))
                db.add(models.Correccion(tenant_id=TENANT_ID, empleado_id=emp.id, accion="ALTA", registro_nuevo_id=nuevo.id,
                                         valor_nuevo=sal, tipo_nuevo="1",
                                         motivo="El trabajador olvidó checar su salida; su jefe de área confirma la hora por bitácora de turno.",
                                         autorizado_por=rrhh.id, fecha=sal + timedelta(days=1, hours=2)))
                hechas += 1
                break
    # 2. Una entrada corregida (el reloj leyó mal la huella y checó tarde)
    emp = empleados[1]
    r = next(x for x in sorted(por_empleado[emp.id], key=lambda x: x.timestamp_checada) if x.tipo_registro == "0"
             and (hoy - x.timestamp_checada.date()).days > 5)
    nueva_hora = r.timestamp_checada - timedelta(minutes=18)
    nuevo = integridad.registrar_checada(db, emp, None, "0", r.dispositivo_sn, "correccion",
                                         payload_crudo=json.dumps({"corrige": str(r.id)}), oficial_forzada=nueva_hora,
                                         hora_srv=r.timestamp_checada + timedelta(hours=3))
    db.add(models.Correccion(tenant_id=TENANT_ID, empleado_id=emp.id, accion="MODIFICA", registro_original_id=r.id,
                             registro_nuevo_id=nuevo.id, valor_anterior=r.timestamp_checada, tipo_anterior="0",
                             valor_nuevo=nueva_hora, tipo_nuevo="0",
                             motivo="El lector no reconoció la huella; llegó a tiempo según la cámara de acceso y la firma en recepción.",
                             autorizado_por=admin.id, fecha=r.timestamp_checada + timedelta(hours=3)))
    db.commit()
    print(f"Correcciones de ejemplo: {hechas + 1}")


def _acuerdos(db, empleados, rrhh, inicio):
    from app import cumplimiento
    for emp in empleados:
        if emp.nombre_completo in SIN_ACUERDO:
            continue
        cuando = datetime.combine(inicio - timedelta(days=3), time(10, 0)) + timedelta(minutes=int(emp.id_reloj))
        acuerdo, ver_a, aviso, ver_p = cumplimiento._textos(emp, "ACUSE", cuando)
        snapshot = integridad.horario_snapshot(emp.horario)
        if emp.nombre_completo in ACUERDO_VIEJO:
            viejo = json.loads(snapshot)
            viejo["hora_entrada"], viejo["hora_salida"] = "07:00", "15:30"
            snapshot = json.dumps(viejo, ensure_ascii=False, sort_keys=True)
        texto = acuerdo + "\n\n" + aviso
        db.add(models.AcuerdoEmpleado(
            tenant_id=TENANT_ID, empleado_id=emp.id, version_acuerdo=ver_a, texto=texto,
            texto_hash=hashlib.sha256(texto.encode("utf-8")).hexdigest(), horario_snapshot=snapshot, medio="ACUSE",
            evidencia=f"ACUSE-{cuando:%Y%m%d}-{emp.id_reloj}", version_aviso=ver_p, acepta_aviso_privacidad=True,
            acepta_biometria=True, aceptado_en=cuando, ip="10.0.0.20", user_agent="seed demo", registrado_por=rrhh.id))
    db.commit()


def init_db():
    """Arranque de una instalación real: crea la empresa (EMPRESA_NOMBRE) y un único administrador
    (ADMIN_EMAIL + SEED_ADMIN_PASSWORD). No genera datos de demo. Idempotente: si el admin ya existe, no lo toca."""
    email = os.environ.get("ADMIN_EMAIL", "admin").strip()
    pwd = os.environ.get("SEED_ADMIN_PASSWORD")
    if not pwd:
        raise SystemExit("Define SEED_ADMIN_PASSWORD (y ADMIN_EMAIL) para crear el primer administrador")
    db = database.SessionLocal()
    try:
        tenant = db.get(models.Tenant, TENANT_ID)
        if not tenant:
            db.add(models.Tenant(id=TENANT_ID, nombre=config.EMPRESA_NOMBRE, activo=True))
        else:
            tenant.nombre = config.EMPRESA_NOMBRE
        if not db.query(models.Usuario).filter(models.Usuario.email == email).first():
            db.add(models.Usuario(tenant_id=TENANT_ID, email=email, hashed_password=auth.get_password_hash(pwd), rol="ROOT"))
            print(f"Administrador creado: {email}")
        else:
            print(f"El administrador {email} ya existe; no lo modifico")
        db.commit()
        print(f"Instalación lista para {config.EMPRESA_NOMBRE}")
    finally:
        db.close()


if __name__ == "__main__":
    models.Base.metadata.create_all(bind=database.engine)
    migraciones.migrar(database.engine)
    if "--init" in sys.argv:
        init_db()
    else:
        seed_db(reset="--reset" in sys.argv)

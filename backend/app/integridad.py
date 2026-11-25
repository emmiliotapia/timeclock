"""Integridad de las checadas (S03): hora oficial, cadena de hashes y vigencia.

Reglas:
- La checada cruda nunca se modifica ni se borra (trigger en la base).
- Cada checada guarda la hora del dispositivo y la del servidor. La oficial es la
  del servidor, salvo que llegue con más de UMBRAL_DESFASE_MIN de retraso (el reloj
  estuvo sin internet). En ese caso se usa la del dispositivo y queda `diferida`.
- Cada checada encadena el hash de la anterior del mismo tenant (orden `secuencia`).
- Las checadas "vigentes" son las que ninguna corrección ha reemplazado o anulado.
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import models, config

GENESIS = "0" * 64


def ahora_servidor() -> datetime:
    """Hora del servidor (reloj del sistema, sincronizado por NTP) en la zona del centro de trabajo, sin tzinfo."""
    return datetime.now(timezone.utc).astimezone(ZoneInfo(config.ZONA_HORARIA)).replace(tzinfo=None)


def _iso(dt: Optional[datetime]) -> str:
    return dt.isoformat(timespec="seconds") if dt else ""


def calcular_hash(hash_anterior: str, r) -> str:
    """Hash SHA-256 de los campos que dan valor probatorio a la checada."""
    campos = [
        hash_anterior or GENESIS,
        str(r.secuencia),
        str(r.id),
        str(r.tenant_id),
        str(r.empleado_id),
        _iso(r.timestamp_checada),
        _iso(r.hora_dispositivo),
        _iso(r.hora_servidor),
        r.tipo_registro or "",
        r.dispositivo_sn or "",
        r.origen or "",
        r.payload_crudo or "",
    ]
    return hashlib.sha256("|".join(campos).encode("utf-8")).hexdigest()


def hora_oficial(hora_dispositivo: Optional[datetime], hora_srv: datetime, origen: str):
    """Devuelve (oficial, desfase_segundos, diferida)."""
    if hora_dispositivo is None or origen in ("kiosco", "correccion"):
        return hora_srv, 0 if hora_dispositivo is None else int((hora_srv - hora_dispositivo).total_seconds()), False
    desfase = int((hora_srv - hora_dispositivo).total_seconds())
    if config.FUENTE_HORA == "dispositivo":
        return hora_dispositivo, desfase, False
    if abs(desfase) > config.UMBRAL_DESFASE_MIN * 60:
        return hora_dispositivo, desfase, True
    return hora_srv, desfase, False


def _bloquear_cadena(db: Session, tenant_id):
    """Serializa las inserciones del mismo tenant para que la cadena no se bifurque."""
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:t))"), {"t": str(tenant_id)})


def _ultimo_hash(db: Session, tenant_id) -> str:
    ultimo = (
        db.query(models.Registro.hash)
        .filter(models.Registro.tenant_id == tenant_id, models.Registro.hash.isnot(None))
        .order_by(models.Registro.secuencia.desc())
        .first()
    )
    return ultimo[0] if ultimo else GENESIS


def _siguiente_secuencia(db: Session) -> int:
    return db.execute(text("SELECT nextval('registros_secuencia_seq')")).scalar()


def registrar_checada(
    db: Session,
    empleado: models.Empleado,
    hora_dispositivo: Optional[datetime],
    tipo_registro: str,
    dispositivo_sn: Optional[str],
    origen: str,
    payload_crudo: Optional[str] = None,
    hora_srv: Optional[datetime] = None,
    oficial_forzada: Optional[datetime] = None,
) -> Optional[models.Registro]:
    """Inserta una checada encadenada. Devuelve None si es duplicada (mismo empleado y misma hora del dispositivo).

    No hace commit: el llamador decide (así una corrección y su checada nueva entran juntas).
    """
    _bloquear_cadena(db, empleado.tenant_id)

    if hora_dispositivo is not None:
        dup = db.query(models.Registro.id).filter(
            models.Registro.empleado_id == empleado.id,
            models.Registro.hora_dispositivo == hora_dispositivo,
        ).first()
        if dup:
            return None

    hora_srv = hora_srv or ahora_servidor()
    oficial, desfase, diferida = hora_oficial(hora_dispositivo, hora_srv, origen)
    if oficial_forzada is not None:  # corrección autorizada: cuenta la hora que autorizó RH
        oficial = oficial_forzada
    reg = models.Registro(
        tenant_id=empleado.tenant_id,
        empleado_id=empleado.id,
        timestamp_checada=oficial,
        tipo_registro=tipo_registro,
        dispositivo_sn=dispositivo_sn,
        hora_dispositivo=hora_dispositivo,
        hora_servidor=hora_srv,
        desfase_segundos=desfase,
        diferida=diferida,
        origen=origen,
        payload_crudo=payload_crudo,
    )
    reg.id = uuid.uuid4()
    reg.secuencia = _siguiente_secuencia(db)
    reg.hash_anterior = _ultimo_hash(db, empleado.tenant_id)
    reg.hash = calcular_hash(reg.hash_anterior, reg)
    db.add(reg)
    db.flush()
    return reg


def recibir_checada_de_reloj(db: Session, tenant_id, id_reloj: str, hora_dispositivo: datetime, tipo_registro: str,
                             dispositivo_sn: str, origen: str, payload_crudo: str, hora_srv: datetime):
    """Checada que llega de un reloj (ADMS o bridge). Si el número no tiene empleado activo no se tira:
    el reloj ya la borró de su memoria, así que se guarda en checadas_sin_empleado para reprocesarla."""
    empleado = db.query(models.Empleado).filter(models.Empleado.tenant_id == tenant_id,
                                                models.Empleado.id_reloj == id_reloj).first()
    if empleado and empleado.activo:
        return registrar_checada(db, empleado, hora_dispositivo, tipo_registro, dispositivo_sn, origen,
                                 payload_crudo=payload_crudo, hora_srv=hora_srv)
    db.add(models.ChecadaSinEmpleado(tenant_id=tenant_id, id_reloj=id_reloj, hora_dispositivo=hora_dispositivo,
                                     tipo_registro=tipo_registro, dispositivo_sn=dispositivo_sn, origen=origen,
                                     payload_crudo=payload_crudo, recibido_en=hora_srv))
    print(f"[checadas] Número {id_reloj} sin empleado activo: checada guardada para reprocesar")
    return None


def reprocesar_sin_empleado(db: Session, empleado: models.Empleado) -> int:
    """Pasa a la cadena las checadas guardadas de este número. Repetirlo no duplica: registrar_checada
    descarta la misma hora del reloj. La hora del servidor es la de llegada original. No hace commit."""
    if not empleado.activo:
        return 0
    filas = (db.query(models.ChecadaSinEmpleado)
             .filter(models.ChecadaSinEmpleado.tenant_id == empleado.tenant_id,
                     models.ChecadaSinEmpleado.id_reloj == empleado.id_reloj)
             .order_by(models.ChecadaSinEmpleado.hora_dispositivo).all())
    n = 0
    for f in filas:
        if registrar_checada(db, empleado, f.hora_dispositivo, f.tipo_registro or "0", f.dispositivo_sn, f.origen,
                             payload_crudo=f.payload_crudo, hora_srv=f.recibido_en):
            n += 1
    return n


def ids_reemplazados(db: Session, tenant_id):
    """Subconsulta con los ids de checadas que una corrección modificó o anuló."""
    return (
        db.query(models.Correccion.registro_original_id)
        .filter(models.Correccion.tenant_id == tenant_id, models.Correccion.registro_original_id.isnot(None))
        .subquery()
    )


def solo_vigentes(query, db: Session, tenant_id):
    """Filtra una consulta de Registro para dejar solo las checadas vigentes."""
    return query.filter(~models.Registro.id.in_(db.query(ids_reemplazados(db, tenant_id))))


def verificar_cadena(db: Session, tenant_id) -> dict:
    """Recalcula la cadena completa del tenant. Detecta filas alteradas, borradas o insertadas por fuera."""
    filas = (
        db.query(models.Registro)
        .filter(models.Registro.tenant_id == tenant_id)
        .order_by(models.Registro.secuencia.asc())
        .yield_per(1000)
    )
    return verificar_filas(filas)


def verificar_filas(filas) -> dict:
    """Recorre las checadas en orden de secuencia y comprueba cada eslabón y cada hash."""
    anterior = GENESIS
    total = 0
    for r in filas:
        total += 1
        if r.hash_anterior != anterior:
            return {"integra": False, "total": total, "secuencia": r.secuencia,
                    "problema": "Falta una checada o se cambió el orden (el eslabón anterior no coincide)"}
        if calcular_hash(anterior, r) != r.hash:
            return {"integra": False, "total": total, "secuencia": r.secuencia,
                    "problema": "Los datos de esta checada no coinciden con su hash (fue alterada)"}
        anterior = r.hash
    return {"integra": True, "total": total, "ultimo_hash": anterior, "verificado_en": _iso(ahora_servidor())}


def horario_snapshot(h: Optional[models.Horario]) -> str:
    if not h:
        return json.dumps(None)
    return json.dumps({
        "nombre": h.nombre, "hora_entrada": h.hora_entrada, "hora_salida": h.hora_salida,
        "tolerancia_entrada": h.tolerancia_entrada, "inicio_comida": h.inicio_comida, "fin_comida": h.fin_comida,
    }, ensure_ascii=False, sort_keys=True)

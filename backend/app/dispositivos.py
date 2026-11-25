"""Relojes checadores y hora del servidor (instalación en sitio).

- Cada reloj se da de alta solo al primer contacto y espera autorización.
- Se lleva su último latido, su última checada y cuánto se desvía su hora de la del servidor.
- La hora del servidor se compara contra NTP cada NTP_INTERVALO_MIN y el resultado queda
  en una bitácora de solo inserción (revisiones_hora): es la evidencia de que la hora oficial
  de las checadas era correcta.
"""
import re
import socket
import struct
import threading
import time as _time
import uuid
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import models, database, auth, config, integridad

router = APIRouter(prefix="/api", tags=["relojes y hora"])

# En modo demo estos relojes "laten" solos para que el visitante los vea en línea.
DEMO_LATIDO = {"DEMO-RELOJ-01", "DEMO-RELOJ-02"}
ROLES_ADMIN = ("ROOT", "ADMIN")
ROLES_VER = ("ROOT", "ADMIN", "RRHH")
KIOSCO_SN = "KIOSCO-WEB"


get_db = database.get_db


# ---------------------------------------------------------------- alta y latidos

def tenant_por_defecto(db: Session):
    """Una instalación en sitio atiende a una empresa: la primera activa."""
    t = db.query(models.Tenant).filter(models.Tenant.activo == True).order_by(models.Tenant.nombre).first()
    if not t:
        raise HTTPException(503, "Sin empresa configurada")
    return t


def registrar_contacto(db: Session, sn: str, tipo: str, ip: Optional[str] = None, info: Optional[str] = None,
                       checada: bool = False) -> Optional[models.Dispositivo]:
    """Da de alta el reloj si es nuevo y anota su latido. No hace commit."""
    if not sn:
        return None
    ahora = integridad.ahora_servidor()
    d = db.query(models.Dispositivo).filter(models.Dispositivo.sn == sn).first()
    if not d:
        d = models.Dispositivo(
            tenant_id=tenant_por_defecto(db).id, sn=sn, tipo=tipo, creado_en=ahora,
            autorizado=sn in config.DISPOSITIVOS_PERMITIDOS or config.ACEPTAR_DISPOSITIVOS_NUEVOS or tipo == "kiosco",
            nombre="Kiosco web" if tipo == "kiosco" else None,
        )
        db.add(d)
        print(f"[dispositivos] Nuevo reloj SN={sn} tipo={tipo} autorizado={d.autorizado}")
    d.ultima_conexion = ahora
    if ip:
        d.ip = ip
    if info:
        d.info = info[:250]
    if checada:
        d.ultima_checada = ahora
    db.flush()
    return d


def acepta_checadas(d: Optional[models.Dispositivo]) -> bool:
    return bool(d and d.autorizado and d.activo)


def estimar_desfase(db: Session, d: models.Dispositivo) -> Optional[int]:
    """Desfase del reloj a partir de sus checadas recientes que llegaron a tiempo.
    Cada desfase = (hora de llegada) - (hora del reloj) = error del reloj + retraso de red.
    El retraso de red solo suma, así que el mínimo es la mejor estimación del error del reloj.
    Solo cuenta checadas posteriores al último ajuste de hora (las anteriores ya no reflejan el reloj)."""
    desde = integridad.ahora_servidor() - timedelta(days=7)
    if d.ultimo_ajuste_hora and d.ultimo_ajuste_hora > desde:
        desde = d.ultimo_ajuste_hora
    r = db.execute(text("""
        SELECT MIN(desfase_segundos) FROM (
            SELECT desfase_segundos FROM registros
            WHERE dispositivo_sn = :sn AND origen IN ('reloj', 'bridge') AND NOT COALESCE(diferida, FALSE)
              AND hora_servidor >= :desde AND desfase_segundos IS NOT NULL
            ORDER BY hora_servidor DESC LIMIT 30) x"""),
        {"sn": d.sn, "desde": desde}).scalar()
    return int(r) if r is not None else None


def estado_de(d: models.Dispositivo, ahora: datetime) -> str:
    if not d.activo:
        return "baja"
    if not d.autorizado:
        return "pendiente"
    if d.tipo == "kiosco":
        return "en_linea"
    if not d.ultima_conexion or ahora - d.ultima_conexion > timedelta(minutes=config.DISPOSITIVO_SIN_CONEXION_MIN):
        return "sin_conexion"
    return "en_linea"


def _offset_zona() -> str:
    seg = int(datetime.now(ZoneInfo(config.ZONA_HORARIA)).utcoffset().total_seconds())
    signo = "+" if seg >= 0 else "-"
    hh, mm = divmod(abs(seg) // 60, 60)
    return f"{signo}{hh:02d}:{mm:02d}"


def _zk_timestamp(dt: datetime) -> int:
    dias = (dt.year - 2000) * 12 * 31 + (dt.month - 1) * 31 + (dt.day - 1)
    return dias * 86400 + dt.hour * 3600 + dt.minute * 60 + dt.second


# El reloj recoge sus comandos en su siguiente consulta (15–30 s después). Si la hora se fijara al encolar,
# el reloj quedaría atrasado ese tiempo; por eso se guarda este marcador y se pone la hora al entregarlo.
HORA_AL_ENTREGAR = "AHORA"


def preparar_comando(comando: str) -> str:
    return comando.replace(f"DateTime={HORA_AL_ENTREGAR}", f"DateTime={_zk_timestamp(integridad.ahora_servidor())}")


def encolar_comando(db: Session, tenant_id, sn: str, comando: str) -> int:
    """Encola un comando ADMS. "TODOS" se reparte en uno por reloj autorizado de la empresa:
    un solo comando compartido lo marcaba ejecutado el primer reloj y los demás nunca lo recibían."""
    if sn != "TODOS":
        db.add(models.Comando(dispositivo_sn=sn, comando=comando))
        return 1
    sns = [s for (s,) in db.query(models.Dispositivo.sn).filter(
        models.Dispositivo.tenant_id == tenant_id, models.Dispositivo.tipo == "adms",
        models.Dispositivo.autorizado == True, models.Dispositivo.activo == True).all()]
    for s in sns:
        db.add(models.Comando(dispositivo_sn=s, comando=comando))
    return len(sns)


def encolar_ajuste_hora(db: Session, d: models.Dispositivo, motivo: str):
    """ADMS: comando SET OPTIONS con la hora del servidor. Bridge: bandera que se atiende en el próximo sync."""
    ahora = integridad.ahora_servidor()
    if d.tipo == "adms":
        pendiente = db.query(models.Comando).filter(models.Comando.dispositivo_sn == d.sn, models.Comando.ejecutado == False,
                                                    models.Comando.comando.like("SET OPTIONS DateTime=%")).first()
        if not pendiente:
            db.add(models.Comando(dispositivo_sn=d.sn,
                                  comando=f"SET OPTIONS DateTime={HORA_AL_ENTREGAR},TimeZone={_offset_zona()}"))
    elif d.tipo == "bridge":
        d.ajuste_pendiente = True
    d.ultimo_ajuste_hora = ahora
    print(f"[dispositivos] Ajuste de hora para {d.sn}: {motivo}")


def quiza_ajustar_hora(db: Session, d: models.Dispositivo):
    """Ajuste automático si el reloj se desvía más del umbral (como mucho cada 6 h por reloj)."""
    if not (config.AJUSTE_HORA_AUTOMATICO and acepta_checadas(d)) or d.desfase_estimado_seg is None:
        return
    if abs(d.desfase_estimado_seg) < config.UMBRAL_RELOJ_SEG:
        return
    if d.ultimo_ajuste_hora and integridad.ahora_servidor() - d.ultimo_ajuste_hora < timedelta(hours=6):
        return
    encolar_ajuste_hora(db, d, f"automático, desfase {d.desfase_estimado_seg} s")


# ---------------------------------------------------------------- NTP

def consultar_ntp(servidor: str, timeout: float = 2.0):
    """Consulta SNTP (RFC 4330) sin dependencias. Devuelve (offset_ms, rtt_ms):
    offset positivo = el reloj del servidor va atrasado respecto a NTP."""
    paquete = b"\x23" + 47 * b"\0"  # LI=0, versión 4, modo cliente
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        t1 = _time.time()
        s.sendto(paquete, (servidor, 123))
        datos, _ = s.recvfrom(1024)
        t4 = _time.time()
    if len(datos) < 48:
        raise ValueError("respuesta NTP incompleta")
    estrato = datos[1]
    if estrato == 0:
        raise ValueError("el servidor NTP no está sincronizado (kiss-o'-death)")
    def ts(off):
        seg, frac = struct.unpack("!II", datos[off:off + 8])
        return seg - 2208988800 + frac / 2**32
    t2, t3 = ts(32), ts(40)
    offset = ((t2 - t1) + (t3 - t4)) / 2
    rtt = (t4 - t1) - (t3 - t2)
    return round(offset * 1000), round(rtt * 1000)


AJUSTE_NTP = "ntp_servidores"
_SERVIDOR_VALIDO = re.compile(r"^[A-Za-z0-9.\-:]{1,253}$")  # IPv4, IPv6 o nombre (sin espacios ni rutas)


def servidores_ntp(db: Session) -> list:
    """Los de la pantalla si se guardaron; si no, los del .env."""
    a = db.get(models.Ajuste, AJUSTE_NTP)
    return a.valor.split(",") if a and a.valor else config.NTP_SERVIDORES


def validar_servidores(texto: str) -> list:
    lista = [s for s in re.split(r"[,\s]+", texto or "") if s]
    if not 1 <= len(lista) <= 3 or not all(_SERVIDOR_VALIDO.match(s) for s in lista):
        raise HTTPException(422, "Escribe de 1 a 3 servidores NTP (IP o nombre), separados por coma")
    return lista


def probar_servidores(lista: list) -> list:
    out = []
    for srv in lista:
        try:
            off, rtt = consultar_ntp(srv)
            out.append({"servidor": srv, "responde": True, "offset_ms": off, "rtt_ms": rtt})
        except Exception as e:  # noqa: BLE001 — se informa cualquier fallo de red
            out.append({"servidor": srv, "responde": False, "error": str(e) or e.__class__.__name__})
    return out


def revisar_hora(db: Session) -> models.RevisionHora:
    ahora = integridad.ahora_servidor()
    errores = []
    servidores = servidores_ntp(db)
    for srv in servidores:
        try:
            off, rtt = consultar_ntp(srv)
            estado = "ok" if abs(off) <= config.NTP_UMBRAL_MS else "desfasado"
            rev = models.RevisionHora(fecha=ahora, servidor_ntp=srv, offset_ms=off, rtt_ms=rtt, estado=estado)
            break
        except Exception as e:  # noqa: BLE001 — cualquier fallo de red cuenta como "sin respuesta"
            errores.append(f"{srv}: {e}")
    else:
        rev = models.RevisionHora(fecha=ahora, servidor_ntp=",".join(servidores), estado="sin_respuesta",
                                  detalle="; ".join(errores)[:250])
    db.add(rev)
    db.commit()
    if rev.estado != "ok":
        print(f"[hora] {rev.estado}: offset={rev.offset_ms} ms {rev.detalle or ''}")
    return rev


# ---------------------------------------------------------------- monitor

def _ciclo_monitor():
    ultima_ntp = 0.0
    while True:
        db = database.SessionLocal()
        try:
            if _time.time() - ultima_ntp >= config.NTP_INTERVALO_MIN * 60:
                revisar_hora(db)
                ultima_ntp = _time.time()
            ahora = integridad.ahora_servidor()
            for d in db.query(models.Dispositivo).filter(models.Dispositivo.activo == True,
                                                          models.Dispositivo.tipo != "kiosco").all():
                if config.MODO_DEMO and d.sn in DEMO_LATIDO:
                    d.ultima_conexion = ahora
                if not d.desfase_medido_en or ahora - d.desfase_medido_en > timedelta(minutes=10):
                    est = estimar_desfase(db, d)
                    if est is not None or d.tipo == "adms":
                        d.desfase_estimado_seg = est if est is not None else d.desfase_estimado_seg
                        d.desfase_medido_en = ahora
                    quiza_ajustar_hora(db, d)
            db.commit()
        except Exception as e:  # noqa: BLE001 — el monitor nunca debe tumbar la app
            db.rollback()
            print(f"[monitor] {e}")
        finally:
            db.close()
        _time.sleep(60)


def iniciar_monitor():
    db = database.SessionLocal()
    try:
        if config.DISPOSITIVOS_PERMITIDOS:
            t = db.query(models.Tenant).filter(models.Tenant.activo == True).order_by(models.Tenant.nombre).first()
            for sn in config.DISPOSITIVOS_PERMITIDOS:
                d = db.query(models.Dispositivo).filter(models.Dispositivo.sn == sn).first()
                if not d and t:
                    db.add(models.Dispositivo(tenant_id=t.id, sn=sn, tipo="adms", autorizado=True,
                                              creado_en=integridad.ahora_servidor()))
                elif d and not d.autorizado:
                    d.autorizado = True
            db.commit()
    finally:
        db.close()
    threading.Thread(target=_ciclo_monitor, daemon=True, name="monitor-relojes").start()


# ---------------------------------------------------------------- API

def _fmt(dt):
    return dt.isoformat() if dt else None


def _dispositivo_out(d: models.Dispositivo, ahora: datetime, pendientes: set):
    return {
        "id": str(d.id), "sn": d.sn, "nombre": d.nombre, "sucursal": d.sucursal, "tipo": d.tipo,
        "autorizado": d.autorizado, "activo": d.activo, "estado": estado_de(d, ahora),
        "creado_en": _fmt(d.creado_en), "ultima_conexion": _fmt(d.ultima_conexion), "ultima_checada": _fmt(d.ultima_checada),
        "ip": d.ip, "info": d.info, "desfase_seg": d.desfase_estimado_seg, "desfase_medido_en": _fmt(d.desfase_medido_en),
        "ultimo_ajuste_hora": _fmt(d.ultimo_ajuste_hora),
        "ajuste_en_espera": d.sn in pendientes or bool(d.ajuste_pendiente),
    }


def _alertas(rev, disps, ahora):
    al = []
    if not rev:
        al.append({"nivel": "ambar", "texto": "Aún no se ha revisado la hora del servidor contra NTP."})
    elif rev.estado == "sin_respuesta":
        al.append({"nivel": "ambar", "texto": "No responde ningún servidor NTP: no se puede comprobar que la hora del servidor sea correcta."})
    elif rev.estado == "desfasado":
        al.append({"nivel": "rojo", "texto": f"La hora del servidor está desfasada {abs(rev.offset_ms) / 1000:.1f} s respecto a NTP."})
    if rev and ahora - rev.fecha > timedelta(minutes=config.NTP_INTERVALO_MIN * 3):
        al.append({"nivel": "ambar", "texto": "La última revisión de hora es antigua: revisa que el servicio siga corriendo."})
    for d in disps:
        nombre = d["nombre"] or d["sn"]
        if d["estado"] == "pendiente":
            al.append({"nivel": "ambar", "texto": f"Reloj nuevo sin autorizar: {d['sn']}. Sus checadas se quedan en el reloj hasta que lo autorices."})
        elif d["estado"] == "sin_conexion":
            desde = datetime.fromisoformat(d["ultima_conexion"]).strftime("el %d/%m a las %H:%M") if d["ultima_conexion"] else "que se dio de alta"
            al.append({"nivel": "rojo", "texto": f"{nombre} no se comunica desde {desde}. Sus checadas se guardan en el reloj; revisa la corriente y la red."})
        if d["estado"] == "en_linea" and d["desfase_seg"] is not None and abs(d["desfase_seg"]) >= config.UMBRAL_RELOJ_SEG:
            sentido = "atrasado" if d["desfase_seg"] > 0 else "adelantado"
            extra = " Ajuste enviado, esperando al reloj." if d["ajuste_en_espera"] else ""
            al.append({"nivel": "ambar", "texto": f"{nombre} va {sentido} {abs(d['desfase_seg'])} s.{extra}"})
    return al


@router.get("/sistema/estado")
def estado_sistema(db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    if user.rol not in ROLES_VER:
        raise HTTPException(403, "No autorizado")
    ahora = integridad.ahora_servidor()
    rev = db.query(models.RevisionHora).order_by(models.RevisionHora.fecha.desc()).first()
    historial = (db.query(models.RevisionHora).filter(models.RevisionHora.fecha >= ahora - timedelta(hours=24))
                 .order_by(models.RevisionHora.fecha).all())
    pendientes = {sn for (sn,) in db.query(models.Comando.dispositivo_sn).filter(
        models.Comando.ejecutado == False, models.Comando.comando.like("SET OPTIONS DateTime=%")).all()}
    disps = [_dispositivo_out(d, ahora, pendientes) for d in db.query(models.Dispositivo)
             .filter(models.Dispositivo.tenant_id == user.tenant_id)
             .order_by(models.Dispositivo.autorizado, models.Dispositivo.tipo, models.Dispositivo.sn).all()]
    ok_24h = sum(1 for r in historial if r.estado == "ok")
    alertas = _alertas(rev, disps, ahora)
    # Números que checaron en la última semana sin empleado activo (las checadas están guardadas)
    sin_emp = db.execute(text("""
        SELECT c.id_reloj, COUNT(*) FROM checadas_sin_empleado c
        WHERE c.tenant_id = :t AND c.recibido_en >= :desde
          AND NOT EXISTS (SELECT 1 FROM empleados e WHERE e.tenant_id = c.tenant_id AND e.id_reloj = c.id_reloj AND e.activo)
        GROUP BY c.id_reloj ORDER BY c.id_reloj"""), {"t": user.tenant_id, "desde": ahora - timedelta(days=7)}).all()
    if sin_emp:
        nums = ", ".join(n for n, _ in sin_emp[:10]) + ("…" if len(sin_emp) > 10 else "")
        alertas.append({"nivel": "ambar", "texto": f"{sum(c for _, c in sin_emp)} checadas de números sin empleado activo ({nums}). "
                        "Están guardadas: da de alta o reactiva al empleado con ese número y se cuentan solas."})
    return {
        "hora_servidor": ahora.isoformat(), "modo_demo": config.MODO_DEMO, "zona": config.ZONA_HORARIA, "utc_offset": _offset_zona(),
        "ntp": {
            "servidores": servidores_ntp(db), "desde_pantalla": db.get(models.Ajuste, AJUSTE_NTP) is not None,
            "intervalo_min": config.NTP_INTERVALO_MIN, "umbral_ms": config.NTP_UMBRAL_MS,
            "ultima": None if not rev else {"fecha": rev.fecha.isoformat(), "servidor": rev.servidor_ntp, "offset_ms": rev.offset_ms,
                                            "rtt_ms": rev.rtt_ms, "estado": rev.estado, "detalle": rev.detalle},
            "revisiones_24h": len(historial), "ok_24h": ok_24h,
            "historial": [{"fecha": r.fecha.isoformat(), "offset_ms": r.offset_ms, "estado": r.estado} for r in historial[-144:]],
        },
        "config": {"umbral_reloj_seg": config.UMBRAL_RELOJ_SEG, "sin_conexion_min": config.DISPOSITIVO_SIN_CONEXION_MIN,
                   "ajuste_automatico": config.AJUSTE_HORA_AUTOMATICO, "acepta_nuevos": config.ACEPTAR_DISPOSITIVOS_NUEVOS},
        "dispositivos": disps,
        "alertas": alertas,
    }


@router.post("/sistema/revisar-hora")
def revisar_hora_ahora(db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    if user.rol not in ROLES_VER:
        raise HTTPException(403, "No autorizado")
    r = revisar_hora(db)
    return {"estado": r.estado, "offset_ms": r.offset_ms, "servidor": r.servidor_ntp, "detalle": r.detalle}


class NtpIn(BaseModel):
    servidores: str   # "192.168.1.10, pool.ntp.org"


@router.post("/sistema/ntp/probar")
def probar_ntp(data: NtpIn, user: models.Usuario = Depends(auth.get_current_user)):
    if user.rol not in ROLES_ADMIN:
        raise HTTPException(403, "Solo ROOT o ADMIN configuran el NTP")
    return {"resultados": probar_servidores(validar_servidores(data.servidores))}


@router.put("/sistema/ntp")
def guardar_ntp(data: NtpIn, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    """Guarda los servidores NTP sin reiniciar. Exige que al menos uno responda (evita guardar una IP mal escrita)."""
    if user.rol not in ROLES_ADMIN:
        raise HTTPException(403, "Solo ROOT o ADMIN configuran el NTP")
    if config.MODO_DEMO:
        raise HTTPException(403, "En el demo se puede probar un NTP, pero no guardarlo")
    lista = validar_servidores(data.servidores)
    resultados = probar_servidores(lista)
    if not any(r["responde"] for r in resultados):
        raise HTTPException(422, "Ningún servidor respondió; revisa la IP y que el puerto UDP 123 esté abierto. No se guardó.")
    a = db.get(models.Ajuste, AJUSTE_NTP) or models.Ajuste(clave=AJUSTE_NTP)
    a.valor, a.actualizado_en, a.actualizado_por = ",".join(lista), integridad.ahora_servidor(), user.email
    db.merge(a)
    db.commit()
    print(f"[hora] NTP cambiado a {a.valor} por {user.email}")
    rev = revisar_hora(db)  # primera revisión con el nuevo servidor: queda en la bitácora
    return {"mensaje": f"NTP guardado: {a.valor}", "resultados": resultados, "estado": rev.estado}


class DispositivoIn(BaseModel):
    nombre: Optional[str] = None
    sucursal: Optional[str] = None
    autorizado: Optional[bool] = None
    activo: Optional[bool] = None


def _mio(db, dispositivo_id: uuid.UUID, user) -> models.Dispositivo:
    d = db.get(models.Dispositivo, dispositivo_id)
    if not d or d.tenant_id != user.tenant_id:
        raise HTTPException(404, "Reloj no encontrado")
    return d


@router.put("/dispositivos/{dispositivo_id}")
def actualizar_dispositivo(dispositivo_id: uuid.UUID, data: DispositivoIn, db: Session = Depends(get_db),
                           user: models.Usuario = Depends(auth.get_current_user)):
    if user.rol not in ROLES_ADMIN:
        raise HTTPException(403, "Solo un administrador puede cambiar los relojes")
    d = _mio(db, dispositivo_id, user)
    for campo in ("nombre", "sucursal"):
        v = getattr(data, campo)
        if v is not None:
            setattr(d, campo, v.strip() or None)
    if data.autorizado is not None:
        d.autorizado = data.autorizado
        print(f"[dispositivos] {d.sn} autorizado={d.autorizado} por {user.email}")
    if data.activo is not None:
        d.activo = data.activo
        print(f"[dispositivos] {d.sn} activo={d.activo} por {user.email}")
    db.commit()
    return {"ok": True}


@router.post("/dispositivos/{dispositivo_id}/ajustar-hora")
def ajustar_hora(dispositivo_id: uuid.UUID, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    if user.rol not in ROLES_VER:
        raise HTTPException(403, "No autorizado")
    d = _mio(db, dispositivo_id, user)
    if d.tipo == "kiosco":
        raise HTTPException(400, "El kiosco usa la hora del servidor; no necesita ajuste")
    encolar_ajuste_hora(db, d, f"manual por {user.email}")
    db.commit()
    return {"mensaje": "Ajuste enviado. El reloj lo aplica en su siguiente conexión (unos segundos)." if d.tipo == "adms"
            else "Ajuste enviado. El bridge lo aplica en su siguiente sincronización."}

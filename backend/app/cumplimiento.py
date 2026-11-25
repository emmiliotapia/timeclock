"""Endpoints de cumplimiento LFT 2026: correcciones con bitácora, auditoría,
motor de jornada, exportación para la STPS, acuerdo del empleado y kiosco."""
import base64
import os
import hashlib
import io
import json
import uuid
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import models, database, auth, config, integridad, jornada, exportadores

router = APIRouter(prefix="/api", tags=["cumplimiento"])
get_db = database.get_db

ROLES_CORRIGEN = ("ROOT", "ADMIN", "RRHH")
TIPOS = {"0": "Entrada", "1": "Salida", "2": "Salida a comer", "3": "Regreso de comer"}
TEXTOS = os.path.join(os.path.dirname(__file__), "textos")


def _rol(user, roles):
    if user.rol not in roles:
        raise HTTPException(403, "Tu rol no tiene permiso para esta acción")


def _mismo_tenant(obj, user):
    if obj is None or obj.tenant_id != user.tenant_id:
        raise HTTPException(404, "No encontrado")
    return obj


def _ip(request: Request) -> str:
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")


# ---------------------------------------------------------------- Config pública

@router.get("/config/publica")
def config_publica():
    hoy = integridad.ahora_servidor().date()
    r = jornada.regla_para(hoy.year)
    return {
        "empresa": config.EMPRESA_NOMBRE, "modo_demo": config.MODO_DEMO, "kiosco": config.KIOSCO_HABILITADO,
        "tope_semanal_vigente": r["tope_semanal"], "anio": hoy.year,
        "corte_dia_operativo": config.CORTE_DIA_OPERATIVO_HORA, "zona_horaria": config.ZONA_HORARIA,
    }


# ---------------------------------------------------------------- Correcciones (S03)

class CorreccionIn(BaseModel):
    timestamp_checada: Optional[datetime] = None
    tipo_registro: Optional[str] = None
    motivo: str = Field(min_length=10, max_length=500)


class AltaIn(BaseModel):
    tenant_id: uuid.UUID
    empleado_id: uuid.UUID
    timestamp_checada: datetime
    tipo_registro: str
    motivo: str = Field(min_length=10, max_length=500)


def _ya_corregido(db, registro_id):
    return db.query(models.Correccion.id).filter(models.Correccion.registro_original_id == registro_id).first()


def _validar_tipo(t):
    if t not in TIPOS:
        raise HTTPException(422, "Tipo de checada inválido")


@router.post("/registros/{registro_id}/corregir")
def corregir_registro(registro_id: uuid.UUID, data: CorreccionIn, db: Session = Depends(get_db),
                      user: models.Usuario = Depends(auth.get_current_user)):
    """Reemplaza una checada: la original se conserva intacta y deja de contar; entra una nueva con origen 'correccion'."""
    _rol(user, ROLES_CORRIGEN)
    orig = _mismo_tenant(db.get(models.Registro, registro_id), user)
    if _ya_corregido(db, orig.id):
        raise HTTPException(409, "Esta checada ya fue corregida o anulada; corrige la checada vigente")
    nuevo_ts = data.timestamp_checada or orig.timestamp_checada
    nuevo_tipo = data.tipo_registro or orig.tipo_registro
    _validar_tipo(nuevo_tipo)
    if nuevo_ts == orig.timestamp_checada and nuevo_tipo == orig.tipo_registro:
        raise HTTPException(422, "No hay cambios que registrar")
    nuevo = integridad.registrar_checada(db, orig.empleado, None, nuevo_tipo, orig.dispositivo_sn, "correccion",
                                         payload_crudo=json.dumps({"corrige": str(orig.id)}), oficial_forzada=nuevo_ts)
    c = models.Correccion(tenant_id=user.tenant_id, empleado_id=orig.empleado_id, accion="MODIFICA",
                          registro_original_id=orig.id, registro_nuevo_id=nuevo.id,
                          valor_anterior=orig.timestamp_checada, tipo_anterior=orig.tipo_registro,
                          valor_nuevo=nuevo_ts, tipo_nuevo=nuevo_tipo, motivo=data.motivo.strip(),
                          autorizado_por=user.id, fecha=integridad.ahora_servidor())
    db.add(c)
    db.commit()
    return {"message": "Corrección registrada", "correccion_id": str(c.id), "registro_nuevo_id": str(nuevo.id)}


@router.post("/registros/{registro_id}/anular")
def anular_registro(registro_id: uuid.UUID, data: CorreccionIn, db: Session = Depends(get_db),
                    user: models.Usuario = Depends(auth.get_current_user)):
    _rol(user, ROLES_CORRIGEN)
    orig = _mismo_tenant(db.get(models.Registro, registro_id), user)
    if _ya_corregido(db, orig.id):
        raise HTTPException(409, "Esta checada ya fue corregida o anulada")
    c = models.Correccion(tenant_id=user.tenant_id, empleado_id=orig.empleado_id, accion="ANULA",
                          registro_original_id=orig.id, valor_anterior=orig.timestamp_checada,
                          tipo_anterior=orig.tipo_registro, motivo=data.motivo.strip(),
                          autorizado_por=user.id, fecha=integridad.ahora_servidor())
    db.add(c)
    db.commit()
    return {"message": "Checada anulada (el registro original se conserva)", "correccion_id": str(c.id)}


@router.post("/registros/alta")
def alta_registro(data: AltaIn, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    """Captura una checada olvidada. Queda marcada como corrección, con motivo y autorizante."""
    _rol(user, ROLES_CORRIGEN)
    _validar_tipo(data.tipo_registro)
    emp = _mismo_tenant(db.get(models.Empleado, data.empleado_id), user)
    if data.timestamp_checada > integridad.ahora_servidor():
        raise HTTPException(422, "No se pueden registrar checadas en el futuro")
    nuevo = integridad.registrar_checada(db, emp, None, data.tipo_registro, None, "correccion",
                                         payload_crudo=json.dumps({"alta": True}), oficial_forzada=data.timestamp_checada)
    c = models.Correccion(tenant_id=user.tenant_id, empleado_id=emp.id, accion="ALTA", registro_nuevo_id=nuevo.id,
                          valor_nuevo=data.timestamp_checada, tipo_nuevo=data.tipo_registro,
                          motivo=data.motivo.strip(), autorizado_por=user.id, fecha=integridad.ahora_servidor())
    db.add(c)
    db.commit()
    return {"message": "Checada agregada con constancia de corrección", "registro_id": str(nuevo.id)}


@router.get("/auditoria/correcciones")
def listar_correcciones(tenant_id: uuid.UUID, limit: int = 200, empleado_id: Optional[uuid.UUID] = None,
                        db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    q = db.query(models.Correccion).filter(models.Correccion.tenant_id == user.tenant_id)
    if empleado_id:
        q = q.filter(models.Correccion.empleado_id == empleado_id)
    out = []
    for c in q.order_by(models.Correccion.fecha.desc()).limit(min(limit, 1000)).all():
        out.append({
            "id": str(c.id), "accion": c.accion, "fecha": c.fecha,
            "empleado": c.empleado.nombre_completo if c.empleado else "", "id_reloj": c.empleado.id_reloj if c.empleado else "",
            "valor_anterior": c.valor_anterior, "tipo_anterior": TIPOS.get(c.tipo_anterior or "", ""),
            "valor_nuevo": c.valor_nuevo, "tipo_nuevo": TIPOS.get(c.tipo_nuevo or "", ""),
            "motivo": c.motivo, "autorizado_por": c.usuario.email if c.usuario else "",
            "registro_original_id": str(c.registro_original_id) if c.registro_original_id else None,
            "registro_nuevo_id": str(c.registro_nuevo_id) if c.registro_nuevo_id else None,
        })
    return out


@router.get("/auditoria/verificar")
def verificar(tenant_id: uuid.UUID, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    r = integridad.verificar_cadena(db, user.tenant_id)
    r["diferidas"] = db.query(models.Registro).filter(models.Registro.tenant_id == user.tenant_id,
                                                      models.Registro.diferida == True).count()
    r["correcciones"] = db.query(models.Correccion).filter(models.Correccion.tenant_id == user.tenant_id).count()
    return r


# ---------------------------------------------------------------- Jornada (S05)

def _rango(fecha_inicio: date, fecha_fin: date):
    if fecha_fin < fecha_inicio:
        raise HTTPException(422, "La fecha final es anterior a la inicial")
    if (fecha_fin - fecha_inicio).days > 186:
        raise HTTPException(422, "El rango máximo es de 6 meses por consulta")


def _area_permitida(user, area_id):
    if user.rol == "MANAGER" and user.area_id:
        return user.area_id
    return area_id


@router.get("/jornada/reglas")
def reglas(user: models.Usuario = Depends(auth.get_current_user)):
    return jornada.tabla_reglas()


@router.get("/jornada/semanal")
def jornada_semanal(tenant_id: uuid.UUID, fecha_inicio: date, fecha_fin: date, area_id: Optional[uuid.UUID] = None,
                    empleado_id: Optional[uuid.UUID] = None, sucursal: Optional[str] = None,
                    db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    _rango(fecha_inicio, fecha_fin)
    return jornada.calcular_periodo(db, user.tenant_id, fecha_inicio, fecha_fin,
                                    _area_permitida(user, area_id), empleado_id, sucursal)


@router.get("/sucursales")
def sucursales(tenant_id: uuid.UUID, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    filas = db.query(models.Area.sucursal).filter(models.Area.tenant_id == user.tenant_id,
                                                   models.Area.sucursal.isnot(None)).distinct().all()
    return sorted(s for (s,) in filas if s)


# ---------------------------------------------------------------- Exportación STPS (S06)

@router.get("/reportes/stps")
def exportar_stps(tenant_id: uuid.UUID, fecha_inicio: date, fecha_fin: date, formato: str = "xlsx",
                  area_id: Optional[uuid.UUID] = None, empleado_id: Optional[uuid.UUID] = None,
                  sucursal: Optional[str] = None, db: Session = Depends(get_db),
                  user: models.Usuario = Depends(auth.get_current_user)):
    if formato not in exportadores.FORMATOS:
        raise HTTPException(422, f"Formato no soportado. Usa: {', '.join(exportadores.FORMATOS)}")
    _rango(fecha_inicio, fecha_fin)
    area_id = _area_permitida(user, area_id)
    calc = jornada.calcular_periodo(db, user.tenant_id, fecha_inicio, fecha_fin, area_id, empleado_id, sucursal)
    filtros = []
    if area_id:
        a = db.get(models.Area, area_id)
        filtros.append(f"Área: {a.nombre_area if a else area_id}")
    if empleado_id:
        e = db.get(models.Empleado, empleado_id)
        filtros.append(f"Trabajador: {e.nombre_completo if e else empleado_id}")
    if sucursal:
        filtros.append(f"Centro de trabajo: {sucursal}")
    meta = {
        "fecha_inicio": fecha_inicio.isoformat(), "fecha_fin": fecha_fin.isoformat(),
        "filtros": "; ".join(filtros) or "Todos", "usuario": user.email,
        "emitido": integridad.ahora_servidor().strftime("%Y-%m-%d %H:%M:%S"),
        "sello": integridad.verificar_cadena(db, user.tenant_id),
    }
    semanas = [s for s in calc["semanas"] if s["semana_fin"] >= meta["fecha_inicio"] and s["semana_inicio"] <= meta["fecha_fin"]]
    contenido, mime, nombre, sha = exportadores.exportar(formato, calc["dias"], semanas, meta)
    return Response(contenido, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{nombre}"',
        "X-Archivo-SHA256": sha, "Access-Control-Expose-Headers": "Content-Disposition, X-Archivo-SHA256",
    })


# ---------------------------------------------------------------- Acuerdo y aviso (S04, S08)

def _plantilla(nombre):
    with open(f"{TEXTOS}/{nombre}", encoding="utf-8") as f:
        t = f.read()
    return t, hashlib.sha256(t.encode("utf-8")).hexdigest()[:8]


MEDIOS = {"PIN": "PIN personal", "FIRMA": "firma autógrafa en pantalla", "ACUSE": "acuse de recibo firmado"}


def _textos(emp: models.Empleado, medio: str, fecha: datetime):
    plantilla_a, ver_a = _plantilla("acuerdo_registro.txt")
    plantilla_p, ver_p = _plantilla("aviso_privacidad.txt")
    h = emp.horario
    comida = f", con salida a comer a las {h.inicio_comida} y regreso a las {h.fin_comida}" if h and h.inicio_comida else ""
    campos = dict(
        version=ver_a, empresa=config.EMPRESA_NOMBRE, rfc=config.EMPRESA_RFC, domicilio=config.EMPRESA_DOMICILIO,
        empleado=emp.nombre_completo, id_reloj=emp.id_reloj, puesto=emp.puesto or "sin puesto",
        area=emp.area.nombre_area if emp.area else "", medio_registro=config.MEDIO_REGISTRO,
        horario_nombre=h.nombre if h else "sin asignar", hora_entrada=h.hora_entrada if h else "—",
        hora_salida=h.hora_salida if h else "—", comida=comida, tolerancia=h.tolerancia_entrada if h else 0,
        correo_rh=config.CORREO_RH, medio_aceptacion=MEDIOS.get(medio, medio), fecha=fecha.strftime("%d/%m/%Y %H:%M"),
    )
    biometria = ("\n\nDATOS BIOMÉTRICOS: el reloj checador convierte su huella en una plantilla matemática cifrada que se guarda "
                 "solo en el dispositivo. No se guardan imágenes de su huella y el sistema web no recibe datos biométricos. "
                 "Para tratarlos necesitamos su consentimiento expreso.") if config.USA_BIOMETRIA else ""
    aviso = plantilla_p.format(**{**campos, "version": ver_p, "biometria": biometria})
    return plantilla_a.format(**campos), ver_a, aviso, ver_p


def _estado_acuerdo(db, emp) -> dict:
    ultimo = (db.query(models.AcuerdoEmpleado).filter(models.AcuerdoEmpleado.empleado_id == emp.id)
              .order_by(models.AcuerdoEmpleado.aceptado_en.desc()).first())
    if not ultimo:
        return {"estado": "pendiente"}
    _, ver_a = _plantilla("acuerdo_registro.txt")
    vigente = ultimo.version_acuerdo == ver_a and ultimo.horario_snapshot == integridad.horario_snapshot(emp.horario)
    return {"estado": "vigente" if vigente else "desactualizado", "acuerdo_id": str(ultimo.id),
            "aceptado_en": ultimo.aceptado_en, "medio": ultimo.medio,
            "motivo": None if vigente else "Cambió el horario o el texto del acuerdo: hay que firmarlo de nuevo"}


@router.get("/acuerdos/estado")
def estado_acuerdos(tenant_id: uuid.UUID, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    emps = db.query(models.Empleado).filter(models.Empleado.tenant_id == user.tenant_id, models.Empleado.activo == True).all()
    return {str(e.id): _estado_acuerdo(db, e) for e in emps}


@router.get("/empleados/{empleado_id}/acuerdo/borrador")
def borrador_acuerdo(empleado_id: uuid.UUID, medio: str = "PIN", db: Session = Depends(get_db),
                     user: models.Usuario = Depends(auth.get_current_user)):
    emp = _mismo_tenant(db.get(models.Empleado, empleado_id), user)
    acuerdo, ver_a, aviso, ver_p = _textos(emp, medio, integridad.ahora_servidor())
    return {"acuerdo": acuerdo, "version_acuerdo": ver_a, "aviso": aviso, "version_aviso": ver_p,
            "usa_biometria": config.USA_BIOMETRIA, "estado": _estado_acuerdo(db, emp)}


class AcuerdoIn(BaseModel):
    medio: str
    pin: Optional[str] = None
    firma_png: Optional[str] = None  # data:image/png;base64,...
    acepta_acuerdo: bool
    acepta_aviso_privacidad: bool
    acepta_biometria: bool = False


@router.post("/empleados/{empleado_id}/acuerdo")
def firmar_acuerdo(empleado_id: uuid.UUID, data: AcuerdoIn, request: Request, db: Session = Depends(get_db),
                   user: models.Usuario = Depends(auth.get_current_user)):
    _rol(user, ROLES_CORRIGEN)
    emp = _mismo_tenant(db.get(models.Empleado, empleado_id), user)
    if not data.acepta_acuerdo or not data.acepta_aviso_privacidad:
        raise HTTPException(422, "El trabajador debe aceptar el acuerdo y el aviso de privacidad")
    if config.USA_BIOMETRIA and not data.acepta_biometria:
        raise HTTPException(422, "Con reloj biométrico se requiere el consentimiento expreso para datos biométricos")
    if data.medio == "PIN":
        if not data.pin or not data.pin.isdigit() or not 4 <= len(data.pin) <= 6:
            raise HTTPException(422, "El PIN debe tener de 4 a 6 dígitos")
        evidencia = auth.get_password_hash(data.pin)
    elif data.medio == "FIRMA":
        if not data.firma_png or not data.firma_png.startswith("data:image/png;base64,") or len(data.firma_png) > 300_000:
            raise HTTPException(422, "Firma inválida")
        base64.b64decode(data.firma_png.split(",", 1)[1], validate=True)
        evidencia = data.firma_png
    elif data.medio == "ACUSE":
        evidencia = f"ACUSE-{integridad.ahora_servidor():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    else:
        raise HTTPException(422, "Medio de aceptación inválido")
    ahora = integridad.ahora_servidor()
    acuerdo, ver_a, aviso, ver_p = _textos(emp, data.medio, ahora)
    texto = acuerdo + "\n\n" + aviso
    a = models.AcuerdoEmpleado(
        tenant_id=user.tenant_id, empleado_id=emp.id, version_acuerdo=ver_a, texto=texto,
        texto_hash=hashlib.sha256(texto.encode("utf-8")).hexdigest(), horario_snapshot=integridad.horario_snapshot(emp.horario),
        medio=data.medio, evidencia=evidencia, version_aviso=ver_p, acepta_aviso_privacidad=True,
        acepta_biometria=data.acepta_biometria, aceptado_en=ahora, ip=_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:300], registrado_por=user.id)
    db.add(a)
    db.commit()
    return {"message": "Acuerdo firmado", "acuerdo_id": str(a.id), "texto_hash": a.texto_hash}


@router.get("/empleados/{empleado_id}/acuerdos")
def historial_acuerdos(empleado_id: uuid.UUID, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    emp = _mismo_tenant(db.get(models.Empleado, empleado_id), user)
    filas = db.query(models.AcuerdoEmpleado).filter(models.AcuerdoEmpleado.empleado_id == emp.id) \
        .order_by(models.AcuerdoEmpleado.aceptado_en.desc()).all()
    return [{"id": str(a.id), "aceptado_en": a.aceptado_en, "medio": a.medio, "version_acuerdo": a.version_acuerdo,
             "version_aviso": a.version_aviso, "acepta_biometria": a.acepta_biometria, "texto_hash": a.texto_hash,
             "horario": json.loads(a.horario_snapshot or "null")} for a in filas]


@router.get("/acuerdos/{acuerdo_id}/constancia")
def constancia_acuerdo(acuerdo_id: uuid.UUID, db: Session = Depends(get_db), user: models.Usuario = Depends(auth.get_current_user)):
    a = _mismo_tenant(db.get(models.AcuerdoEmpleado, acuerdo_id), user)
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
    st = getSampleStyleSheet()
    cuerpo = ParagraphStyle("c", parent=st["Normal"], fontSize=9, leading=12)
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=letter, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    story = []
    for parrafo in a.texto.split("\n\n"):
        story.append(Paragraph(parrafo.replace("\n", "<br/>"), cuerpo))
        story.append(Spacer(1, 3 * mm))
    story.append(Spacer(1, 6 * mm))
    if a.medio == "FIRMA" and a.evidencia:
        img = io.BytesIO(base64.b64decode(a.evidencia.split(",", 1)[1]))
        story.append(Image(img, width=60 * mm, height=22 * mm))
    evid = {"PIN": "PIN personal (se guarda cifrado)", "FIRMA": "Firma en pantalla (imagen arriba)", "ACUSE": a.evidencia}[a.medio]
    meta = (f"<b>Constancia de aceptación electrónica</b><br/>Trabajador: {a.empleado.nombre_completo} · No. {a.empleado.id_reloj}<br/>"
            f"Fecha y hora (servidor): {a.aceptado_en:%d/%m/%Y %H:%M:%S} · Medio: {evid}<br/>"
            f"IP: {a.ip or '—'} · Consentimiento biométrico: {'Sí' if a.acepta_biometria else 'No'}<br/>"
            f"Versión del acuerdo: {a.version_acuerdo} · Versión del aviso: {a.version_aviso}<br/>"
            f"Huella del texto aceptado (SHA-256): {a.texto_hash}")
    story.append(Paragraph(meta, cuerpo))
    doc.build(story)
    return Response(out.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="acuerdo_{a.empleado.id_reloj}_{a.aceptado_en:%Y%m%d}.pdf"'})


# ---------------------------------------------------------------- Kiosco (S09)

class KioscoIn(BaseModel):
    id_reloj: str
    pin: Optional[str] = None


def _kiosco_activo():
    if not config.KIOSCO_HABILITADO:
        raise HTTPException(404, "Kiosco deshabilitado")


def _tenant_kiosco(db):
    t = db.query(models.Tenant).filter(models.Tenant.activo == True).order_by(models.Tenant.nombre).first()
    if not t:
        raise HTTPException(404, "Sin empresa configurada")
    return t


@router.get("/kiosco/empleados")
def kiosco_empleados(db: Session = Depends(get_db)):
    """Solo en modo demo: lista para que el visitante elija a quién 'ser'."""
    _kiosco_activo()
    if not config.MODO_DEMO:
        raise HTTPException(403, "Solo disponible en modo demo")
    t = _tenant_kiosco(db)
    emps = db.query(models.Empleado).filter(models.Empleado.tenant_id == t.id, models.Empleado.activo == True) \
        .order_by(models.Empleado.id_reloj).all()
    return [{"id_reloj": e.id_reloj, "nombre": e.nombre_completo, "puesto": e.puesto,
             "area": e.area.nombre_area if e.area else ""} for e in emps]


@router.post("/kiosco/checar")
def kiosco_checar(data: KioscoIn, db: Session = Depends(get_db)):
    _kiosco_activo()
    t = _tenant_kiosco(db)
    emp = db.query(models.Empleado).filter(models.Empleado.tenant_id == t.id, models.Empleado.id_reloj == data.id_reloj.strip(),
                                           models.Empleado.activo == True).first()
    if not emp:
        raise HTTPException(404, "No encontramos ese número de empleado")
    ult = (db.query(models.AcuerdoEmpleado).filter(models.AcuerdoEmpleado.empleado_id == emp.id)
           .order_by(models.AcuerdoEmpleado.aceptado_en.desc()).first())
    if ult and ult.medio == "PIN":
        if not data.pin or not auth.verify_password(data.pin, ult.evidencia):
            raise HTTPException(401, "PIN incorrecto")
    ahora = integridad.ahora_servidor()
    f = jornada.fecha_operativa(ahora, emp.horario)
    ini, fin = jornada.ventana(f, emp.horario)
    q = db.query(models.Registro).filter(models.Registro.empleado_id == emp.id,
                                         models.Registro.timestamp_checada >= ini,
                                         models.Registro.timestamp_checada < fin)
    n = integridad.solo_vigentes(q, db, t.id).count()
    secuencia = ["0", "2", "3", "1"] if emp.horario and emp.horario.inicio_comida else ["0", "1"]
    tipo = secuencia[n] if n < len(secuencia) else "1"
    from . import dispositivos
    dispositivos.registrar_contacto(db, dispositivos.KIOSCO_SN, "kiosco", checada=True)
    reg = integridad.registrar_checada(db, emp, None, tipo, "KIOSCO-WEB", "kiosco", payload_crudo=f"kiosco id_reloj={emp.id_reloj}")
    db.commit()
    return {"empleado": emp.nombre_completo, "tipo": TIPOS[tipo], "hora": reg.timestamp_checada.strftime("%H:%M:%S"),
            "fecha": reg.timestamp_checada.strftime("%d/%m/%Y"), "folio": reg.hash[:12].upper(),
            "requiere_pin": bool(ult and ult.medio == "PIN")}

from fastapi import FastAPI, Request, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from datetime import datetime
import uuid
from typing import List, Optional

from . import models, database, schemas, bridge, auth, config, integridad, migraciones, cumplimiento, dispositivos
from fastapi.security import OAuth2PasswordRequestForm
from datetime import timedelta

from fastapi.middleware.cors import CORSMiddleware
import unicodedata

app = FastAPI(title="SmartOps Time Attendance API")

def normalize_string(s: str) -> str:
    """
    Normaliza una cadena eliminando acentos pero preservando la ñ y Ñ.
    """
    if not s:
        return s
    # Normalizar para separar caracteres base de acentos
    normalized = unicodedata.normalize('NFD', s)
    # Filtrar solo caracteres que no sean acentos, pero permitir la Ñ (que es U+0303 en NFD)
    # En NFD, la Ñ es 'N' + COMBINING TILDE (U+0303). 
    # La ñ es 'n' + COMBINING TILDE.
    # Vamos a reconstruir permitiendo solo los caracteres deseados y pasar a MAYÚSCULAS.
    result = ""
    for char in normalized:
        if unicodedata.category(char) != 'Mn' or char == '\u0303':
            result += char
    return unicodedata.normalize('NFC', result).upper()

app.include_router(bridge.router)
app.include_router(cumplimiento.router)
app.include_router(dispositivos.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create tables on startup
models.Base.metadata.create_all(bind=database.engine)
migraciones.migrar(database.engine)

# Dependency to get DB session
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _bloquear_en_demo():
    """Las credenciales del demo son públicas: un visitante no debe poder dejar fuera a los demás."""
    if config.MODO_DEMO:
        raise HTTPException(status_code=403, detail="En el demo no se pueden cambiar contraseñas ni usuarios")

# --- ADMS PROTOCOL ENDPOINTS ---

@app.api_route("/iclock/cdata", methods=["GET", "POST"])
async def receive_zkteco_data(request: Request, db: Session = Depends(get_db)):
    """
    Webhook ADMS de ZKTeco.
    Maneja el saludo inicial (GET) y el envío de registros (POST).
    """
    sn = request.query_params.get("SN") or request.query_params.get("sn", "")
    ip = request.client.host if request.client else None
    if request.method == "GET":
        # Saludo del reloj: se da de alta (pendiente si es nuevo) y recibe la zona horaria configurada
        dispositivos.registrar_contacto(db, sn, "adms", ip, info=request.query_params.get("pushver"))
        db.commit()
        response_text = (
            "Registry=OK\n"
            "GET OPTION FROM: 1\n"
            "ATTLOGStamp=0\n"
            "OPERLOGStamp=0\n"
            "ATTPHOTOStamp=0\n"
            "ErrorDelay=60\n"
            "Delay=30\n"
            "TransTimes=00:00;14:00\n"
            "TransInterval=1\n"
            "CmdInterval=15\n"
            f"TimeZone={dispositivos._offset_zona()}\n"
            "SyncTime=0\n"
            "Realtime=1\n"
        )
        return PlainTextResponse(response_text)

    # Si es POST, el dispositivo está enviando datos (checadas)
    table = request.query_params.get("table", "")
    
    body = await request.body()
    body_text = body.decode("utf-8", errors="ignore")
    
    # Solo relojes autorizados. A uno pendiente NO se le responde OK: así conserva las checadas
    # en su memoria y las reenvía cuando un administrador lo autoriza (no se pierde nada).
    disp = dispositivos.registrar_contacto(db, sn, "adms", ip, checada=(table == "ATTLOG"))
    if not dispositivos.acepta_checadas(disp):
        db.commit()
        print(f"[iclock] Checadas retenidas: reloj sin autorizar SN={sn}")
        return PlainTextResponse("ERROR: dispositivo no autorizado\n", status_code=403)

    # Solo procesamos la tabla de asistencias (ATTLOG). Las tablas de huellas/rostros
    # (BIODATA, FINGERTMP, FACE, USERPIC, ATTPHOTO) se ignoran a propósito: el sistema
    # no guarda datos biométricos (LFPDPPP); la plantilla se queda en el reloj.
    if table == "ATTLOG":
        hora_llegada = integridad.ahora_servidor()  # misma hora de servidor para todo el lote
        for line in body_text.strip().split("\n"):
            parts = line.strip().split("\t")
            if len(parts) < 2:
                continue
            id_reloj = parts[0]
            tipo_registro = parts[2] if len(parts) > 2 else "0"
            try:
                hora_disp = datetime.strptime(parts[1], "%Y-%m-%d %H:%M:%S")
            except ValueError as e:
                print(f"Error parseando linea {line}: {e}")
                continue
            integridad.recibir_checada_de_reloj(db, disp.tenant_id, id_reloj, hora_disp, tipo_registro, sn, "reloj",
                                                line.strip()[:500], hora_llegada)
        db.commit()
    
    # Respuesta OK en texto plano es vital para que el reloj limpie su memoria
    return PlainTextResponse("OK\n")

@app.get("/iclock/getrequest")
async def get_request(request: Request, db: Session = Depends(get_db)):
    """
    El dispositivo pregunta si hay comandos pendientes.
    """
    sn = request.query_params.get("SN") or request.query_params.get("sn", "")
    # Latido del reloj (cada ~30 s): estado en línea y, si se desvió, ajuste de hora automático
    disp = dispositivos.registrar_contacto(db, sn, "adms", request.client.host if request.client else None,
                                           info=request.query_params.get("INFO"))
    if disp:
        dispositivos.quiza_ajustar_hora(db, disp)
    db.commit()
    if not dispositivos.acepta_checadas(disp):
        return PlainTextResponse("OK\n")

    comandos = db.query(models.Comando).filter(
        (models.Comando.dispositivo_sn == sn) | (models.Comando.dispositivo_sn == "TODOS"),
        models.Comando.ejecutado == False
    ).all()
    
    if not comandos:
        return PlainTextResponse("OK\n")
    
    # Enviamos los comandos uno por uno o concatenados según protocolo
    response = ""
    for cmd in comandos:
        response += f"C:{cmd.id}:{cmd.comando}\n"
    
    return PlainTextResponse(response)

@app.post("/iclock/devicecmd")
async def device_cmd(request: Request, db: Session = Depends(get_db)):
    """
    El dispositivo confirma que ejecutó un comando.
    """
    body = await request.body()
    body_text = body.decode("utf-8")
    # Formato: ID=cmd_id&Return=0 (0 es éxito)
    lines = body_text.strip().split("\n")
    print(f"[DEVICECMD DEBUG] Received: {body_text.strip()}")
    import urllib.parse
    for line in lines:
        parsed = urllib.parse.parse_qs(line.strip())
        if "ID" in parsed:
            try:
                cmd_id = int(parsed["ID"][0])
                ret_code = parsed.get("Return", ["?"])[0]
                print(f"[DEVICECMD DEBUG] Command {cmd_id} Return code: {ret_code}")
                comando = db.query(models.Comando).filter(models.Comando.id == cmd_id).first()
                if comando:
                    comando.ejecutado = True
                    if comando.comando.startswith("SET OPTIONS DateTime=") and ret_code == "0":
                        d = db.query(models.Dispositivo).filter(models.Dispositivo.sn == comando.dispositivo_sn).first()
                        if d:  # hora corregida: la siguiente estimación se hace con checadas nuevas
                            d.desfase_estimado_seg = 0
                            d.desfase_medido_en = integridad.ahora_servidor()
            except Exception as e:
                print(f"Error parsing devicecmd ID: {e}")
    
    db.commit()
    return PlainTextResponse("OK\n")

@app.get("/iclock/rtdata")
async def rt_data(request: Request):
    """
    Sincronización de hora en tiempo real solicitada por el reloj (type=time).
    Enviamos la hora local (-08:00) o Unix timestamp correcto.
    """
    import time
    from zoneinfo import ZoneInfo
    # Hora local de la zona configurada (antes estaba fija en UTC-8)
    offset = datetime.now(ZoneInfo(config.ZONA_HORARIA)).utcoffset()
    segundos = int(offset.total_seconds())
    now_ts = int(time.time()) + segundos
    signo = "-" if segundos < 0 else "+"
    hh, mm = divmod(abs(segundos) // 60, 60)
    return PlainTextResponse(f"DateTime={now_ts},ServerTZ={signo}{hh:02d}{mm:02d}\n")

# --- API ENDPOINTS (GESTION) ---

@app.get("/api/empleados", response_model=List[schemas.EmpleadoOut])
def list_empleados(
    tenant_id: uuid.UUID, 
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    query = db.query(models.Empleado).filter(models.Empleado.tenant_id == tenant_id)
    if search:
        query = query.filter(models.Empleado.nombre_completo.ilike(f"%{search}%"))
    return query.all()

@app.post("/api/empleados", response_model=schemas.EmpleadoOut)
def create_empleado(
    empleado: schemas.EmpleadoCreate, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    # Solo ROOT, ADMIN o RRHH pueden crear empleados
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No tienes permisos")
        
    # Normalizar nombre antes de guardar
    db_empleado = models.Empleado(**empleado.dict())
    db_empleado.nombre_completo = normalize_string(db_empleado.nombre_completo)
    if db_empleado.puesto:
        db_empleado.puesto = normalize_string(db_empleado.puesto)
    
    # Evitar duplicados por ID de Reloj
    exists = db.query(models.Empleado).filter(
        models.Empleado.tenant_id == empleado.tenant_id,
        models.Empleado.id_reloj == db_empleado.id_reloj
    ).first()
    if exists:
        raise HTTPException(status_code=400, detail=f"Ya existe un empleado con el ID de reloj {db_empleado.id_reloj}")
        
    db.add(db_empleado)
    db.commit()
    db.refresh(db_empleado)
    
    # Cola de comando para el dispositivo (Sync automático)
    # Por ahora asumiendo un SN genérico o todos los del tenant
    # En un sistema real, buscaríamos los dispositivos del tenant
    nuevo_comando = models.Comando(
        dispositivo_sn="TODOS", # O un SN específico
        comando=f"DATA UPDATE USERINFO PIN={db_empleado.id_reloj}\tName={db_empleado.nombre_completo[:24]}\tPri=0"
    )
    db.add(nuevo_comando)
    integridad.reprocesar_sin_empleado(db, db_empleado)  # checadas que el reloj mandó antes del alta
    db.commit()

    return db_empleado

@app.get("/api/areas", response_model=List[schemas.AreaOut])
def list_areas(tenant_id: uuid.UUID, db: Session = Depends(get_db), current_user: models.Usuario = Depends(auth.get_current_user)):
    return db.query(models.Area).filter(models.Area.tenant_id == tenant_id).all()

@app.post("/api/areas", response_model=schemas.AreaOut)
def create_area(
    area: schemas.AreaCreate, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    db_area = models.Area(**area.dict())
    db_area.nombre_area = normalize_string(db_area.nombre_area)
    
    # Evitar duplicados por nombre
    exists = db.query(models.Area).filter(
        models.Area.tenant_id == area.tenant_id,
        models.Area.nombre_area == db_area.nombre_area
    ).first()
    if exists:
        raise HTTPException(status_code=400, detail="Ya existe un área con ese nombre")

    db.add(db_area)
    db.commit()
    db.refresh(db_area)
    return db_area

@app.put("/api/areas/{area_id}", response_model=schemas.AreaOut)
def update_area(
    area_id: uuid.UUID, 
    area_update: schemas.AreaUpdate, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
        
    db_area = db.query(models.Area).filter(models.Area.id == area_id).first()
    if not db_area:
        raise HTTPException(status_code=404, detail="Area no encontrada")
        
    if area_update.nombre_area:
        nombre_norm = normalize_string(area_update.nombre_area)
        # Verificar que no exista otra área con ese nombre (excepto esta misma)
        exists = db.query(models.Area).filter(
            models.Area.tenant_id == db_area.tenant_id,
            models.Area.nombre_area == nombre_norm,
            models.Area.id != area_id
        ).first()
        if exists:
            raise HTTPException(status_code=400, detail="Ya existe otra área con ese nombre")
        db_area.nombre_area = nombre_norm
    if "correo_responsable" in area_update.model_fields_set:
        db_area.correo_responsable = area_update.correo_responsable
    if "encargado_id" in area_update.model_fields_set:
        db_area.encargado_id = area_update.encargado_id
        
    db.commit()
    db.refresh(db_area)
    return db_area

@app.delete("/api/areas/{area_id}")
def delete_area(
    area_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
        
    db_area = db.query(models.Area).filter(models.Area.id == area_id).first()
    if not db_area:
        raise HTTPException(status_code=404, detail="Area no encontrada")
    
    # Verificar si hay empleados vinculados
    has_employees = db.query(models.Empleado).filter(models.Empleado.area_id == area_id).first()
    if has_employees:
        raise HTTPException(status_code=400, detail="No se puede borrar un área con empleados vinculados. Reasígnelos primero.")
        
    db.delete(db_area)
    db.commit()
    return {"message": "Área eliminada"}

@app.get("/api/horarios", response_model=List[schemas.HorarioOut])
def list_horarios(tenant_id: uuid.UUID, db: Session = Depends(get_db), current_user: models.Usuario = Depends(auth.get_current_user)):
    return db.query(models.Horario).filter(models.Horario.tenant_id == tenant_id).all()

@app.post("/api/horarios", response_model=schemas.HorarioOut)
def create_horario(
    horario: schemas.HorarioCreate, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    db_horario = models.Horario(**horario.dict())
    db_horario.nombre = normalize_string(db_horario.nombre)
    db.add(db_horario)
    db.commit()
    db.refresh(db_horario)
    return db_horario

@app.put("/api/horarios/{horario_id}", response_model=schemas.HorarioOut)
def update_horario(
    horario_id: uuid.UUID,
    horario_update: schemas.HorarioUpdate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    db_horario = db.query(models.Horario).filter(models.Horario.id == horario_id).first()
    if not db_horario:
        raise HTTPException(status_code=404, detail="Horario no encontrado")
    update_dict = horario_update.model_dump(exclude_unset=True)
    for key, value in update_dict.items():
        if key == "nombre" and value:
            value = normalize_string(value)
        setattr(db_horario, key, value)
    db.commit()
    db.refresh(db_horario)
    return db_horario

@app.delete("/api/horarios/{horario_id}")
def delete_horario(
    horario_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    db_horario = db.query(models.Horario).filter(models.Horario.id == horario_id).first()
    if not db_horario:
        raise HTTPException(status_code=404, detail="Horario no encontrado")
    db.query(models.Empleado).filter(models.Empleado.horario_id == horario_id).update({"horario_id": None})
    db.delete(db_horario)
    db.commit()
    return {"message": "Horario eliminado"}

@app.post("/api/usuarios", response_model=schemas.UsuarioOut)
def create_user(
    user_in: schemas.UsuarioCreate, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No tienes permisos para crear usuarios")
    if user_in.rol == "ROOT" and current_user.rol != "ROOT":
        raise HTTPException(status_code=403, detail="Solo ROOT puede crear usuarios ROOT")

    # Evitar duplicados
    exists = db.query(models.Usuario).filter(models.Usuario.email == user_in.email).first()
    if exists:
        raise HTTPException(status_code=400, detail="El email ya está registrado")
        
    db_user = models.Usuario(
        tenant_id=user_in.tenant_id,
        email=user_in.email,
        hashed_password=auth.get_password_hash(user_in.password),
        rol=user_in.rol,
        area_id=user_in.area_id,
        permisos=user_in.permisos
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

@app.get("/api/usuarios", response_model=List[schemas.UsuarioOut])
def list_users(
    tenant_id: uuid.UUID, 
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
    return db.query(models.Usuario).filter(
        models.Usuario.tenant_id == tenant_id,
        models.Usuario.rol != "ROOT"
    ).all()

@app.post("/api/dispositivos/sync")
def force_sync(sn: str, db: Session = Depends(get_db), current_user: models.Usuario = Depends(auth.get_current_user)):
    """
    Encola un comando de recarga total para el dispositivo.
    """
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado")
        
    # Comando para recargar usuarios y opciones
    cmd1 = models.Comando(dispositivo_sn=sn, comando="RELOAD OPTIONS")
    cmd2 = models.Comando(dispositivo_sn=sn, comando="RELOAD USERDATA")
    db.add(cmd1)
    db.add(cmd2)
    db.commit()
    return {"message": f"Sincronización encolada para el dispositivo {sn}"}

def calculate_zk_timestamp(dt: datetime) -> int:
    """
    Calcula el entero de segundos en época propietaria de ZKTeco:
    ((Year - 2000) * 12 * 31 + ((Month - 1) * 31) + Day - 1) * 86400 + (Hour * 3600) + (Minute * 60) + Second
    """
    days = ((dt.year - 2000) * 12 * 31) + ((dt.month - 1) * 31) + (dt.day - 1)
    seconds = (dt.hour * 3600) + (dt.minute * 60) + dt.second
    return (days * 86400) + seconds

@app.post("/api/dispositivos/sync-time")
def sync_device_time(
    payload: schemas.SyncTimeRequest,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    """
    Sincroniza la fecha y hora del reloj checador ZKTeco encolando comandos ADMS.
    """
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No autorizado para sincronizar la hora del reloj")

    if payload.custom_datetime:
        try:
            target_dt = datetime.fromisoformat(payload.custom_datetime)
        except ValueError:
            raise HTTPException(status_code=400, detail="Formato de fecha/hora inválido. Usa YYYY-MM-DDTHH:MM:SS")
    else:
        # Hora UTC ajustada al huso horario indicado (por defecto UTC-8 Tijuana)
        target_dt = datetime.utcnow() + timedelta(hours=payload.tz_offset_hours)

    zk_ts = calculate_zk_timestamp(target_dt)
    tz_sign = "+" if payload.tz_offset_hours >= 0 else "-"
    tz_str = f"{tz_sign}{abs(payload.tz_offset_hours):02d}:00"

    # Encolar comando SET OPTIONS con el timestamp de ZKTeco y zona horaria
    cmd_time = models.Comando(
        dispositivo_sn=payload.sn,
        comando=f"SET OPTIONS DateTime={zk_ts},TimeZone={tz_str}"
    )
    db.add(cmd_time)

    # Si se solicita reinicio suave para forzar el handshake /iclock/cdata y /iclock/rtdata
    if payload.reboot:
        cmd_reboot = models.Comando(
            dispositivo_sn=payload.sn,
            comando="REBOOT"
        )
        db.add(cmd_reboot)

    db.commit()
    return {
        "message": f"Sincronización de hora ({target_dt.strftime('%Y-%m-%d %H:%M:%S')}) enviada al reloj.",
        "target_datetime": target_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "zk_timestamp": zk_ts
    }

@app.post("/api/auth/login", response_model=schemas.Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.Usuario).filter(models.Usuario.email == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Email o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=auth.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer", "usuario": user}

@app.put("/api/auth/password")
def change_password(
    password_data: schemas.PasswordChange,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    _bloquear_en_demo()
    if not auth.verify_password(password_data.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Contraseña actual incorrecta")
        
    current_user.hashed_password = auth.get_password_hash(password_data.new_password)
    db.commit()
    return {"message": "Contraseña actualizada exitosamente"}

@app.get("/api/registros/recientes", response_model=List[schemas.RegistroDetailOut])
def list_recent_registros(
    tenant_id: uuid.UUID, 
    limit: int = 50,
    area_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    query = db.query(models.Registro).filter(models.Registro.tenant_id == tenant_id)

    if area_id:
        query = query.join(models.Empleado).filter(models.Empleado.area_id == area_id)
    elif current_user.rol == "MANAGER" and current_user.area_id:
        query = query.join(models.Empleado).filter(models.Empleado.area_id == current_user.area_id)

    registros = query.order_by(models.Registro.timestamp_checada.desc()).limit(min(limit, 500)).all()

    # Estado de cada checada frente a la bitácora (se muestran también las reemplazadas, tachadas)
    ids = [r.id for r in registros]
    reemplazos = {c.registro_original_id: c.accion for c in db.query(models.Correccion).filter(
        models.Correccion.registro_original_id.in_(ids)).all()} if ids else {}

    result = []
    for reg in registros:
        accion = reemplazos.get(reg.id)
        result.append({
            "id": reg.id,
            "timestamp_checada": reg.timestamp_checada,
            "tipo_registro": reg.tipo_registro,
            "dispositivo_sn": reg.dispositivo_sn,
            "nombre_empleado": reg.empleado.nombre_completo,
            "id_reloj": reg.empleado.id_reloj,
            "origen": reg.origen,
            "diferida": bool(reg.diferida),
            "hora_dispositivo": reg.hora_dispositivo,
            "hora_servidor": reg.hora_servidor,
            "estado": "anulada" if accion == "ANULA" else "reemplazada" if accion == "MODIFICA" else "vigente",
            "folio": (reg.hash or "")[:12].upper(),
        })

    return result

# --- ENDPOINTS ADICIONALES (Gestión, Reportes, Dashboard) ---

@app.get("/api/dashboard/stats")
def get_dashboard_stats(
    tenant_id: uuid.UUID,
    fecha_hoy: Optional[str] = None, # Formato YYYY-MM-DD
    area_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    """
    Estadísticas para el Dashboard de Inicio.
    Calcula asistencias, retardos y faltas aproximadas.
    """
    if fecha_hoy:
        hoy_dt = datetime.strptime(fecha_hoy, "%Y-%m-%d").date()
    else:
        hoy_dt = datetime.now().date()
        
    inicio_dia = datetime.combine(hoy_dt, datetime.min.time())
    fin_dia = datetime.combine(hoy_dt, datetime.max.time())

    query_regs = db.query(models.Registro).filter(
        models.Registro.tenant_id == tenant_id,
        models.Registro.timestamp_checada >= inicio_dia,
        models.Registro.timestamp_checada <= fin_dia
    )
    query_regs = integridad.solo_vigentes(query_regs, db, tenant_id)

    query_emps = db.query(models.Empleado).filter(
        models.Empleado.tenant_id == tenant_id,
        models.Empleado.activo == True
    )

    if area_id:
        query_regs = query_regs.join(models.Empleado).filter(models.Empleado.area_id == area_id)
        query_emps = query_emps.filter(models.Empleado.area_id == area_id)
    elif current_user.rol == "MANAGER" and current_user.area_id:
        query_regs = query_regs.join(models.Empleado).filter(models.Empleado.area_id == current_user.area_id)
        query_emps = query_emps.filter(models.Empleado.area_id == current_user.area_id)

    registros_hoy = query_regs.all()
    empleados_activos = query_emps.count()
    
    # Entradas de hoy
    entradas = [r for r in registros_hoy if r.tipo_registro == "0"]
    
    # Cálculo de retardos
    retardos = 0
    for reg in entradas:
        if reg.empleado.horario:
            hora_entrada_h = datetime.strptime(reg.empleado.horario.hora_entrada, "%H:%M").time()
            hora_checada = reg.timestamp_checada.time()
            
            # Tolerancia en minutos
            tolerancia = reg.empleado.horario.tolerancia_entrada
            # Usamos datetime.combine para comparar tiempos con tolerancia
            base_dt = datetime.combine(hoy_dt, hora_entrada_h)
            limite_entrada = (base_dt + timedelta(minutes=tolerancia)).time()
            
            if hora_checada > limite_entrada:
                retardos += 1

    # Faltas aproximadas (empleados activos que no tienen entrada hoy)
    emp_ids_con_entrada = {r.empleado_id for r in entradas}
    faltas = max(0, empleados_activos - len(emp_ids_con_entrada))

    return {
        "asistencias_hoy": len(entradas),
        "retardos_hoy": retardos,
        "faltas_hoy": faltas,
        "empleados_totales": empleados_activos
    }

@app.get("/api/reportes/exportar")
def exportar_reporte_detallado(
    tenant_id: uuid.UUID,
    fecha_inicio: datetime,
    fecha_fin: datetime,
    area_id: Optional[uuid.UUID] = None,
    empleado_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    """
    Reporte diario (formato histórico de la pantalla de Reportes).
    Usa el mismo motor que la exportación STPS: checadas vigentes, ventana por turno.
    """
    from . import jornada
    if current_user.rol == "MANAGER" and current_user.area_id:
        area_id = current_user.area_id
    calc = jornada.calcular_periodo(db, current_user.tenant_id, fecha_inicio.date(), fecha_fin.date(), area_id, empleado_id)
    result = [{
        "empleado": d["empleado"], "id_reloj": d["id_reloj"], "area": d["area"] or "N/A", "puesto": d["puesto"] or "N/A",
        "fecha": d["fecha"],
        "entrada": d["entrada"], "salida_comer": d["salida_comida"], "regreso_comer": d["regreso_comida"],
        "salida": d["salida"], "horas_trabajadas": jornada.hhmm(d["horas_trabajadas"]) if d["salida"] else "",
        "ordinarias": d["ordinarias"], "extra_dobles": d["extra_dobles"], "extra_triples": d["extra_triples"],
        "tipo_jornada": d["tipo_jornada"], "notas": d["notas"], "alertas": d["alertas"], "diferidas": d["diferidas"],
    } for d in calc["dias"]]
    result.sort(key=lambda x: (x["fecha"], x["empleado"]))
    return result

@app.put("/api/empleados/{empleado_id}")
def update_empleado(
    empleado_id: uuid.UUID,
    data: schemas.EmpleadoUpdate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    """
    Permite editar un empleado (ROOT, ADMIN o RRHH).
    """
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="No tienes permisos para editar empleados")
        
    empleado = db.query(models.Empleado).filter(models.Empleado.id == empleado_id).first()
    if not empleado:
        raise HTTPException(status_code=404, detail="Empleado no encontrado")

    update_dict = data.model_dump(exclude_unset=True)
    
    # Si se intenta cambiar el id_reloj, verificar que no esté duplicado
    if "id_reloj" in update_dict:
        exists = db.query(models.Empleado).filter(
            models.Empleado.tenant_id == empleado.tenant_id,
            models.Empleado.id_reloj == update_dict["id_reloj"],
            models.Empleado.id != empleado_id
        ).first()
        if exists:
            raise HTTPException(status_code=400, detail=f"Ya existe otro empleado con el ID de reloj {update_dict['id_reloj']}")

    for key, value in update_dict.items():
        if key in ["nombre_completo", "puesto"] and value:
            value = normalize_string(value)
        setattr(empleado, key, value)

    db.commit()
    
    # Encolar comando de actualización para el reloj si el nombre cambió
    if "nombre_completo" in update_dict:
        cmd = models.Comando(
            dispositivo_sn="TODOS",
            comando=f"DATA UPDATE USERINFO PIN={empleado.id_reloj}\tName={empleado.nombre_completo[:24]}\tPri=0"
        )
        db.add(cmd)
        db.commit()

    recuperadas = 0
    if "id_reloj" in update_dict or "activo" in update_dict:  # nuevo número o reactivado
        recuperadas = integridad.reprocesar_sin_empleado(db, empleado)
        db.commit()

    return {"message": "Empleado actualizado", "checadas_recuperadas": recuperadas}

@app.put("/api/registros/{registro_id}")
def update_registro(registro_id: uuid.UUID, current_user: models.Usuario = Depends(auth.get_current_user)):
    """Ya no se editan checadas: se registra una corrección con motivo (POST /api/registros/{id}/corregir)."""
    raise HTTPException(status_code=410, detail="Las checadas no se editan. Usa 'Corregir' (queda en la bitácora con motivo y autorizante).")

@app.delete("/api/registros/{registro_id}")
def delete_registro(registro_id: uuid.UUID, current_user: models.Usuario = Depends(auth.get_current_user)):
    """Ya no se borran checadas: se anulan con motivo (POST /api/registros/{id}/anular)."""
    raise HTTPException(status_code=410, detail="Las checadas no se borran. Usa 'Anular' (el registro original se conserva).")

@app.delete("/api/empleados/{empleado_id}")
def delete_empleado(
    empleado_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    """
    Elimina físicamente un empleado SOLO si nunca checó (SOLO ROOT).
    Si tiene checadas o acuerdos, se da de baja (activo=False): la ley obliga a conservar su registro.
    """
    if current_user.rol != "ROOT":
        raise HTTPException(status_code=403, detail="SOLO ROOT puede eliminar empleados")

    empleado = db.query(models.Empleado).filter(models.Empleado.id == empleado_id,
                                                 models.Empleado.tenant_id == current_user.tenant_id).first()
    if not empleado:
        raise HTTPException(status_code=404, detail="Empleado no encontrado")

    tiene_evidencia = (
        db.query(models.Registro.id).filter(models.Registro.empleado_id == empleado_id).first()
        or db.query(models.AcuerdoEmpleado.id).filter(models.AcuerdoEmpleado.empleado_id == empleado_id).first()
    )
    if tiene_evidencia:
        raise HTTPException(status_code=409, detail="El empleado tiene checadas o acuerdos que deben conservarse. Dalo de baja en lugar de eliminarlo.")

    db.delete(empleado)
    db.commit()
    return {"message": "Empleado eliminado"}

@app.put("/api/usuarios/{usuario_id}")
def update_usuario(
    usuario_id: uuid.UUID,
    data: schemas.UsuarioUpdate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    """
    Permite actualizar permisos y roles de usuarios (ROOT, ADMIN o RRHH).
    """
    _bloquear_en_demo()
    if current_user.rol not in ["ROOT", "ADMIN", "RRHH"]:
        raise HTTPException(status_code=403, detail="Permisos insuficientes")

    usuario = db.query(models.Usuario).filter(models.Usuario.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    update_data = data.model_dump(exclude_unset=True)
    if "password" in update_data:
        pwd = update_data.pop("password")
        if pwd:
            # Solo ROOT o el propio usuario pueden cambiar la contraseña
            if current_user.rol != "ROOT" and str(current_user.id) != str(usuario_id):
                raise HTTPException(status_code=403, detail="Solo ROOT puede resetear claves ajenas")
            usuario.hashed_password = auth.get_password_hash(pwd)

    if "permisos" in update_data and current_user.rol != "ROOT":
        update_data.pop("permisos")
    # Solo ROOT asigna roles: si no, RRHH podría hacerse ROOT a sí mismo
    if "rol" in update_data and update_data["rol"] != usuario.rol and current_user.rol != "ROOT":
        raise HTTPException(status_code=403, detail="Solo ROOT puede cambiar roles")

    for key, value in update_data.items():
        setattr(usuario, key, value)

    db.commit()
    return {"message": "Usuario actualizado"}

@app.delete("/api/usuarios/{usuario_id}")
def delete_usuario(
    usuario_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(auth.get_current_user)
):
    _bloquear_en_demo()
    if current_user.rol not in ["ROOT", "ADMIN"]:
        raise HTTPException(status_code=403, detail="Solo ROOT o ADMIN pueden eliminar usuarios")
    if str(current_user.id) == str(usuario_id):
        raise HTTPException(status_code=400, detail="No puedes eliminar tu propio usuario activo")
    usuario = db.query(models.Usuario).filter(models.Usuario.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if usuario.rol == "ROOT":
        raise HTTPException(status_code=403, detail="El usuario ROOT no puede ser eliminado")
    db.delete(usuario)
    db.commit()
    return {"message": "Usuario eliminado"}


# --- Arranque: protecciones y reinicio diario de la demo ---

# También en demo: el demo es público y con una llave conocida cualquiera se fabrica una sesión de ROOT
if auth.SECRET_KEY in ("", "change-me-in-production", "cambia-esto-por-una-cadena-larga"):
    raise RuntimeError("Define JWT_SECRET_KEY en .env con una cadena larga y aleatoria")


def _programar_reinicio_demo():
    """En modo demo regenera los datos cada día a DEMO_REINICIO_HORA, para que el visitante siempre vea semanas recientes."""
    if not (config.MODO_DEMO and config.DEMO_REINICIO_HORA.strip()):
        return
    import threading, time as _time, subprocess, sys
    hora = int(config.DEMO_REINICIO_HORA)

    def ciclo():
        while True:
            ahora = integridad.ahora_servidor()
            prox = ahora.replace(hour=hora, minute=0, second=0, microsecond=0)
            if prox <= ahora:
                prox += timedelta(days=1)
            _time.sleep((prox - ahora).total_seconds())
            print("[demo] Regenerando datos de demo…")
            subprocess.run([sys.executable, "seed.py", "--reset"], cwd="/app")

    threading.Thread(target=ciclo, daemon=True, name="reinicio-demo").start()


_programar_reinicio_demo()
dispositivos.iniciar_monitor()

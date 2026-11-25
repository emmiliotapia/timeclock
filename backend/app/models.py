import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, ForeignKey, DateTime, UUID, Integer, Text, BigInteger, Sequence
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()

# Modelo para Multitenancy (Empresas)
class Tenant(Base):
    __tablename__ = "tenants"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre = Column(String, nullable=False)
    activo = Column(Boolean, default=True)
    areas = relationship("Area", back_populates="tenant")
    empleados = relationship("Empleado", back_populates="tenant")
    registros = relationship("Registro", back_populates="tenant")

# Modelo para Áreas/Departamentos
class Area(Base):
    __tablename__ = "areas"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    nombre_area = Column(String, nullable=False)
    correo_responsable = Column(String) # Email para notificaciones de reportes
    sucursal = Column(String, nullable=True) # Centro de trabajo (filtro de inspección STPS)
    encargado_id = Column(UUID(as_uuid=True), ForeignKey("empleados.id"), nullable=True) # Jefe de área

    tenant = relationship("Tenant", back_populates="areas")
    empleados = relationship("Empleado", back_populates="area", foreign_keys="[Empleado.area_id]")
    usuarios = relationship("Usuario", back_populates="area")
    encargado = relationship("Empleado", foreign_keys=[encargado_id])

# Modelo para Usuarios del Panel Web
class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    rol = Column(String, nullable=False) # 'ROOT', 'ADMIN', 'RRHH', 'MANAGER'
    area_id = Column(UUID(as_uuid=True), ForeignKey("areas.id"), nullable=True) # Para rol MANAGER
    permisos = Column(Text, nullable=True) # JSON string con los módulos permitidos: ["empleados", "reportes", ...]

    tenant = relationship("Tenant")
    area = relationship("Area", back_populates="usuarios")

# Modelo para Horarios y Turnos
class Horario(Base):
    __tablename__ = "horarios"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    nombre = Column(String, nullable=False) # ej. "Matutino"
    hora_entrada = Column(String, nullable=False) # "08:00"
    hora_salida = Column(String, nullable=False) # "17:00"
    tolerancia_entrada = Column(Integer, default=15) # minutos de tolerancia
    inicio_comida = Column(String, nullable=True) # "13:00"
    fin_comida = Column(String, nullable=True) # "14:00"

# Modelo para Empleados (Personal que checa)
class Empleado(Base):
    __tablename__ = "empleados"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    area_id = Column(UUID(as_uuid=True), ForeignKey("areas.id"), nullable=False)
    horario_id = Column(UUID(as_uuid=True), ForeignKey("horarios.id"), nullable=True)
    id_reloj = Column(String, nullable=False) # ID físico en el dispositivo ZKTeco
    nombre_completo = Column(String, nullable=False)
    puesto = Column(String, nullable=True)
    activo = Column(Boolean, default=True) # Si es False, el sistema ignora sus checadas (Baja lógica)

    tenant = relationship("Tenant", back_populates="empleados")
    area = relationship("Area", back_populates="empleados", foreign_keys=[area_id])
    horario = relationship("Horario")
    registros = relationship("Registro", back_populates="empleado")

# Modelo para Checadas (evento crudo, SOLO INSERCIÓN)
# La base bloquea UPDATE y DELETE con un trigger (ver migraciones.py). Las
# correcciones nunca tocan esta fila: se registran en `correcciones` y, si hace
# falta, generan una checada nueva con origen='correccion'.
# Cada fila guarda el hash de la anterior (cadena por tenant): si alguien altera
# la base por fuera, /api/auditoria/verificar lo detecta.
class Registro(Base):
    __tablename__ = "registros"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    empleado_id = Column(UUID(as_uuid=True), ForeignKey("empleados.id"), nullable=False)
    timestamp_checada = Column(DateTime, nullable=False) # Hora oficial (la que cuenta para la jornada)
    tipo_registro = Column(String) # '0': Entrada, '1': Salida, '2': Inicio Comida, '3': Fin Comida
    dispositivo_sn = Column(String) # Serial Number del reloj que capturó la checada
    hora_dispositivo = Column(DateTime, nullable=True) # Lo que dice el reloj (puede estar desfasado)
    hora_servidor = Column(DateTime, nullable=True) # Cuándo llegó al servidor (reloj NTP)
    desfase_segundos = Column(Integer, nullable=True) # hora_servidor - hora_dispositivo
    diferida = Column(Boolean, default=False) # Llegó tarde (reloj sin internet): se usó la hora del dispositivo
    origen = Column(String, nullable=True) # 'reloj' | 'bridge' | 'kiosco' | 'correccion' | 'demo'
    payload_crudo = Column(Text, nullable=True) # Línea original recibida
    secuencia = Column(BigInteger, Sequence("registros_secuencia_seq"), unique=True, index=True)
    hash_anterior = Column(String(64), nullable=True)
    hash = Column(String(64), nullable=True)

    tenant = relationship("Tenant", back_populates="registros")
    empleado = relationship("Empleado", back_populates="registros")

# Bitácora de correcciones (SOLO INSERCIÓN)
class Correccion(Base):
    __tablename__ = "correcciones"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    empleado_id = Column(UUID(as_uuid=True), ForeignKey("empleados.id"), nullable=False)
    accion = Column(String, nullable=False) # 'ALTA' (olvido) | 'MODIFICA' | 'ANULA'
    registro_original_id = Column(UUID(as_uuid=True), ForeignKey("registros.id"), nullable=True, unique=True)
    registro_nuevo_id = Column(UUID(as_uuid=True), ForeignKey("registros.id"), nullable=True)
    valor_anterior = Column(DateTime, nullable=True)
    tipo_anterior = Column(String, nullable=True)
    valor_nuevo = Column(DateTime, nullable=True)
    tipo_nuevo = Column(String, nullable=True)
    motivo = Column(Text, nullable=False)
    autorizado_por = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=False)
    fecha = Column(DateTime, nullable=False) # Hora del servidor

    empleado = relationship("Empleado")
    usuario = relationship("Usuario")

# Acuerdo del empleado sobre el medio de registro y su horario (art. 132 fr. XXXIV)
# y aceptación del aviso de privacidad (LFPDPPP). SOLO INSERCIÓN: cada cambio de
# horario o de texto genera un acuerdo nuevo; el último es el vigente.
class AcuerdoEmpleado(Base):
    __tablename__ = "acuerdos_empleado"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    empleado_id = Column(UUID(as_uuid=True), ForeignKey("empleados.id"), nullable=False, index=True)
    version_acuerdo = Column(String, nullable=False)
    texto = Column(Text, nullable=False) # Texto exacto que aceptó
    texto_hash = Column(String(64), nullable=False)
    horario_snapshot = Column(Text, nullable=True) # JSON del horario pactado al momento de aceptar
    medio = Column(String, nullable=False) # 'PIN' | 'FIRMA' | 'ACUSE'
    evidencia = Column(Text, nullable=True) # PIN: hash bcrypt · FIRMA: PNG en data URL · ACUSE: folio
    version_aviso = Column(String, nullable=True)
    acepta_aviso_privacidad = Column(Boolean, nullable=False, default=False)
    acepta_biometria = Column(Boolean, nullable=False, default=False)
    aceptado_en = Column(DateTime, nullable=False) # Hora del servidor
    ip = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    registrado_por = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=True)

    empleado = relationship("Empleado")

# Modelo para Comandos ADMS (Sincronización Web -> Reloj)
class Comando(Base):
    __tablename__ = "comandos"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dispositivo_sn = Column(String, nullable=False, index=True)
    comando = Column(String, nullable=False) # ej. "DATA USER PIN=101\tName=Juan"
    ejecutado = Column(Boolean, default=False)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)


# --- Relojes y hora (instalación en sitio) ---

class Dispositivo(Base):
    """Reloj checador (ADMS o bridge) o terminal virtual (kiosco). Se da de alta solo al primer contacto
    y queda 'pendiente' hasta que un administrador lo autoriza: sin autorizar, sus checadas no se aceptan
    (el reloj las conserva en memoria y las reenvía cuando se autoriza)."""
    __tablename__ = "dispositivos"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    sn = Column(String, unique=True, nullable=False, index=True)
    nombre = Column(String)                    # ej. "Lobby recepción"
    sucursal = Column(String)
    tipo = Column(String, default="adms")      # adms | bridge | kiosco
    autorizado = Column(Boolean, default=False)
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime)
    ultima_conexion = Column(DateTime)         # último latido (getrequest / handshake / sync del bridge)
    ultima_checada = Column(DateTime)
    ip = Column(String)
    info = Column(String)                      # firmware, modelo, etc. tal como lo reporta el reloj
    desfase_estimado_seg = Column(Integer)     # hora del servidor - hora del reloj (positivo = reloj atrasado)
    desfase_medido_en = Column(DateTime)
    ultimo_ajuste_hora = Column(DateTime)
    ajuste_pendiente = Column(Boolean, default=False)  # para el bridge: ajustar la hora en el próximo sync


class Ajuste(Base):
    """Ajustes que se cambian desde la pantalla, sin editar el .env ni reiniciar (p. ej. servidores NTP).
    Si una clave no está aquí, se usa el valor del .env."""
    __tablename__ = "ajustes"
    clave = Column(String, primary_key=True)
    valor = Column(Text)
    actualizado_en = Column(DateTime)
    actualizado_por = Column(String)   # email de quien lo cambió


class ChecadaSinEmpleado(Base):
    """Solo inserción: checadas que mandó un reloj con un número que no tiene empleado activo.
    Al reloj se le responde OK (borra su memoria), así que esta es la única copia. Al dar de alta
    o reactivar al empleado se pasan a `registros` (integridad.reprocesar_sin_empleado)."""
    __tablename__ = "checadas_sin_empleado"
    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    id_reloj = Column(String, nullable=False, index=True)
    hora_dispositivo = Column(DateTime, nullable=False)
    tipo_registro = Column(String)
    dispositivo_sn = Column(String)
    origen = Column(String)          # reloj | bridge
    payload_crudo = Column(Text)
    recibido_en = Column(DateTime, nullable=False, index=True)


class RevisionHora(Base):
    """Bitácora de solo inserción: cada revisión de la hora del servidor contra NTP.
    Sirve como evidencia de que la hora con la que se registraron las checadas era correcta."""
    __tablename__ = "revisiones_hora"
    id = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(DateTime, nullable=False, index=True)   # hora local del servidor al revisar
    servidor_ntp = Column(String)
    offset_ms = Column(Integer)      # NTP - reloj del servidor (positivo = el servidor va atrasado)
    rtt_ms = Column(Integer)
    estado = Column(String)          # ok | desfasado | sin_respuesta
    detalle = Column(String)

"""Configuración por empresa del checador.

Todo lo que antes estaba fijo para un cliente (nombre, correos, corte del día
operativo, descuento de comida) se lee aquí desde variables de entorno, para que
el mismo código sirva a cualquier empresa.
"""
import os


def _bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "si", "sí", "yes", "on")


# Identidad de la empresa
EMPRESA_NOMBRE = os.environ.get("EMPRESA_NOMBRE", "Hotel Alameda")
CORREO_RH = os.environ.get("CORREO_RH", "rh@demo.smartopsia.com")

# Reglas de jornada
# Hora (0-23) en que empieza el día operativo. Las checadas antes de esta hora
# cuentan para el día anterior (turnos nocturnos). 0 = día calendario normal.
CORTE_DIA_OPERATIVO_HORA = int(os.environ.get("CORTE_DIA_OPERATIVO_HORA", "6"))
# Si hay 4 checadas o más, restar el tiempo entre la 2a y la 3a (comida).
DESCONTAR_COMIDA = _bool("DESCONTAR_COMIDA", True)

# Envío de reportes por correo (apagado en modo demo)
MODO_DEMO = _bool("MODO_DEMO", True)
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
REMITENTE = os.environ.get(
    "REMITENTE", f"Control de Asistencia {EMPRESA_NOMBRE} <noreply@smartopsia.com>"
)
REPLY_TO = os.environ.get("REPLY_TO", CORREO_RH)

# Identidad fiscal (aparece en reportes de inspección y en el acuerdo)
EMPRESA_RFC = os.environ.get("EMPRESA_RFC", "XAXX010101000")
EMPRESA_DOMICILIO = os.environ.get("EMPRESA_DOMICILIO", "Domicilio de demostración")

# --- Integridad de la hora (S03) ---
# Zona horaria del centro de trabajo. La hora del servidor (NTP) se convierte a esta zona.
ZONA_HORARIA = os.environ.get("ZONA_HORARIA", "America/Tijuana")
# 'servidor': la hora oficial es cuando la checada llega al servidor (si llega a tiempo).
# 'dispositivo': siempre la del reloj (no recomendado para prueba plena).
FUENTE_HORA = os.environ.get("FUENTE_HORA", "servidor")
# Si la checada llega con más de este desfase (reloj sin internet), se usa la hora
# del dispositivo y la checada queda marcada como diferida para revisión.
UMBRAL_DESFASE_MIN = int(os.environ.get("UMBRAL_DESFASE_MIN", "5"))

# --- Origenes autorizados (S03) ---
# Token que debe mandar el bridge local en el header X-Bridge-Token. Vacío = bridge apagado.
BRIDGE_TOKEN = os.environ.get("BRIDGE_TOKEN", "")
# Números de serie que quedan autorizados al arrancar (opcional). Los demás relojes se dan de alta
# solos al conectarse y esperan autorización en la pantalla "Relojes y hora".
DISPOSITIVOS_PERMITIDOS = [s.strip() for s in os.environ.get("DISPOSITIVOS_PERMITIDOS", "").split(",") if s.strip()]
# true = un reloj nuevo queda autorizado al primer contacto (cómodo en demo; en sitio, mejor false)
ACEPTAR_DISPOSITIVOS_NUEVOS = _bool("ACEPTAR_DISPOSITIVOS_NUEVOS", MODO_DEMO)
# Minutos sin latido para considerar un reloj sin conexión
DISPOSITIVO_SIN_CONEXION_MIN = int(os.environ.get("DISPOSITIVO_SIN_CONEXION_MIN", "10"))
# Segundos de diferencia entre un reloj y el servidor a partir de los cuales se avisa y se corrige
UMBRAL_RELOJ_SEG = int(os.environ.get("UMBRAL_RELOJ_SEG", "30"))
# true = el servidor ajusta solo la hora de los relojes que se desvían (como mucho cada 6 h)
AJUSTE_HORA_AUTOMATICO = _bool("AJUSTE_HORA_AUTOMATICO", True)

# --- Hora del servidor contra NTP ---
# Servidores NTP con los que se compara la hora del servidor, separados por coma. En sitio, pon el mismo
# que usa el servidor (p. ej. el controlador de dominio o el router); con internet, uno público.
NTP_SERVIDORES = [s.strip() for s in os.environ.get("NTP_SERVIDORES", "time.cloudflare.com,pool.ntp.org").split(",") if s.strip()]
NTP_INTERVALO_MIN = int(os.environ.get("NTP_INTERVALO_MIN", "10"))
# Diferencia máxima tolerada entre el servidor y NTP, en milisegundos
NTP_UMBRAL_MS = int(os.environ.get("NTP_UMBRAL_MS", "1000"))

# --- Motor de jornada (S05) ---
# JSON con las reglas por año; si no existe se usan las de reglas_jornada.json junto a este archivo.
REGLAS_JORNADA_PATH = os.environ.get("REGLAS_JORNADA_PATH", os.path.join(os.path.dirname(__file__), "reglas_jornada.json"))
# Día en que empieza la semana laboral: 0 = lunes ... 6 = domingo
INICIO_SEMANA = int(os.environ.get("INICIO_SEMANA", "0"))

# --- Kiosco y demo (S09) ---
KIOSCO_HABILITADO = _bool("KIOSCO_HABILITADO", MODO_DEMO)
# Hora (0-23) para regenerar los datos de demo cada día. Vacío = no se reinicia.
DEMO_REINICIO_HORA = os.environ.get("DEMO_REINICIO_HORA", "")

# --- Acuerdo y datos personales (S04, S08) ---
# Si el reloj usa huella o rostro. El sistema web nunca recibe ni guarda biometría:
# el reloj conserva una plantilla matemática (no una imagen) en su memoria.
USA_BIOMETRIA = _bool("USA_BIOMETRIA", True)
MEDIO_REGISTRO = os.environ.get("MEDIO_REGISTRO", "biométrico de huella digital")

# Ventana del día operativo por turno: si es true, cada horario define su propio corte
# (a la mitad de su tiempo libre). Así un turno nocturno que se alarga después de las
# 6:00 no se parte en dos días. Sin horario asignado se usa CORTE_DIA_OPERATIVO_HORA.
CORTE_POR_TURNO = _bool("CORTE_POR_TURNO", True)

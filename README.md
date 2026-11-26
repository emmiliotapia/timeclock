# SmartOps Attendance · checador de asistencia

Control de asistencia para empresas mexicanas, listo para la **reforma a la LFT 2026** (registro
electrónico de jornada, reducción gradual de 48 a 40 horas). Recibe checadas de relojes biométricos
ZKTeco, calcula jornada y tiempo extra con las reglas de cada año y genera los reportes para una
inspección de la STPS.

Se entrega **instalado en el servidor del cliente** (sin depender de internet) y se mantiene con una
póliza anual.

- **Demo:** https://timeclock.smartopsia.com (usuario `admin` o `rrhh`, contraseña `demo1234`; datos
  ficticios que se regeneran cada noche).
- **Guía de usuario** (RH y gerentes): [`docs/GUIA_USUARIO.md`](docs/GUIA_USUARIO.md)
- **Guía de instalación** (técnico): [`docs/GUIA_INSTALACION.md`](docs/GUIA_INSTALACION.md)
- **Relojes compatibles y proveedor:** [`docs/proveedor-checadores-ct.md`](docs/proveedor-checadores-ct.md)
- **Protocolo ADMS de ZKTeco:** [`docs/api_zkteco_protocol.md`](docs/api_zkteco_protocol.md)
- **Arquitectura:** [`docs/architecture.md`](docs/architecture.md)
- **Bitácora (qué se hizo y qué falta):** [`docs/BITACORA.md`](docs/BITACORA.md)

## Cómo está hecho

| Parte | Tecnología | Qué hace |
|---|---|---|
| `backend/` | FastAPI + SQLAlchemy, Python 3.11 | API, recepción de checadas (ADMS `/iclock/*` y bridge), motor de jornada, exportaciones |
| `frontend/` | React + Vite + Tailwind, servido por nginx | Panel; también reenvía `/api` y `/iclock` al backend (único puerto expuesto: 80) |
| Base de datos | PostgreSQL 15 | Checadas en tablas de solo inserción, encadenadas con SHA-256 |
| `respaldo/` | Postgres + openssl | Respaldo diario cifrado, copia externa y prueba de restauración |
| `instalacion/` | Scripts sh / PowerShell | Empaquetar, instalar sin internet, actualizar, configurar NTP |

## Levantar en local (desarrollo)

```bash
cp .env.example .env          # cambia las contraseñas
docker compose up -d --build
docker compose exec checador-backend python seed.py --reset   # datos de demo (Hotel Alameda)
```

- Panel: http://localhost:3110 · usuarios `admin`, `rrhh`, `root` con `SEED_ADMIN_PASSWORD`.
- API: http://localhost:8110/docs
- Pruebas (sin base de datos):
  `docker run --rm -v "$PWD/backend:/app" -w /app checador-backend python -m unittest discover -s tests`

## Cumplimiento (reforma LFT 2026)

| Qué | Dónde |
|---|---|
| Checadas inmutables: cadena SHA-256 y triggers que bloquean UPDATE/DELETE | `integridad.py`, `migraciones.py`; pantalla **Auditoría** |
| Correcciones con motivo, usuario y fecha (nunca se edita el original) | `cumplimiento.py`; Corregir/Anular/Checada olvidada en el **Panel en vivo** |
| Acuerdo del trabajador y aviso de privacidad (firma, PIN o acuse) | `textos/`, **Directorio → Acuerdo** |
| Jornada 48 → 40 h por año, extra dobles y triples, domingo, descanso | `reglas_jornada.json`, `jornada.py`; **Jornada y Ley 40 h** |
| Exportación para inspección STPS (CSV, Excel, PDF con sello) | `exportadores.py`; **Reportes e inspección** |
| Hora oficial del servidor (NTP) y control de relojes | `dispositivos.py`; **Relojes y hora** |
| Respaldo diario cifrado y prueba de restauración | `respaldo/`, archivos en `./respaldos` |

Los parámetros legales de `reglas_jornada.json` deben validarse con un abogado laboral.

## Configuración por empresa (`.env`)

| Variable | Qué hace |
|---|---|
| `EMPRESA_NOMBRE`, `EMPRESA_DOMINIO`, `CORREO_RH` | Marca en el panel, el PDF y los correos |
| `EMPRESA_RFC`, `EMPRESA_DOMICILIO` | Encabezado de los reportes para la STPS |
| `ZONA_HORARIA`, `NTP_SERVIDORES`, `UMBRAL_DESFASE_MIN` | Hora oficial y retraso a partir del cual una checada queda "diferida" |
| `CORTE_DIA_OPERATIVO_HORA` | Hora en que empieza el día operativo (6 = la madrugada cuenta para el día anterior) |
| `DESCONTAR_COMIDA`, `CORTE_POR_TURNO`, `INICIO_SEMANA` | Reglas de cálculo de jornada |
| `DISPOSITIVOS_PERMITIDOS`, `ACEPTAR_DISPOSITIVOS_NUEVOS`, `BRIDGE_TOKEN` | Qué relojes se aceptan solos y token del bridge |
| `USA_BIOMETRIA`, `MEDIO_REGISTRO` | Textos del acuerdo y consentimiento biométrico |
| `FRONTEND_IP`, `FRONTEND_PORT` | Dónde escucha el panel (`0.0.0.0` = red local; lo pone el instalador) |
| `RESPALDO_CLAVE`, `RESPALDO_HORA`, `RETENCION_*`, `RESPALDO_*_EXTERNO` | Respaldo cifrado, retención y copia a USB/NAS |
| `SMTP_*`, `REMITENTE`, `REPLY_TO` | Envío de reportes por correo (solo con `MODO_DEMO=false`) |
| `MODO_DEMO`, `DEMO_REINICIO_HORA` | Demo: credenciales en el login y datos regenerados cada día. **Nunca en un cliente** |

## Demo pública

Corre en el VPS de SmartOps con `docker-compose.vps.yml` (sin puertos al host, límites de memoria).
Cómo actualizarla: `/root/docs/INFRA_MAP.md` en el VPS, sección `timeclock.smartopsia.com`.

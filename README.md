# Checador de asistencia · demo SmartOps

Copia limpia del checador que corre en producción para un cliente, convertida en plantilla para ofrecerla a otras empresas. Las reglas de negocio están en el spec: `specs/checador-demo/spec.md`.

- **Backend:** FastAPI + PostgreSQL 15. Recibe checadas de relojes ZKTeco/SilkBio por protocolo ADMS (`/iclock/*`) o por el bridge local (`scratch/bridge_client.py`).
- **Frontend:** React + Vite + Tailwind. Tiene directorio, áreas, horarios, reportes y configuración.
- **Datos:** no trae datos reales. `backend/seed.py` genera una empresa ficticia (Hotel Alameda: 4 áreas, 30 empleados y 4 semanas de checadas con retardos, faltas, olvidos y horas extra).

## Levantar en local

```bash
cp .env.example .env          # cambia las contraseñas
docker-compose up -d --build
docker-compose exec checador-backend python seed.py          # --reset para regenerar
```

- Panel: http://localhost:3110. Usuarios `admin`, `rrhh` y `root`, con la contraseña `SEED_ADMIN_PASSWORD`.
- API: http://localhost:8110/docs

- Kiosco para checar sin reloj: http://localhost:3110/kiosco

## Cumplimiento (reforma LFT 2026)

| Qué | Dónde |
|---|---|
| Checadas inmutables: cadena SHA-256 y triggers que bloquean UPDATE/DELETE | `integridad.py`, `migraciones.py`; pantalla **Auditoría** |
| Correcciones con motivo, usuario y fecha (nunca se edita el original) | `cumplimiento.py`; botones Corregir/Anular en el Panel en Vivo |
| Acuerdo del trabajador y aviso de privacidad (firma, PIN o acuse) | `textos/`, **Directorio → Acuerdo** |
| Jornada 48 → 40 h por año, extra dobles y triples, domingo, descanso | `reglas_jornada.json`, `jornada.py`; pantalla **Jornada y Ley 40 h** |
| Exportación para inspección STPS (CSV, Excel, PDF con sello) | `exportadores.py`; pantalla **Reportes e Inspección** |
| Respaldo diario cifrado y prueba de restauración | `respaldo/`, archivos en `./respaldos` |

Probar una restauración (no toca la base en uso):

```bash
docker exec checador_demo_respaldo restaurar.sh /respaldos/diario/<archivo>.dump.enc
```

Guarda `RESPALDO_CLAVE` fuera del servidor y copia `./respaldos` a otro lugar: sin la clave no se pueden abrir.

## Configuración por empresa (`.env`)

| Variable | Qué hace |
|---|---|
| `EMPRESA_NOMBRE`, `EMPRESA_DOMINIO`, `CORREO_RH` | Marca en el panel, el PDF y los correos |
| `CORTE_DIA_OPERATIVO_HORA` | Hora en que empieza el día operativo (6 = las checadas de madrugada cuentan para el día anterior; 0 = día calendario) |
| `DESCONTAR_COMIDA` | Resta el tiempo entre la 2.ª y la 3.ª checada |
| `MODO_DEMO` | `true` = no envía correos reales, muestra credenciales en el login, lista empleados en el kiosco y regenera los datos cada día a `DEMO_REINICIO_HORA` |
| `ZONA_HORARIA`, `UMBRAL_DESFASE_MIN` | Hora oficial del servidor y retraso a partir del cual una checada queda "diferida" |
| `DISPOSITIVOS_PERMITIDOS`, `BRIDGE_TOKEN` | Relojes aceptados (SN) y token del bridge local |
| `EMPRESA_RFC`, `EMPRESA_DOMICILIO` | Encabezado de los reportes para la STPS |
| `USA_BIOMETRIA`, `MEDIO_REGISTRO` | Textos del acuerdo y consentimiento biométrico |
| `RESPALDO_CLAVE`, `RESPALDO_HORA`, `RETENCION_*` | Respaldo cifrado y cuántos días se guarda |
| `SMTP_*`, `REMITENTE`, `REPLY_TO` | Envío real de reportes (solo con `MODO_DEMO=false`) |

## Qué se quitó respecto a producción

- Empleados reales (`bd_empleados.xlsx`), SQL de limpieza y scripts de mantenimiento propios del cliente.
- Contraseñas escritas en el código (Gmail y usuarios del seed), que ahora salen de variables de entorno.
- Nombre, colores, logo, correos e IPs del cliente.
- El proxy de desarrollo de Vite, que apuntaba a la API de producción y ahora apunta a `localhost:8110`.

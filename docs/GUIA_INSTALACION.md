# Guía de instalación · SmartOps Attendance (checador)

Para el técnico que instala el sistema en el **servidor del cliente**. El sistema corre en la red
local del cliente, sin depender de internet ni de la PC de nadie, y se mantiene con la póliza anual.

## 1. Lo que necesitas

| Qué | Mínimo | Recomendado |
|---|---|---|
| Servidor | Linux (Ubuntu 22.04 o 24.04) con Docker y el plugin `docker compose` | PC o mini servidor dedicado, siempre encendido, con no-break |
| Memoria / disco | 2 GB RAM, 20 GB libres | 4 GB RAM, 50 GB (los respaldos semanales se guardan 5 años) |
| Red | IP fija en la red del cliente | Reservada en el router (DHCP estático) |
| Hora | Acceso a un servidor NTP | El NTP del cliente (su router o controlador de dominio) |
| Relojes | ZKTeco con **ADMS/Push** y TCP/IP | Ver `docs/proveedor-checadores-ct.md` |
| Respaldo externo | Opcional | USB o NAS montado en el servidor |

El sistema usa **un solo puerto en la red: el 80**. Por ahí entran el panel (navegador) y los
relojes. La base de datos y el backend no se publican.

## 2. Preparar el paquete (en la oficina, antes de ir)

```bash
cd tenants/checador-demo            # o la raíz del repo timeclock
./instalacion/empaquetar.sh "Nombre de la Empresa"      # versión = fecha de hoy
```

Resultado: `dist/checador-<versión>.tar.gz` (~330 MB) con las imágenes ya construidas (incluye
Postgres), `docker-compose.yml`, los scripts y el `LEEME.txt`. **No lleva código fuente.** Cópialo
a una USB.

## 3. Instalar (en el servidor del cliente)

```bash
tar xzf checador-<versión>.tar.gz
cd checador-<versión>
sudo ./instalar.sh
```

El instalador:
1. Carga las imágenes (no descarga nada).
2. Pregunta empresa, zona horaria, servidor NTP, correo y contraseña del administrador
   (si la dejas vacía, genera una).
3. Crea el `.env` con contraseñas aleatorias (base de datos, sesiones y clave de respaldos).
4. Levanta el sistema y crea la empresa y el primer administrador, **sin datos de demo**.
5. Muestra la dirección para entrar (`http://<ip-del-servidor>/`) y la contraseña generada.
   **Anótala: no se vuelve a mostrar.**

> **Guarda una copia del `.env` fuera del servidor** (en la carpeta del cliente en SmartOps).
> Tiene `RESPALDO_CLAVE`: sin ella **los respaldos no se pueden abrir**.

Si el puerto 80 ya está ocupado: `sudo FRONTEND_PORT=8080 ./instalar.sh` y entra por
`http://<ip>:8080/` (los relojes también usan ese puerto).

## 4. Hora oficial

La hora que cuenta es la del servidor, así que el servidor debe tomar su hora del NTP del cliente:

```bash
sudo ./configurar_ntp.sh 192.168.1.1       # Linux (chrony o systemd-timesyncd)
.\configurar_ntp.ps1 192.168.1.1           # Windows (PowerShell como administrador)
```

Luego, en el panel: **Relojes y hora → Servidor de hora → Probar** y **Guardar**. Solo guarda si el
servidor NTP responde.

## 5. Conectar los relojes (ADMS)

En cada reloj ZKTeco (los nombres del menú cambian un poco según el modelo):

1. **Menú → Comunicación → Ethernet**: IP fija del reloj en la red del cliente.
2. **Menú → Comunicación → Servidor en la nube / ADMS**:
   - Dirección del servidor: **IP del servidor** (no un nombre de dominio).
   - Puerto: **80** (o el que usaste en `FRONTEND_PORT`).
   - Desactiva "Habilitar nombre de dominio" y el proxy.
3. Reinicia el reloj. En menos de un minuto aparece en el panel en **Relojes y hora** como
   **pendiente**.
4. Un administrador lo **autoriza**. Desde ese momento se aceptan sus checadas; las que hizo antes de
   autorizarlo las guarda el reloj y las manda al autorizarlo.
5. Ponle nombre y sucursal (lápiz), y usa **Ajustar hora** para ponerle la hora del servidor.

Relojes **sin ADMS** (solo TCP/IP, puerto 4370): se conectan con el conector local (bridge,
`scratch/bridge_client.py`). No viene en el paquete estándar; lo instala SmartOps cuando hace falta.

## 6. Dar de alta la operación

En el panel, con el administrador:
1. **Configuración → Usuarios**: crea los usuarios de RH y de los gerentes (ver roles en la guía de
   usuario).
2. **Departamentos** y **Turnos y horarios**.
3. **Directorio**: da de alta a los trabajadores con el **mismo número** que tienen en el reloj.
4. **Directorio → Acuerdo** de cada trabajador (registro electrónico y aviso de privacidad). Sin
   acuerdo firmado el registro no tiene prueba plena.

## 7. Respaldos

- Salen **solos cada día** (hora `RESPALDO_HORA`, por defecto 03:00), cifrados, a `./respaldos`.
  Se guardan 35 días los diarios y 5 años los semanales.
- **Copia fuera del servidor** (muy recomendable): monta un USB o NAS y en `.env` pon
  ```
  RESPALDO_MONTAJE_EXTERNO=/mnt/respaldos
  RESPALDO_DESTINO_EXTERNO=/externo
  ```
  y aplica con `docker compose up -d`.
- **Probar que un respaldo sí se restaura** (no toca la base en uso; hazlo en cada visita de póliza):
  ```bash
  docker compose exec checador-respaldo restaurar.sh /respaldos/diario/<archivo>.dump.enc
  ```

## 8. Actualizar (póliza)

```bash
sudo ./actualizar.sh /ruta/a/checador-<nueva>/imagenes.tar.gz <nueva-versión>
```

Primero saca un respaldo, luego carga la versión nueva y reinicia. Los cambios de la base de datos
corren solos al arrancar. Si algo sale mal, regresa poniendo la versión anterior en `VERSION` del
`.env` y `docker compose up -d` (las imágenes anteriores se quedan cargadas).

## 9. Día a día y problemas comunes

```bash
docker compose ps                          # ¿todo arriba?
docker compose logs -f checador-backend    # qué está pasando (Ctrl+C para salir)
docker compose restart                     # reiniciar
```

| Síntoma | Qué revisar |
|---|---|
| No abre el panel desde otra PC | IP del servidor, puerto 80 abierto en el firewall (`sudo ufw allow 80/tcp`), `FRONTEND_IP=0.0.0.0` en `.env` |
| El reloj no aparece en Relojes | IP y puerto del servidor en el reloj, que el reloj tenga red (ping), firewall |
| Reloj "pendiente" | Falta autorizarlo (administrador) |
| Reloj "sin conexión" | Se apagó o perdió red; sus checadas se guardan en el reloj y llegan al volver |
| Checadas **diferidas** | Llegaron tarde del reloj (estuvo sin red). Se marcan para revisión; no es error |
| Aviso de hora del servidor | El NTP no responde: revisa `configurar_ntp.sh` y **Relojes y hora → Probar** |
| Reloj con hora distinta | **Ajustar hora** en Relojes y hora |

## 10. Qué NO hacer

- No borrar ni editar checadas en la base de datos: está bloqueado a propósito (prueba plena) y
  rompería la verificación de integridad.
- No dejar `MODO_DEMO=true` en un cliente (muestra credenciales y regenera los datos cada noche).
- No exponer el sistema a internet sin HTTPS.
- No perder el `.env`.

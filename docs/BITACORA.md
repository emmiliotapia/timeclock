# Bitácora

Lo más reciente arriba. Detalle de slices y decisiones: `specs/checador-demo/spec.md` en el monorepo
f.r.i.d.a.y.

## 2026-11-25 · Listo para trabajarse e instalarse

**Hecho**
- Revisión de código completa (8 hallazgos) y sus arreglos: respaldo que ya no falla en silencio,
  permisos de ROOT, checadas de números sin empleado, comandos a todos los relojes, hora automática
  sin desfase, 13 pruebas en `backend/tests`.
- Hora oficial: NTP del cliente desde la pantalla y por script (Linux y Windows).
- Paquete de instalación en sitio sin internet (`instalacion/`), con respaldo a USB/NAS y
  actualización con respaldo previo.
- Diseño: tema claro azul marino, modo oscuro "azul noche", inicio "Requiere atención /
  Cumplimiento / En turno", menú de celular, fuentes empaquetadas.
- Se quitó el **kiosco web**: sin biométrico no prueba quién checó.
- Arreglos de red para instalación: el panel abre desde la red local y los relojes entregan por el
  puerto 80 (`/iclock`).
- Demo pública: https://timeclock.smartopsia.com (los relojes nuevos quedan pendientes, no se
  aceptan solos).
- Guías de usuario e instalación, catálogo del proveedor CT con compatibilidad.

**Pendiente**
- Primera instalación real siguiendo `GUIA_INSTALACION.md`, probando desde otra PC y con un reloj
  real.
- Probar un ZKTeco UA860ID y un K30 con el demo antes de ofrecerlos.
- HTTPS en la red local, pruebas en CI, soporte remoto auditado, validación legal.
- Seguridad antes de un segundo cliente: `tenant_id` en cuerpos POST, CORS, rol de Postgres sin
  superusuario.

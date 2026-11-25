"""Módulo de Asignación de Correos a Encargados de Área y Disparo Semanal de Checadas con PDF adjunto.
Ubicación: skills/checador-attendance-analyst/scripts/weekly_attendance_dispatcher.py

Aplica el cálculo idéntico al backend de Reportes del Checador:
- Deducción de día operativo (06:00 AM)
- Detección de Entrada, Salida a Comer, Regreso de Comer, Salida final
- Cálculo exacto de Horas Trabajadas (descontando comida)
- Generación de PDF en 9 columnas idéntico al frontend.
"""

import sys
import os
import subprocess
import smtplib
from collections import defaultdict
from datetime import datetime, timedelta, time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication

sys.path.append(os.path.dirname(__file__))
from generate_attendance_pdf import generate_attendance_pdf
import config

SSH_HOST = os.environ.get("SSH_HOST", "")  # vacío = la BD corre en esta máquina
DB_CONTAINER = os.environ.get("DB_CONTAINER", "checador_demo_db")
GMAIL_USER = os.environ.get("SMTP_USER", "")
GMAIL_PASS = os.environ.get("SMTP_PASS", "")
SENDER_DISPLAY = config.REMITENTE
REPLY_TO = config.REPLY_TO

def run_psql(sql: str) -> str:
    escaped_sql = sql.replace('"', '\\"')
    remote_cmd = f'docker exec {DB_CONTAINER} psql -U postgres -d smartops_attendance -c "{escaped_sql}"'
    full_cmd = ["ssh", "-o", "ConnectTimeout=8", SSH_HOST, remote_cmd] if SSH_HOST else ["sh", "-c", remote_cmd]
    res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=15)
    if res.returncode != 0:
        raise RuntimeError(f"Error en BD Checador: {res.stderr.strip()}")
    return res.stdout.strip()

def list_areas_and_emails():
    sql = "SELECT id, nombre_area, correo_responsable FROM areas ORDER BY nombre_area;"
    return run_psql(sql)

def set_area_email(nombre_area: str, correo: str):
    sql = f"UPDATE areas SET correo_responsable = '{correo.strip()}' WHERE UPPER(nombre_area) = UPPER('{nombre_area.strip()}');"
    run_psql(sql)
    return f"[OK] Correo '{correo}' asignado con éxito al área '{nombre_area}'."

def get_aggregated_weekly_days_for_area(nombre_area: str):
    """
    Obtiene los registros brutos de los últimos 7 días y aplica el algoritmo
    de 'exportar_reporte_detallado' del backend.
    """
    sql = (
        "SELECT r.id, e.id as emp_id, e.nombre_completo, e.id_reloj, a.nombre_area, "
        "TO_CHAR(r.timestamp_checada, 'YYYY-MM-DD HH24:MI:SS') as fecha_hora "
        "FROM registros r "
        "JOIN empleados e ON r.empleado_id = e.id "
        "JOIN areas a ON e.area_id = a.id "
        f"WHERE UPPER(a.nombre_area) = UPPER('{nombre_area}') "
        "AND e.activo IS TRUE "
        "AND r.timestamp_checada >= NOW() - INTERVAL '7 days' "
        "ORDER BY r.timestamp_checada ASC;"
    )
    raw = run_psql(sql)
    lines = [l for l in raw.splitlines() if l.strip() and not l.startswith("(") and not l.startswith("-")]

    raw_records = []
    for line in lines[1:]:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 6:
            try:
                dt = datetime.strptime(parts[5], "%Y-%m-%d %H:%M:%S")
                raw_records.append({
                    "emp_id": parts[1],
                    "nombre": parts[2],
                    "reloj": parts[3],
                    "area": parts[4],
                    "dt": dt
                })
            except Exception:
                continue

    # Agrupar por (emp_id, fecha_operativa)
    # Día operativo: empieza a la hora de corte configurada
    agrupados = defaultdict(list)
    for reg in raw_records:
        fecha_operativa = reg["dt"].date()
        if reg["dt"].time() < time(config.CORTE_DIA_OPERATIVO_HORA, 0):
            fecha_operativa -= timedelta(days=1)
        key = (reg["emp_id"], fecha_operativa)
        agrupados[key].append(reg)

    result = []
    for (emp_id, fecha), daily_regs in agrupados.items():
        daily_regs.sort(key=lambda r: r["dt"])
        count = len(daily_regs)

        reg_entrada = daily_regs[0]
        reg_salida = daily_regs[-1] if count > 1 else None

        hora_entrada = reg_entrada["dt"].strftime("%H:%M:%S")
        hora_salida = reg_salida["dt"].strftime("%H:%M:%S") if reg_salida else ""

        hora_salida_comer = ""
        hora_regreso_comer = ""
        horas_trabajadas = ""

        if count >= 3:
            hora_salida_comer = daily_regs[1]["dt"].strftime("%H:%M:%S")
        if count >= 4:
            hora_regreso_comer = daily_regs[2]["dt"].strftime("%H:%M:%S")

        if reg_salida:
            total_seconds = (reg_salida["dt"] - reg_entrada["dt"]).total_seconds()
            if config.DESCONTAR_COMIDA and count >= 4:
                comida_seconds = (daily_regs[2]["dt"] - daily_regs[1]["dt"]).total_seconds()
                total_seconds = max(0, total_seconds - comida_seconds)

            horas = int(total_seconds // 3600)
            mins = int((total_seconds % 3600) // 60)
            horas_trabajadas = f"{horas:02d}:{mins:02d}"

        result.append({
            "empleado": reg_entrada["nombre"],
            "id_reloj": reg_entrada["reloj"],
            "area": reg_entrada["area"],
            "fecha": fecha.strftime("%Y-%m-%d"),
            "entrada": hora_entrada,
            "salida_comer": hora_salida_comer,
            "regreso_comer": hora_regreso_comer,
            "salida": hora_salida,
            "horas_trabajadas": horas_trabajadas
        })

    # Ordenar por fecha y luego nombre
    result.sort(key=lambda x: (x["fecha"], x["empleado"]))
    return result

def send_email_with_pdf(destinatario: str, nombre_area: str, aggregated_days: list):
    if not destinatario or "@" not in destinatario:
        print(f"[SKIP] El área '{nombre_area}' no tiene correo asignado.")
        return False

    start_date = (datetime.now() - timedelta(days=7)).strftime("%d/%m/%Y")
    end_date = datetime.now().strftime("%d/%m/%Y")
    now_str = datetime.now().strftime("%d/%b/%Y %H:%M")

    # 1. Generar el PDF oficial con el modelo de 9 columnas
    pdf_bytes = generate_attendance_pdf(nombre_area, aggregated_days, start_date, end_date)
    pdf_filename = f"reporte_asistencia_{nombre_area.lower().replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.pdf"

    # 2. Plantilla ejecutiva con compatibilidad total para Modo Oscuro y Modo Claro
    # Se usan colores sólidos (#ffffff de fondo para la tarjeta o #ffffff con textos en #111827 bien contrastados)
    # y en el banner se fuerza color blanco puro #ffffff con !important para que Outlook / webmail no lo oscurezca.
    html_content = f"""
    <!DOCTYPE html>
    <html lang="es">
      <head>
        <meta charset="utf-8">
        <meta name="color-scheme" content="light dark">
        <meta name="supported-color-schemes" content="light dark">
      </head>
      <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f1f5f9; margin: 0; padding: 24px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" align="center" style="max-width: 620px; margin: 0 auto; background-color: #ffffff; border-radius: 12px; overflow: hidden; border: 1px solid #cbd5e1; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1);">
          
          <!-- Banner Header con fondo oscuro explícito y textos en blanco brillante -->
          <tr>
            <td style="background-color: #0f172a; padding: 26px 28px; border-bottom: 3px solid #b8860b;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td>
                    <span style="display: inline-block; background-color: #b8860b; color: #ffffff !important; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: 700; letter-spacing: 1px; text-transform: uppercase;">
                      Sistema Biom&eacute;trico Inteligente
                    </span>
                    <h1 style="color: #ffffff !important; margin: 10px 0 0 0; font-size: 20px; font-weight: 700; line-height: 1.3;">
                      {config.EMPRESA_NOMBRE} &mdash; Reporte Semanal de Asistencia
                    </h1>
                    <p style="color: #cbd5e1 !important; margin: 8px 0 0 0; font-size: 13px; font-weight: 500;">
                      &Aacute;rea: <span style="color: #ffffff !important; font-weight: 700; background-color: #334155; padding: 2px 8px; border-radius: 4px;">{nombre_area}</span>
                      &nbsp;&bull;&nbsp;
                      Per&iacute;odo: <span style="color: #ffffff !important; font-weight: 600;">{start_date} al {end_date}</span>
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Cuerpo del Correo -->
          <tr>
            <td style="padding: 28px; background-color: #ffffff;">
              <p style="color: #1e293b !important; font-size: 15px; line-height: 1.5; margin: 0 0 12px 0;">
                Estimado(a) Encargado(a) del &aacute;rea de <strong>{nombre_area}</strong>,
              </p>
              <p style="color: #334151 !important; font-size: 14px; line-height: 1.6; margin: 0 0 20px 0;">
                Adjunto a este mensaje encontrar&aacute; el reporte oficial en formato <strong>PDF</strong> con el concentrado semanal de checadas y horas computadas de su personal (Entrada, Comida, Salida y Horas Totales):
              </p>

              <!-- Tarjeta de Descarga de PDF -->
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: #f8fafc; border: 1px dashed #94a3b8; border-radius: 8px; margin: 16px 0 24px 0;">
                <tr>
                  <td align="center" style="padding: 20px;">
                    <span style="font-size: 32px; line-height: 1;">&#128196;</span>
                    <div style="font-size: 15px; font-weight: 700; color: #0f172a !important; margin-top: 8px;">
                      {pdf_filename}
                    </div>
                    <div style="font-size: 12px; color: #64748b !important; margin-top: 4px;">
                      Total de jornadas registradas: <strong style="color: #0f172a !important;">{len(aggregated_days)}</strong>
                    </div>
                  </td>
                </tr>
              </table>

              <!-- Callout informativo -->
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color: #eff6ff; border-left: 4px solid #2563eb; border-radius: 4px;">
                <tr>
                  <td style="padding: 14px 16px;">
                    <p style="margin: 0; font-size: 13px; color: #1e40af !important; line-height: 1.5;">
                      <strong>Nota de Control:</strong> Cualquier aclaraci&oacute;n, omisi&oacute;n de checada o incidencia con el personal, favor de canalizarla directamente con <strong>Recursos Humanos</strong> (<a href="mailto:{config.CORREO_RH}" style="color: #2563eb; text-decoration: underline;">{config.CORREO_RH}</a>).
                    </p>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 18px 24px; text-align: center;">
              <p style="margin: 0; font-size: 11px; color: #64748b !important; line-height: 1.5;">
                Reporte autom&aacute;tico generado por <strong>SmartOps Attendance Core (F.R.I.D.A.Y.)</strong>.<br/>
                Favor de no responder directamente a este correo (noreply).
              </p>
            </td>
          </tr>

        </table>
      </body>
    </html>
    """

    msg = MIMEMultipart("mixed")
    msg["Subject"] = f"📋 [PDF] Reporte Semanal de Asistencia — Área {nombre_area} ({config.EMPRESA_NOMBRE})"
    msg["From"] = SENDER_DISPLAY
    msg["To"] = destinatario
    msg["Reply-To"] = REPLY_TO

    msg.attach(MIMEText(html_content, "html"))

    part_pdf = MIMEApplication(pdf_bytes, Name=pdf_filename)
    part_pdf['Content-Disposition'] = f'attachment; filename="{pdf_filename}"'
    msg.attach(part_pdf)

    if config.MODO_DEMO:
        print(f"[DEMO] No se envía correo real. Se habría enviado a {destinatario} ({nombre_area}).")
        return False
    print(f"[*] Enviando reporte oficial en PDF a {destinatario} ({nombre_area})...")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(GMAIL_USER, GMAIL_PASS)
        server.sendmail(GMAIL_USER, [destinatario], msg.as_string())
    print(f"[ENVIADO] PDF oficial entregado con éxito a {destinatario} ({nombre_area}).")
    return True

def dispatch_all():
    raw_areas = run_psql("SELECT nombre_area, correo_responsable FROM areas WHERE correo_responsable IS NOT NULL AND correo_responsable != '' ORDER BY nombre_area;")
    lines = [l for l in raw_areas.splitlines() if l.strip() and not l.startswith("(") and not l.startswith("-")]
    print(f"[*] Iniciando despacho de reportes semanales en PDF a {len(lines)-1} áreas...")
    for line in lines[1:]:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 2:
            area = parts[0]
            email = parts[1]
            aggregated_days = get_aggregated_weekly_days_for_area(area)
            send_email_with_pdf(email, area, aggregated_days)

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "list"
    if action == "list":
        print("=== MATRIZ DE ÁREAS Y CORREOS ASIGNADOS ===")
        print(list_areas_and_emails())
    elif action == "set-email":
        if len(sys.argv) < 4:
            print("Uso: python weekly_attendance_dispatcher.py set-email \"NOMBRE_AREA\" \"correo@dominio.com\"")
        else:
            print(set_area_email(sys.argv[2], sys.argv[3]))
    elif action == "send-test":
        area = sys.argv[2] if len(sys.argv) > 2 else "SISTEMAS"
        sql = f"SELECT correo_responsable FROM areas WHERE UPPER(nombre_area) = UPPER('{area}');"
        raw_lines = [l.strip() for l in run_psql(sql).splitlines() if l.strip() and not l.startswith("(") and not l.startswith("-")]
        email_dest = raw_lines[1] if len(raw_lines) > 1 else ""
        aggregated_days = get_aggregated_weekly_days_for_area(area)
        send_email_with_pdf(email_dest, area, aggregated_days)
    elif action == "dispatch-all":
        dispatch_all()

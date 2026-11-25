"""Generador de PDF de asistencia con el MODELO EXACTO del Frontend.
Columnas:
[ Empleado | ID | Área | Fecha | Entrada | Sal. Comida | Reg. Comida | Salida | Horas Totales ]
Aplica la regla del día operativo (hora de corte configurable) y la deducción de comida.
"""
import io
try:
    from . import config  # dentro del backend (paquete app)
except ImportError:
    import config  # script suelto (weekly_attendance_dispatcher)
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

def generate_attendance_pdf(nombre_area: str, aggregated_days: list, start_date: str, end_date: str) -> bytes:
    buffer = io.BytesIO()
    # Orientación horizontal (landscape) para que quepan las 9 columnas con legibilidad perfecta
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=28,
        rightMargin=28,
        topMargin=28,
        bottomMargin=28
    )

    styles = getSampleStyleSheet()
    
    # Estilos tipográficos
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=20,
        textColor=colors.HexColor('#B8860B') # Dorado
    )
    subtitle_style = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#4B5563')
    )
    header_cell_style = ParagraphStyle(
        'HeaderCell',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#D4A526') # Dorado sobre fondo oscuro
    )
    cell_style = ParagraphStyle(
        'BodyCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#111827')
    )
    cell_emp_style = ParagraphStyle(
        'BodyCellEmp',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#111827')
    )
    cell_time_style = ParagraphStyle(
        'BodyCellTime',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#1E3A8A'), # Azul elegante para horas
        alignment=1 # Centrado
    )
    cell_total_style = ParagraphStyle(
        'BodyCellTotal',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor('#047857'), # Verde oscuro para horas totales
        alignment=1 # Centrado
    )

    story = []

    # 1. Header Institucional
    story.append(Paragraph(f"{config.EMPRESA_NOMBRE.upper()} — REPORTE SEMANAL DE ASISTENCIA Y JORNADAS", title_style))
    story.append(Spacer(1, 3))
    
    gen_time = datetime.now().strftime("%d/%m/%Y %H:%M")
    info_text = (
        f"<b>Rango de Fechas:</b> {start_date} al {end_date} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Área:</b> {nombre_area} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Total Días/Turnos Registrados:</b> {len(aggregated_days)} &nbsp;&nbsp;|&nbsp;&nbsp; "
        f"<b>Generado:</b> {gen_time}"
    )
    story.append(Paragraph(info_text, subtitle_style))
    story.append(Spacer(1, 12))

    # 2. Las 9 Columnas Exactas del Modelo de Imagen
    table_data = [
        [
            Paragraph("Empleado", header_cell_style),
            Paragraph("ID", header_cell_style),
            Paragraph("Área", header_cell_style),
            Paragraph("Fecha", header_cell_style),
            Paragraph("Entrada", header_cell_style),
            Paragraph("Sal. Comida", header_cell_style),
            Paragraph("Reg. Comida", header_cell_style),
            Paragraph("Salida", header_cell_style),
            Paragraph("Horas Totales", header_cell_style),
        ]
    ]

    for row in aggregated_days:
        table_data.append([
            Paragraph(row.get('empleado', ''), cell_emp_style),
            Paragraph(str(row.get('id_reloj', '')), cell_style),
            Paragraph(row.get('area', nombre_area), cell_style),
            Paragraph(row.get('fecha', ''), cell_style),
            Paragraph(row.get('entrada') or '--:--', cell_time_style),
            Paragraph(row.get('salida_comer') or '--:--', cell_time_style),
            Paragraph(row.get('regreso_comer') or '--:--', cell_time_style),
            Paragraph(row.get('salida') or '--:--', cell_time_style),
            Paragraph(row.get('horas_trabajadas') or '--:--', cell_total_style),
        ])

    if len(table_data) == 1:
        table_data.append([
            Paragraph("No se encontraron jornadas registradas en este período.", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
            Paragraph("", cell_style),
        ])

    # Anchos de columna en landscape letter (792 pt total - 56 pt márgenes = 736 pt útiles)
    col_widths = [190, 42, 85, 65, 58, 68, 68, 58, 65]
    
    attendance_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    attendance_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#121419')), # Obsidiana
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9FAFB')]), # Alternado blanco y gris muy sutil
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#D1D5DB')),
    ]))

    story.append(attendance_table)

    story.append(Spacer(1, 10))
    footer_note = Paragraph(
        f"<i>* Reporte oficial generado por SmartOps Attendance Core. Día operativo computado de {config.CORTE_DIA_OPERATIVO_HORA:02d}:00 a {config.CORTE_DIA_OPERATIVO_HORA:02d}:00 del día siguiente. Ante discrepancias o justificaciones, reportar a Recursos Humanos ({config.CORREO_RH}).</i>",
        subtitle_style
    )
    story.append(footer_note)

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes

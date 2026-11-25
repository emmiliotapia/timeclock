"""Exportación para inspección de la STPS (S06).

Las columnas viven en COLUMNAS. Cuando la STPS publique su plantilla oficial
(disposiciones generales, en vigor el 1-ene-2027), se agrega un formato nuevo a
FORMATOS con su propio orden y encabezados, sin tocar el cálculo.

Cada archivo lleva un encabezado con la empresa, el periodo, la fecha de emisión y
el sello de integridad (estado de la cadena de checadas y su último hash).
"""
import csv
import hashlib
import io
from datetime import datetime
from typing import Callable, Dict, List

from . import config

# (clave en el día calculado, encabezado)
COLUMNAS = [
    ("empleado", "Trabajador"),
    ("id_reloj", "No. empleado"),
    ("puesto", "Puesto"),
    ("area", "Área"),
    ("sucursal", "Centro de trabajo"),
    ("fecha", "Fecha"),
    ("dia", "Día"),
    ("tipo_jornada", "Jornada"),
    ("entrada_pactada", "Entrada pactada"),
    ("salida_pactada", "Salida pactada"),
    ("entrada", "Entrada real"),
    ("salida_comida", "Salida a comer"),
    ("regreso_comida", "Regreso de comer"),
    ("salida", "Salida real"),
    ("horas_trabajadas", "Horas trabajadas"),
    ("ordinarias", "Horas ordinarias"),
    ("extra_dobles", "Extra dobles"),
    ("extra_triples", "Extra triples"),
    ("domingo", "Domingo"),
    ("retardo_min", "Retardo (min)"),
    ("notas", "Notas de corrección"),
    ("alertas", "Observaciones"),
]

COLUMNAS_SEMANA = [
    ("empleado", "Trabajador"), ("id_reloj", "No. empleado"), ("area", "Área"), ("sucursal", "Centro de trabajo"),
    ("semana_inicio", "Semana del"), ("semana_fin", "al"), ("tope_semanal", "Tope semanal (h)"),
    ("dias_trabajados", "Días trabajados"), ("horas_trabajadas", "Horas trabajadas"), ("ordinarias", "Ordinarias"),
    ("extra_dobles", "Extra dobles"), ("extra_triples", "Extra triples"), ("domingos_trabajados", "Domingos"),
    ("retardos", "Retardos"), ("cumple", "Cumple límites"),
]


def _valor(v):
    if isinstance(v, bool):
        return "Sí" if v else "No"
    if isinstance(v, list):
        return " | ".join(v)
    return v


def _encabezado(meta: dict) -> List[List[str]]:
    sello = meta["sello"]
    estado = "ÍNTEGRA" if sello.get("integra") else f"ALTERADA en secuencia {sello.get('secuencia')}"
    return [
        ["Registro electrónico de jornada laboral (LFT art. 132 fr. XXXIV)"],
        ["Patrón", config.EMPRESA_NOMBRE, "RFC", config.EMPRESA_RFC],
        ["Domicilio", config.EMPRESA_DOMICILIO],
        ["Periodo", f"{meta['fecha_inicio']} a {meta['fecha_fin']}", "Filtros", meta.get("filtros", "Todos")],
        ["Emitido", meta["emitido"], "Por", meta.get("usuario", "")],
        ["Cadena de checadas", estado, "Checadas verificadas", str(sello.get("total", 0))],
        ["Último hash", sello.get("ultimo_hash", "")],
    ]


def a_csv(dias: List[dict], semanas: List[dict], meta: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    for fila in _encabezado(meta):
        w.writerow(fila)
    w.writerow([])
    w.writerow([h for _, h in COLUMNAS])
    for d in dias:
        w.writerow([_valor(d.get(k, "")) for k, _ in COLUMNAS])
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM para que Excel respete acentos


def a_xlsx(dias: List[dict], semanas: List[dict], meta: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    negrita = Font(bold=True)
    relleno = PatternFill("solid", fgColor="1F2937")
    blanco = Font(bold=True, color="FFFFFF")

    def hoja(ws, columnas, filas):
        for fila in _encabezado(meta):
            ws.append(fila)
        ws["A1"].font = Font(bold=True, size=13)
        ws.append([])
        ws.append([h for _, h in columnas])
        hdr = ws.max_row
        for c in ws[hdr]:
            c.font, c.fill, c.alignment = blanco, relleno, Alignment(wrap_text=True, vertical="center")
        for f in filas:
            ws.append([_valor(f.get(k, "")) for k, _ in columnas])
        ws.freeze_panes = ws.cell(row=hdr + 1, column=2)
        ws.auto_filter.ref = f"A{hdr}:{ws.cell(row=ws.max_row, column=len(columnas)).coordinate}"
        for i, (k, _) in enumerate(columnas, start=1):
            ancho = 40 if k in ("notas", "alertas") else 26 if k == "empleado" else 14
            ws.column_dimensions[ws.cell(row=hdr, column=i).column_letter].width = ancho
        for fila in ws.iter_rows(min_row=1, max_row=7, max_col=1):
            for c in fila:
                c.font = negrita

    ws = wb.active
    ws.title = "Registro diario"
    hoja(ws, COLUMNAS, dias)
    hoja(wb.create_sheet("Resumen semanal"), COLUMNAS_SEMANA, semanas)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def a_pdf(dias: List[dict], semanas: List[dict], meta: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import legal, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak

    st = getSampleStyleSheet()
    chico = ParagraphStyle("chico", parent=st["Normal"], fontSize=6.5, leading=8)
    titulo = ParagraphStyle("t", parent=st["Title"], fontSize=13, alignment=0)
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(legal), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=12 * mm,
                            title="Registro electrónico de jornada", author=config.EMPRESA_NOMBRE)
    story = [Paragraph(f"{config.EMPRESA_NOMBRE} — Registro electrónico de jornada laboral", titulo)]
    for fila in _encabezado(meta)[1:]:
        story.append(Paragraph(" &nbsp; ".join(f"<b>{a}</b>" if i % 2 == 0 else str(a) for i, a in enumerate(fila)), chico))
    story.append(Spacer(1, 4 * mm))

    cols = [c for c in COLUMNAS if c[0] not in ("puesto", "sucursal", "dia")]
    data = [[Paragraph(f"<b>{h}</b>", chico) for _, h in cols]]
    for d in dias:
        data.append([Paragraph(str(_valor(d.get(k, ""))), chico) for k, _ in cols])
    anchos = {"empleado": 34, "notas": 48, "alertas": 48, "area": 22, "fecha": 16}
    t = Table(data, repeatRows=1, colWidths=[anchos.get(k, 13.5) * mm for k, _ in cols])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#9CA3AF")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4F6")]),
    ]))
    story.append(t)

    if semanas:
        story += [PageBreak(), Paragraph("Resumen semanal", titulo), Spacer(1, 3 * mm)]
        data = [[Paragraph(f"<b>{h}</b>", chico) for _, h in COLUMNAS_SEMANA]]
        for s in semanas:
            data.append([Paragraph(str(_valor(s.get(k, ""))), chico) for k, _ in COLUMNAS_SEMANA])
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#9CA3AF")),
        ]))
        story.append(t)

    def pie(canvas, d):
        canvas.setFont("Helvetica", 6.5)
        canvas.drawString(10 * mm, 6 * mm, f"Emitido {meta['emitido']} · Sello de cadena {meta['sello'].get('ultimo_hash', '')[:16]}… · Página {d.page}")

    doc.build(story, onFirstPage=pie, onLaterPages=pie)
    return out.getvalue()


FORMATOS: Dict[str, dict] = {
    "csv": {"fn": a_csv, "mime": "text/csv; charset=utf-8", "ext": "csv"},
    "xlsx": {"fn": a_xlsx, "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "ext": "xlsx"},
    "pdf": {"fn": a_pdf, "mime": "application/pdf", "ext": "pdf"},
}


def exportar(formato: str, dias: List[dict], semanas: List[dict], meta: dict):
    """Devuelve (bytes, mime, nombre_archivo, sha256_del_archivo)."""
    f = FORMATOS[formato]
    contenido = f["fn"](dias, semanas, meta)
    nombre = f"registro_jornada_{meta['fecha_inicio']}_{meta['fecha_fin']}.{f['ext']}"
    return contenido, f["mime"], nombre, hashlib.sha256(contenido).hexdigest()

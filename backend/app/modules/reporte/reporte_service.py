from collections import defaultdict
from datetime import date, datetime, time
from io import BytesIO
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.producto.producto_model import Producto, TipoProducto
from app.modules.reporte.reporte_schema import (
    IndicadoresReporte,
    PeriodoReporte,
    ProductoReporte,
    ProductoReporteResumen,
    ReporteConsumoOut,
)
from app.modules.usuario.usuario_model import Usuario
from app.reloj import fecha_hoy

_SANTIAGO = ZoneInfo("America/Santiago")


def generar_reporte_datos(
    db: Session,
    desde: date,
    hasta: date,
    tipo: TipoProducto | None = None,
    producto_id: int | None = None,
    usuario_id: int | None = None,
) -> ReporteConsumoOut:
    if desde > hasta:
        raise ErrorNegocio(
            "PERIODO_INVALIDO",
            "La fecha inicial no puede ser posterior a la fecha final.",
            400,
        )

    hoy = fecha_hoy()
    dt_desde = datetime.combine(desde, time.min).replace(tzinfo=_SANTIAGO)
    dt_hasta = datetime.combine(hasta, time.max).replace(tzinfo=_SANTIAGO)

    query = (
        db.query(Movimiento, Lote, Producto)
        .join(Lote, Movimiento.lote_id == Lote.id)
        .join(Producto, Lote.producto_id == Producto.id)
        .filter(
            Movimiento.fecha_hora >= dt_desde,
            Movimiento.fecha_hora <= dt_hasta,
        )
    )

    if tipo is not None:
        query = query.filter(Producto.tipo == tipo)
    if producto_id is not None:
        query = query.filter(Producto.id == producto_id)
    if usuario_id is not None:
        query = query.filter(Movimiento.usuario_id == usuario_id)

    rows = query.all()  # list of (Movimiento, Lote, Producto)

    total_movimientos = len(rows)

    # Cargar originales de ajustes en una sola consulta
    ajuste_original_ids = [
        m.movimiento_original_id
        for m, _, _ in rows
        if m.tipo == TipoMovimiento.ajuste and m.movimiento_original_id is not None
    ]
    originales: dict[int, Movimiento] = {}
    if ajuste_original_ids:
        originales = {
            m.id: m
            for m in db.query(Movimiento)
            .filter(Movimiento.id.in_(ajuste_original_ids))
            .all()
        }

    # Agrupar por producto
    grupos: dict[int, dict] = defaultdict(
        lambda: {"entradas": 0, "usos": 0, "bajas": 0, "variacion_neta_uso": 0}
    )
    productos_vistos: dict[int, Producto] = {}

    for mov, lote, producto in rows:
        pid = producto.id
        productos_vistos[pid] = producto

        if mov.tipo == TipoMovimiento.entrada:
            grupos[pid]["entradas"] += mov.cantidad
        elif mov.tipo == TipoMovimiento.uso:
            grupos[pid]["usos"] += mov.cantidad
            grupos[pid]["variacion_neta_uso"] += mov.variacion_stock
        elif mov.tipo == TipoMovimiento.baja:
            grupos[pid]["bajas"] += mov.cantidad
        elif mov.tipo == TipoMovimiento.ajuste and mov.movimiento_original_id is not None:
            original = originales.get(mov.movimiento_original_id)
            if original and original.tipo == TipoMovimiento.uso:
                grupos[pid]["variacion_neta_uso"] += mov.variacion_stock

    # Construir lista de productos
    result_productos: list[ProductoReporte] = []
    for pid in sorted(productos_vistos, key=lambda x: productos_vistos[x].nombre.lower()):
        prod = productos_vistos[pid]
        stats = grupos[pid]
        # Puede ser negativo si se ajusta un uso registrado en un período anterior
        consumo = -stats["variacion_neta_uso"]

        lotes = db.query(Lote).filter(Lote.producto_id == pid).all()
        stock_actual = sum(l.stock for l in lotes if l.fecha_vencimiento > hoy)

        result_productos.append(
            ProductoReporte(
                producto=ProductoReporteResumen(
                    id=prod.id,
                    nombre=prod.nombre,
                    tipo=prod.tipo.value,
                    unidad_medida=prod.unidad_medida.value,
                ),
                entradas=stats["entradas"],
                usos=stats["usos"],
                bajas=stats["bajas"],
                consumo=consumo,
                stock_actual=stock_actual,
                stock_minimo=prod.stock_minimo,
            )
        )

    # Indicadores globales
    unidades_baja = sum(
        m.cantidad for m, _, _ in rows if m.tipo == TipoMovimiento.baja
    )

    con_minimo = db.query(Producto).filter(
        Producto.activo.is_(True), Producto.stock_minimo.is_not(None)
    )
    if tipo is not None:
        con_minimo = con_minimo.filter(Producto.tipo == tipo)
    if producto_id is not None:
        con_minimo = con_minimo.filter(Producto.id == producto_id)
    bajo_minimo = 0
    for prod in con_minimo:
        lotes = db.query(Lote).filter(Lote.producto_id == prod.id).all()
        disp = sum(l.stock for l in lotes if l.fecha_vencimiento > hoy)
        if disp <= prod.stock_minimo:  # type: ignore[operator]
            bajo_minimo += 1

    return ReporteConsumoOut(
        periodo=PeriodoReporte(desde=desde, hasta=hasta),
        indicadores=IndicadoresReporte(
            movimientos=total_movimientos,
            productos_bajo_minimo=bajo_minimo,
            unidades_dadas_de_baja=unidades_baja,
        ),
        productos=result_productos,
    )


_SIN_MOVIMIENTOS = "Sin movimientos en el período"


def describir_filtros(
    db: Session,
    tipo: TipoProducto | None,
    producto_id: int | None,
    usuario_id: int | None,
) -> str:
    """Texto de los filtros aplicados, para el encabezado del archivo."""
    partes = []
    if tipo is not None:
        partes.append(f"tipo: {tipo.value}")
    if producto_id is not None:
        producto = db.get(Producto, producto_id)
        partes.append(f"producto: {producto.nombre if producto else producto_id}")
    if usuario_id is not None:
        funcionario = db.get(Usuario, usuario_id)
        partes.append(
            f"funcionario: {funcionario.nombre_completo if funcionario else usuario_id}"
        )
    return "Filtros: " + (", ".join(partes) if partes else "ninguno")


def generar_pdf(reporte: ReporteConsumoOut, usuario: Usuario, filtros: str) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("Reporte de Consumo — HemoStock", styles["Title"]))
    elements.append(
        Paragraph(
            f"Período: {reporte.periodo.desde.strftime('%d/%m/%Y')} — {reporte.periodo.hasta.strftime('%d/%m/%Y')}",
            styles["Normal"],
        )
    )
    elements.append(Paragraph(escape(filtros), styles["Normal"]))
    elements.append(
        Paragraph(
            f"Generado por: {escape(usuario.nombre_completo)} | {fecha_hoy().strftime('%d/%m/%Y')}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 16))

    ind = reporte.indicadores
    elements.append(Paragraph("Indicadores generales", styles["Heading2"]))
    ind_data = [
        ["Movimientos registrados", "Productos bajo mínimo", "Unidades dadas de baja"],
        [str(ind.movimientos), str(ind.productos_bajo_minimo), str(ind.unidades_dadas_de_baja)],
    ]
    ind_tabla = Table(ind_data, hAlign="LEFT")
    ind_tabla.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4a4a4a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
        ])
    )
    elements.append(ind_tabla)
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Detalle por producto", styles["Heading2"]))
    headers = ["Producto", "Tipo", "Entradas", "Usos", "Bajas", "Consumo", "Stock actual", "Stock mínimo"]
    estilo_nombre = ParagraphStyle("nombre", parent=styles["Normal"], fontSize=8, leading=10)
    table_data = [headers]
    for item in reporte.productos:
        table_data.append([
            Paragraph(escape(item.producto.nombre), estilo_nombre),
            item.producto.tipo,
            str(item.entradas),
            str(item.usos),
            str(item.bajas),
            str(item.consumo),
            str(item.stock_actual),
            str(item.stock_minimo) if item.stock_minimo is not None else "—",
        ])

    # Anchos fijos: el nombre del producto ocupa varias líneas si es largo
    tabla = Table(
        table_data, hAlign="LEFT", colWidths=[260, 50] + [62] * 6, repeatRows=1
    )
    tabla.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4a4a4a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f2f2")]),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (2, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ])
    )
    if reporte.productos:
        elements.append(tabla)
    else:
        elements.append(Paragraph(_SIN_MOVIMIENTOS, styles["Normal"]))

    doc.build(elements)
    return buffer.getvalue()


def generar_xlsx(reporte: ReporteConsumoOut, usuario: Usuario, filtros: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Consumo"

    encabezado_fill = PatternFill("solid", fgColor="4A4A4A")
    encabezado_font = Font(bold=True, color="FFFFFF")

    ws.append(["Reporte de Consumo — HemoStock"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([
        f"Período: {reporte.periodo.desde.strftime('%d/%m/%Y')} — {reporte.periodo.hasta.strftime('%d/%m/%Y')}"
    ])
    ws.append([filtros])
    ws.append([
        f"Generado por: {usuario.nombre_completo}",
        "",
        fecha_hoy().strftime("%d/%m/%Y"),
    ])
    ws.append([])

    ws.append(["Indicadores generales"])
    ws["A6"].font = Font(bold=True)
    ind = reporte.indicadores
    ws.append(["Movimientos registrados", ind.movimientos])
    ws.append(["Productos bajo mínimo", ind.productos_bajo_minimo])
    ws.append(["Unidades dadas de baja", ind.unidades_dadas_de_baja])
    ws.append([])

    col_headers = ["Producto", "Tipo", "Entradas", "Usos", "Bajas", "Consumo", "Stock actual", "Stock mínimo"]
    ws.append(col_headers)
    fila_enc = ws.max_row
    for col_idx in range(1, len(col_headers) + 1):
        cell = ws.cell(row=fila_enc, column=col_idx)
        cell.fill = encabezado_fill
        cell.font = encabezado_font
        cell.alignment = Alignment(horizontal="center")

    for item in reporte.productos:
        ws.append([
            item.producto.nombre,
            item.producto.tipo,
            item.entradas,
            item.usos,
            item.bajas,
            item.consumo,
            item.stock_actual,
            item.stock_minimo,
        ])

    if not reporte.productos:
        ws.append([_SIN_MOVIMIENTOS])

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 40)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()

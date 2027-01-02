from datetime import date

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.inventario.inventario_schema import (
    InventarioListResponse,
    ProductoInventarioOut,
)
from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto, TipoProducto
from app.reloj import fecha_hoy

_POR_PAGINA = 20


def get_inventario(
    db: Session,
    q: str | None = None,
    tipo: TipoProducto | None = None,
    estado: str | None = None,
    orden: str = "nombre",
    pagina: int = 1,
) -> InventarioListResponse:
    hoy = fecha_hoy()
    config = db.query(Configuracion).filter(Configuracion.id == 1).first()
    plazo = config.plazo_aviso_dias if config else 30

    query = db.query(Producto).filter(Producto.activo == True)  # noqa: E712

    if tipo is not None:
        query = query.filter(Producto.tipo == tipo)

    if q is not None:
        if len(q) < 2:
            raise ErrorNegocio(
                "DATO_INVALIDO",
                "La búsqueda debe tener al menos 2 caracteres.",
                400,
                campo="q",
            )
        query = query.filter(
            or_(
                Producto.nombre.ilike(f"%{q}%"),
                Producto.codigo_barras.ilike(f"%{q}%"),
            )
        )

    productos = query.all()

    items_raw: list[tuple[Producto, int, date | None, str]] = []
    for producto in productos:
        lotes = (
            db.query(Lote)
            .filter(Lote.producto_id == producto.id, Lote.stock > 0)
            .all()
        )

        vigentes = [l for l in lotes if l.fecha_vencimiento > hoy]
        vencidos_con_stock = [l for l in lotes if l.fecha_vencimiento <= hoy]

        stock_disp = sum(l.stock for l in vigentes)
        fechas_vigentes = [l.fecha_vencimiento for l in vigentes]
        proximo_vc: date | None = min(fechas_vigentes) if fechas_vigentes else None

        if vencidos_con_stock:
            est = "vencido"
        elif any((l.fecha_vencimiento - hoy).days <= plazo for l in vigentes):
            est = "por_vencer"
        elif producto.stock_minimo is not None and stock_disp <= producto.stock_minimo:
            est = "stock_bajo"
        else:
            est = "disponible"

        items_raw.append((producto, stock_disp, proximo_vc, est))

    if estado is not None:
        items_raw = [(p, sd, pv, e) for p, sd, pv, e in items_raw if e == estado]

    desc = orden.startswith("-")
    orden_campo = orden.lstrip("-")

    if orden_campo == "stockDisponible":
        items_raw.sort(key=lambda x: x[1], reverse=desc)
    elif orden_campo == "proximoVencimiento":
        items_raw.sort(
            key=lambda x: (x[2] is None, x[2] or date.max), reverse=desc
        )
    else:
        items_raw.sort(key=lambda x: x[0].nombre.lower(), reverse=desc)

    total = len(items_raw)
    offset = (pagina - 1) * _POR_PAGINA
    page_items = items_raw[offset : offset + _POR_PAGINA]

    items = [
        ProductoInventarioOut(
            id=p.id,
            codigo_barras=p.codigo_barras,
            nombre=p.nombre,
            tipo=p.tipo.value,
            unidad_medida=p.unidad_medida.value,
            stock_minimo=p.stock_minimo,
            stock_disponible=sd,
            estado=est,
            activo=p.activo,
            proximo_vencimiento=pv,
        )
        for p, sd, pv, est in page_items
    ]

    return InventarioListResponse(
        items=items,
        total=total,
        pagina=pagina,
        por_pagina=_POR_PAGINA,
    )

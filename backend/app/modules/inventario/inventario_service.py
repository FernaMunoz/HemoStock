from datetime import date

from sqlalchemy import ColumnElement, exists, or_
from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.inventario.inventario_schema import (
    InventarioListResponse,
    ProductoInventarioOut,
)
from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto, TipoProducto
from app.modules.producto.producto_schema import EstadoProducto
from app.modules.producto.producto_service import calcular_estados
from app.reloj import fecha_hoy

_POR_PAGINA = 20


def _tiene_lote(*condiciones: ColumnElement[bool]) -> ColumnElement[bool]:
    """El producto tiene algún lote con stock que cumple todas las condiciones."""
    return exists().where(Lote.producto_id == Producto.id, Lote.stock > 0, *condiciones)


def get_inventario(
    db: Session,
    q: str | None = None,
    tipo: TipoProducto | None = None,
    estado: EstadoProducto | None = None,
    orden: str = "nombre",
    pagina: int = 1,
    vence_desde: date | None = None,
    vence_hasta: date | None = None,
    activo: bool = True,
) -> InventarioListResponse:
    if vence_desde is not None and vence_hasta is not None and vence_desde > vence_hasta:
        raise ErrorNegocio(
            "PERIODO_INVALIDO",
            "La fecha inicial no puede ser posterior a la fecha final.",
            400,
            campo="venceDesde",
        )

    hoy = fecha_hoy()
    config = db.query(Configuracion).filter(Configuracion.id == 1).first()
    plazo = config.plazo_aviso_dias if config else 30

    query = db.query(Producto).filter(Producto.activo == activo)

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
                _tiene_lote(Lote.codigo_lote.ilike(f"%{q}%")),
            )
        )

    if vence_desde is not None or vence_hasta is not None:
        rango = []
        if vence_desde is not None:
            rango.append(Lote.fecha_vencimiento >= vence_desde)
        if vence_hasta is not None:
            rango.append(Lote.fecha_vencimiento <= vence_hasta)
        query = query.filter(_tiene_lote(*rango))

    productos = query.all()

    items_raw: list[tuple[Producto, int, date | None, list[EstadoProducto]]] = []
    for producto in productos:
        lotes = (
            db.query(Lote)
            .filter(Lote.producto_id == producto.id, Lote.stock > 0)
            .all()
        )

        vigentes = [lote for lote in lotes if lote.fecha_vencimiento > hoy]
        stock_disp = sum(lote.stock for lote in vigentes)
        proximo_vc = min((lote.fecha_vencimiento for lote in vigentes), default=None)
        estados = calcular_estados(producto.stock_minimo, lotes, plazo)

        items_raw.append((producto, stock_disp, proximo_vc, estados))

    if estado is not None:
        items_raw = [item for item in items_raw if estado in item[3]]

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
            estado=estados[0],
            estados=estados,
            activo=p.activo,
            proximo_vencimiento=pv,
        )
        for p, sd, pv, estados in page_items
    ]

    return InventarioListResponse(
        items=items,
        total=total,
        pagina=pagina,
        por_pagina=_POR_PAGINA,
    )

from collections import defaultdict
from collections.abc import Callable
from datetime import date
from typing import Any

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
from app.orden import patron_orden
from app.reloj import fecha_hoy

_POR_PAGINA = 20

# Producto, stock disponible, lote no vencido que vence primero y estados
_Fila = tuple[Producto, int, Lote | None, list[EstadoProducto]]

_URGENCIA = ["vencido", "por_vencer", "stock_bajo", "disponible"]

_ORDEN: dict[str, Callable[[_Fila], Any]] = {
    "nombre": lambda f: f[0].nombre.lower(),
    "tipo": lambda f: f[0].tipo.value,
    "stockDisponible": lambda f: f[1],
    "stockMinimo": lambda f: f[0].stock_minimo,
    "proximoVencimiento": lambda f: f[2].fecha_vencimiento if f[2] else None,
    "loteProximo": lambda f: f[2].codigo_lote.lower() if f[2] else None,
    "estado": lambda f: _URGENCIA.index(f[3][0]),
}
ORDEN_VALIDO = patron_orden(_ORDEN)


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
                Producto.nombre.icontains(q, autoescape=True),
                Producto.codigo_barras.icontains(q, autoescape=True),
                _tiene_lote(Lote.codigo_lote.icontains(q, autoescape=True)),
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

    # Una sola consulta para todos los lotes: una por producto no cumple el RNF-03
    lotes_de: dict[int, list[Lote]] = defaultdict(list)
    for lote in db.query(Lote).filter(
        Lote.producto_id.in_([p.id for p in productos]), Lote.stock > 0
    ):
        lotes_de[lote.producto_id].append(lote)

    items_raw: list[_Fila] = []
    for producto in productos:
        lotes = lotes_de[producto.id]
        vigentes = [lote for lote in lotes if lote.fecha_vencimiento > hoy]
        stock_disp = sum(lote.stock for lote in vigentes)
        proximo = min(vigentes, key=lambda x: (x.fecha_vencimiento, x.id), default=None)
        estados = calcular_estados(producto.stock_minimo, lotes, plazo)

        items_raw.append((producto, stock_disp, proximo, estados))

    if estado is not None:
        items_raw = [item for item in items_raw if estado in item[3]]

    # Empates por nombre; los productos sin el dato van siempre al final
    clave = _ORDEN[orden.removeprefix("-")]
    items_raw.sort(key=lambda item: item[0].nombre.lower())
    con_dato = [item for item in items_raw if clave(item) is not None]
    sin_dato = [item for item in items_raw if clave(item) is None]
    con_dato.sort(key=clave, reverse=orden.startswith("-"))
    items_raw = con_dato + sin_dato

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
            proximo_vencimiento=proximo.fecha_vencimiento if proximo else None,
            lote_proximo=proximo.codigo_lote if proximo else None,
        )
        for p, sd, proximo, estados in page_items
    ]

    return InventarioListResponse(
        items=items,
        total=total,
        pagina=pagina,
        por_pagina=_POR_PAGINA,
    )

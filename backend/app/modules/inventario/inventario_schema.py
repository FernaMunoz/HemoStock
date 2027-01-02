from datetime import date

from app.base_schema import BaseSchema


class ProductoInventarioOut(BaseSchema):
    id: int
    codigo_barras: str
    nombre: str
    tipo: str
    unidad_medida: str
    stock_minimo: int | None
    stock_disponible: int
    estado: str
    estados: list[str]
    activo: bool
    proximo_vencimiento: date | None
    lote_proximo: str | None  # código del lote que vence primero


class InventarioListResponse(BaseSchema):
    items: list[ProductoInventarioOut]
    total: int
    pagina: int
    por_pagina: int

from datetime import date

from pydantic import BaseModel

from app.base_schema import BaseSchema, FechaHora


class ProductoResumenAlerta(BaseSchema):
    id: int
    nombre: str
    tipo: str


class LoteResumenAlerta(BaseSchema):
    id: int
    codigo_lote: str
    fecha_vencimiento: date
    stock: int


class UsuarioResumenAlerta(BaseSchema):
    id: int
    nombre_completo: str


class AlertaOut(BaseSchema):
    id: int
    tipo: str
    producto: ProductoResumenAlerta
    lote: LoteResumenAlerta | None
    stock_disponible: int | None
    stock_minimo: int | None
    dias_restantes: int | None
    activa: bool
    creada_en: FechaHora
    revisada_por: UsuarioResumenAlerta | None
    revisada_en: FechaHora | None
    cerrada_en: FechaHora | None


# Los campos van con los valores del enum (snake_case), no en camelCase.
# Se usa BaseModel sin alias_generator a propósito.
class ResumenAlertas(BaseModel):
    stock_bajo: int = 0
    proximo_vencimiento: int = 0
    vencido: int = 0


class AlertaListResponse(BaseSchema):
    items: list[AlertaOut]
    total: int
    pagina: int
    por_pagina: int
    resumen: ResumenAlertas

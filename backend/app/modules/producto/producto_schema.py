from typing import Literal

from pydantic import Field, field_validator

from app.base_schema import BaseSchema
from app.modules.lote.lote_schema import LoteOut
from app.modules.producto.producto_model import TipoProducto, UnidadMedida

EstadoProducto = Literal["disponible", "stock_bajo", "por_vencer", "vencido"]


class ProductoOut(BaseSchema):
    id: int
    codigo_barras: str
    nombre: str
    tipo: TipoProducto
    unidad_medida: UnidadMedida
    stock_minimo: int | None
    stock_disponible: int
    estado: EstadoProducto
    estados: list[EstadoProducto]
    activo: bool


class ProductoCreate(BaseSchema):
    codigo_barras: str = Field(max_length=50)
    nombre: str
    unidad_medida: UnidadMedida

    @field_validator("nombre")
    @classmethod
    def nombre_valido(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("El nombre no puede estar vacío.")
        if len(v) > 120:
            raise ValueError("El nombre no puede superar los 120 caracteres.")
        return v.strip()

    @field_validator("codigo_barras")
    @classmethod
    def codigo_no_vacio(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("El código de barras es obligatorio.")
        return v.strip()


class ProductoUpdate(BaseSchema):
    nombre: str | None = None
    unidad_medida: UnidadMedida | None = None
    activo: bool | None = None

    @field_validator("nombre")
    @classmethod
    def nombre_valido(cls, v: str | None) -> str | None:
        if v is not None:
            if not v.strip():
                raise ValueError("El nombre no puede estar vacío.")
            if len(v) > 120:
                raise ValueError("El nombre no puede superar los 120 caracteres.")
            return v.strip()
        return v


class LotesProductoResponse(BaseSchema):
    producto: ProductoOut
    lotes: list[LoteOut]


class StockMinimoUpdate(BaseSchema):
    stock_minimo: int

    @field_validator("stock_minimo")
    @classmethod
    def stock_en_rango(cls, v: int) -> int:
        if not 0 <= v <= 1_000_000:
            raise ValueError("El stock mínimo debe estar entre 0 y 1.000.000.")
        return v

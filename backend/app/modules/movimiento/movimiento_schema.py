import enum as _enum
import re
import uuid
from datetime import date
from typing import Literal

from pydantic import Field, field_validator

from app.base_schema import BaseSchema, FechaHora


def _validar_codigo(valor: str, nombre: str) -> str:
    """Letras y números, con los separadores habituales: «L2026-0417», «FAC 55/821»."""
    valor = valor.strip()
    if not valor:
        raise ValueError(f"{nombre} es obligatorio.")
    if not re.fullmatch(r"[\w\-/. ]+", valor) or not any(c.isalnum() for c in valor):
        raise ValueError(f"{nombre} solo puede tener letras, números, guiones, puntos y «/».")
    return valor


class AdvertenciaOut(BaseSchema):
    codigo: str
    mensaje: str


# ---------------------------------------------------------------------------
# Entradas (RF-01)
# ---------------------------------------------------------------------------


class EntradaRequest(BaseSchema):
    codigo_barras: str
    lote: str = Field(max_length=50)
    fecha_vencimiento: date
    cantidad: int = Field(le=1_000_000)
    documento_respaldo: str
    id_cliente: uuid.UUID

    @field_validator("cantidad")
    @classmethod
    def cantidad_positiva(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("La cantidad debe ser mayor que 0.")
        return v

    @field_validator("documento_respaldo")
    @classmethod
    def documento_valido(cls, v: str) -> str:
        return _validar_codigo(v, "El número de factura o guía")

    @field_validator("lote")
    @classmethod
    def lote_valido(cls, v: str) -> str:
        return _validar_codigo(v, "El código de lote")


class EntradaResponse(BaseSchema):
    id_movimiento: int
    producto: str
    lote: str
    stock_lote: int
    stock_disponible: int
    usuario: str
    fecha_hora: FechaHora
    advertencias: list[AdvertenciaOut]


# ---------------------------------------------------------------------------
# Salidas (RF-02)
# ---------------------------------------------------------------------------


class MotivoBaja(str, _enum.Enum):
    vencido = "vencido"
    danado = "danado"
    otro = "otro"


class SalidaRequest(BaseSchema):
    tipo: Literal["uso", "baja"] = "uso"
    lote_id: int
    cantidad: int = 1
    motivo_baja: MotivoBaja | None = None
    comentario: str | None = None
    id_cliente: uuid.UUID

    @field_validator("cantidad")
    @classmethod
    def cantidad_positiva(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("La cantidad debe ser mayor que 0.")
        return v


# Mismos campos que EntradaResponse
SalidaResponse = EntradaResponse


# ---------------------------------------------------------------------------
# Ajustes (RF-12)
# ---------------------------------------------------------------------------


class AjusteRequest(BaseSchema):
    cantidad_corregida: int = Field(le=1_000_000)
    motivo: str
    id_cliente: uuid.UUID

    @field_validator("cantidad_corregida")
    @classmethod
    def cantidad_no_negativa(cls, v: int) -> int:
        if v < 0:
            raise ValueError("La cantidad corregida debe ser 0 o mayor.")
        return v

    @field_validator("motivo")
    @classmethod
    def motivo_minimo(cls, v: str) -> str:
        if len(v.strip()) < 10:
            raise ValueError("El motivo debe tener al menos 10 caracteres.")
        return v.strip()


class AjusteResponse(BaseSchema):
    id_movimiento: int
    movimiento_original_id: int
    variacion_stock: int
    stock_lote: int
    usuario: str
    fecha_hora: FechaHora
    advertencias: list[AdvertenciaOut]


# ---------------------------------------------------------------------------
# Movimiento completo (RF-09, GET /movimientos/recientes)
# ---------------------------------------------------------------------------


class ProductoResumen(BaseSchema):
    id: int
    nombre: str
    tipo: str


class LoteResumen(BaseSchema):
    id: int
    codigo_lote: str
    fecha_vencimiento: date


class UsuarioResumenMov(BaseSchema):
    id: int
    nombre_completo: str


class MovimientoOut(BaseSchema):
    id: int
    tipo: str
    producto: ProductoResumen
    lote: LoteResumen
    cantidad: int
    variacion_stock: int
    stock_lote: int
    usuario: UsuarioResumenMov
    fecha_hora: FechaHora
    documento_respaldo: str | None
    motivo: str | None
    comentario: str | None
    movimiento_original_id: int | None
    ajuste_id: int | None

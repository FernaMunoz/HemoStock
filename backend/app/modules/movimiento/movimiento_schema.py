import uuid
from datetime import date, datetime

from pydantic import field_validator

from app.base_schema import BaseSchema


class AdvertenciaOut(BaseSchema):
    codigo: str
    mensaje: str


class EntradaRequest(BaseSchema):
    codigo_barras: str
    lote: str
    fecha_vencimiento: date
    cantidad: int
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
    def documento_no_vacio(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("El documento de respaldo es obligatorio.")
        return v.strip()

    @field_validator("lote")
    @classmethod
    def lote_no_vacio(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("El código de lote es obligatorio.")
        return v.strip()


class EntradaResponse(BaseSchema):
    id_movimiento: int
    producto: str
    lote: str
    stock_lote: int
    stock_disponible: int
    usuario: str
    fecha_hora: datetime
    advertencias: list[AdvertenciaOut]

import re
from datetime import datetime

from pydantic import field_validator

from app.base_schema import BaseSchema


class UsuarioResumenConfig(BaseSchema):
    id: int
    nombre_completo: str


class ProductoPendienteOut(BaseSchema):
    id: int
    codigo_barras: str
    nombre: str
    tipo: str


class ConfiguracionOut(BaseSchema):
    plazo_aviso_dias: int
    hora_revision: str  # "HH:MM"
    actualizado_por: UsuarioResumenConfig | None
    actualizado_en: datetime | None
    productos_pendientes: list[ProductoPendienteOut]


class ConfiguracionUpdate(BaseSchema):
    plazo_aviso_dias: int | None = None
    hora_revision: str | None = None

    @field_validator("plazo_aviso_dias")
    @classmethod
    def plazo_valido(cls, v: int | None) -> int | None:
        if v is not None and not (1 <= v <= 180):
            raise ValueError("El plazo de aviso debe estar entre 1 y 180 días.")
        return v

    @field_validator("hora_revision")
    @classmethod
    def hora_valida(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
            raise ValueError("La hora de revisión debe estar entre 00:00 y 23:59, en formato hh:mm.")
        return v

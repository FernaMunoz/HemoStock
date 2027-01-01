from datetime import date
from typing import Literal

from app.base_schema import BaseSchema

EstadoLote = Literal["disponible", "por_vencer", "vencido"]


class LoteOut(BaseSchema):
    id: int
    codigo_lote: str
    fecha_vencimiento: date
    stock: int
    dias_restantes: int
    estado: EstadoLote
    sugerido: bool

import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class TipoProducto(str, enum.Enum):
    insumo = "insumo"
    reactivo = "reactivo"


class UnidadMedida(str, enum.Enum):
    unidad = "unidad"
    caja = "caja"
    frasco = "frasco"
    kit = "kit"
    bolsa = "bolsa"
    par = "par"
    rollo = "rollo"


class Producto(Base):
    __tablename__ = "producto"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo_barras: Mapped[str] = mapped_column(String(50), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[TipoProducto] = mapped_column(Enum(TipoProducto, name="tipo_producto"))
    unidad_medida: Mapped[UnidadMedida] = mapped_column(
        Enum(UnidadMedida, name="unidad_medida")
    )
    stock_minimo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_por: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actualizado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"), nullable=True
    )
    actualizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

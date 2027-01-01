import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, text
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class TipoAlerta(str, enum.Enum):
    stock_bajo = "stock_bajo"
    proximo_vencimiento = "proximo_vencimiento"
    vencido = "vencido"


class Alerta(Base):
    __tablename__ = "alerta"
    __table_args__ = (
        # Índice único parcial para alertas con lote (proximo_vencimiento / vencido)
        Index(
            "uix_alerta_con_lote",
            "tipo",
            "producto_id",
            "lote_id",
            unique=True,
            postgresql_where=text("activa IS TRUE AND lote_id IS NOT NULL"),
        ),
        # Índice único parcial para alertas sin lote (stock_bajo)
        Index(
            "uix_alerta_sin_lote",
            "tipo",
            "producto_id",
            unique=True,
            postgresql_where=text("activa IS TRUE AND lote_id IS NULL"),
        ),
        Index("ix_alerta_producto_id", "producto_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo: Mapped[TipoAlerta] = mapped_column(Enum(TipoAlerta, name="tipo_alerta"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"))
    lote_id: Mapped[int | None] = mapped_column(ForeignKey("lote.id"), nullable=True)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revisada_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"), nullable=True
    )
    revisada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cerrada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

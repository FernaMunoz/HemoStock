from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class Lote(Base):
    __tablename__ = "lote"
    __table_args__ = (
        UniqueConstraint("producto_id", "codigo_lote", name="uq_lote_producto_codigo"),
        CheckConstraint("stock >= 0", name="ck_lote_stock_positivo"),
        Index("ix_lote_producto_id", "producto_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"))
    codigo_lote: Mapped[str] = mapped_column(String(50))
    fecha_vencimiento: Mapped[date] = mapped_column(Date)
    stock: Mapped[int] = mapped_column(Integer, default=0)

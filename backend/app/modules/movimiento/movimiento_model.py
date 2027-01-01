import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
    UUID,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class TipoMovimiento(str, enum.Enum):
    entrada = "entrada"
    uso = "uso"
    baja = "baja"
    ajuste = "ajuste"


class Movimiento(Base):
    __tablename__ = "movimiento"
    __table_args__ = (
        # La BD permite 0 para ajustes; el servicio valida > 0 para entrada/uso/baja.
        CheckConstraint("cantidad >= 0", name="ck_movimiento_cantidad"),
        Index("ix_movimiento_lote_id", "lote_id"),
        Index("ix_movimiento_usuario_id", "usuario_id"),
        Index("ix_movimiento_fecha_hora", "fecha_hora"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo: Mapped[TipoMovimiento] = mapped_column(
        Enum(TipoMovimiento, name="tipo_movimiento")
    )
    lote_id: Mapped[int] = mapped_column(ForeignKey("lote.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    variacion_stock: Mapped[int] = mapped_column(Integer)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    documento_respaldo: Mapped[str | None] = mapped_column(Text, nullable=True)
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Único entre ajustes (un movimiento solo puede ser ajustado una vez).
    # PostgreSQL permite múltiples NULL en columna UNIQUE, así que solo aplica a no-NULL.
    movimiento_original_id: Mapped[int | None] = mapped_column(
        ForeignKey("movimiento.id"), unique=True, nullable=True
    )
    id_cliente: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)

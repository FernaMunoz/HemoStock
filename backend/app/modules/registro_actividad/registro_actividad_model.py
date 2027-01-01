from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class RegistroActividad(Base):
    __tablename__ = "registro_actividad"
    __table_args__ = (
        Index("ix_registro_actividad_usuario_id", "usuario_id"),
        Index("ix_registro_actividad_fecha_hora", "fecha_hora"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"), nullable=True
    )
    accion: Mapped[str] = mapped_column(String(100))
    detalle: Mapped[dict] = mapped_column(JSONB)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True))

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class Sesion(Base):
    __tablename__ = "sesion"
    __table_args__ = (Index("ix_sesion_usuario_id", "usuario_id"),)

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ultima_actividad: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cerrada: Mapped[bool] = mapped_column(Boolean, default=False)

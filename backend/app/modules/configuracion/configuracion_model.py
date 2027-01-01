from datetime import date, datetime, time

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class Configuracion(Base):
    __tablename__ = "configuracion"

    # Fila única con id = 1; se garantiza en el servicio, no en la BD.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    plazo_aviso_dias: Mapped[int] = mapped_column(Integer, default=30)
    hora_revision: Mapped[time] = mapped_column(Time)
    ultima_revision: Mapped[date | None] = mapped_column(Date, nullable=True)
    actualizado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"), nullable=True
    )
    actualizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

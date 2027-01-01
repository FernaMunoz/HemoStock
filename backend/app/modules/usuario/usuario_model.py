import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.base import Base


class RolUsuario(str, enum.Enum):
    tens = "tens"
    tm = "tm"
    jefatura = "jefatura"


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_completo: Mapped[str] = mapped_column(String(200))
    nombre_usuario: Mapped[str] = mapped_column(String(50), unique=True)
    hash_contrasena: Mapped[str] = mapped_column(String(200))
    id_tarjeta: Mapped[str | None] = mapped_column(String(50), unique=True, nullable=True)
    rol: Mapped[RolUsuario] = mapped_column(Enum(RolUsuario, name="rol_usuario"))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actualizado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"), nullable=True
    )
    actualizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

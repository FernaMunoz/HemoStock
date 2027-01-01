from sqlalchemy.orm import Session

from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.reloj import ahora


def registrar(
    db: Session,
    accion: str,
    detalle: dict,
    usuario_id: int | None = None,
) -> None:
    db.add(
        RegistroActividad(
            usuario_id=usuario_id,
            accion=accion,
            detalle=detalle,
            fecha_hora=ahora(),
        )
    )

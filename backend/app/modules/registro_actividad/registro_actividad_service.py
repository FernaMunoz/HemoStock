from sqlalchemy.orm import Session

from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.modules.usuario.usuario_model import Usuario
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


def registrar_rechazo(db: Session, usuario: Usuario, funcion: str, motivo: str) -> None:
    """
    Deja constancia de un acceso rechazado (RF-05). Hace commit porque el error que
    viene después descarta la transacción: llamar antes de modificar datos.
    """
    registrar(
        db,
        "acceso_rechazado",
        {"rol": usuario.rol.value, "funcion": funcion, "motivo": motivo},
        usuario.id,
    )
    db.commit()

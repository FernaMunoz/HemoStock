from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ErrorNegocio
from app.modules.sesion.sesion_model import Sesion
from app.modules.usuario.usuario_model import RolUsuario, Usuario

_ph = PasswordHasher()

_COOKIE = "hemostock_sesion"
_CONSULTA_AUTOMATICA = "X-Consulta-Automatica"


# ---------------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------------


def hashear_contrasena(contrasena: str) -> str:
    return _ph.hash(contrasena)


def verificar_contrasena(hash_guardado: str, contrasena: str) -> bool:
    try:
        _ph.verify(hash_guardado, contrasena)
        return True
    except VerifyMismatchError:
        return False


# ---------------------------------------------------------------------------
# Dependencia de sesión
# ---------------------------------------------------------------------------


def get_sesion_actual(
    request: Request, db: Session = Depends(get_db)
) -> tuple[Sesion, Usuario]:
    from app.modules.auth.auth_service import obtener_sesion_activa

    token = request.cookies.get(_COOKIE)
    if not token:
        raise ErrorNegocio("NO_AUTENTICADO", "No hay sesión activa.", 401)
    # Las consultas que el frontend hace solo no cuentan como actividad (RF-04)
    automatica = request.headers.get(_CONSULTA_AUTOMATICA, "").lower() == "true"
    return obtener_sesion_activa(db, token, renovar=not automatica)


SesionActual = Annotated[tuple[Sesion, Usuario], Depends(get_sesion_actual)]


# ---------------------------------------------------------------------------
# Dependencia de rol
# ---------------------------------------------------------------------------


def require_rol(*roles: RolUsuario):
    """Fábrica de dependencias. Uso: Depends(require_rol(RolUsuario.tens, RolUsuario.tm))"""

    def _check(
        request: Request,
        sesion_usuario: tuple[Sesion, Usuario] = Depends(get_sesion_actual),
        db: Session = Depends(get_db),
    ) -> tuple[Sesion, Usuario]:
        from app.modules.registro_actividad.registro_actividad_service import registrar_rechazo

        sesion, usuario = sesion_usuario
        if usuario.rol not in roles:
            registrar_rechazo(
                db, usuario, f"{request.method} {request.url.path}", "SIN_PERMISO"
            )
            raise ErrorNegocio(
                "SIN_PERMISO",
                "No tiene permiso para realizar esta acción.",
                403,
            )
        return sesion, usuario

    return _check

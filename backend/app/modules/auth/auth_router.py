from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.modules.auth.auth_schema import ConfiguracionResumen, LoginRequest, LoginResponse, UsuarioResumen
from app.modules.auth.auth_service import autenticar, cerrar_sesion, obtener_config
from app.security import SesionActual

_COOKIE = "hemostock_sesion"

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=LoginResponse)
def login(datos: LoginRequest, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    usuario, token, config = autenticar(db, datos)
    db.commit()

    from app.config import settings

    response.set_cookie(
        key=_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=None,
    )
    return LoginResponse(
        usuario=UsuarioResumen.model_validate(usuario),
        configuracion=ConfiguracionResumen(plazo_aviso_dias=config.plazo_aviso_dias),
    )


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    sesion_actual: SesionActual,
    db: Session = Depends(get_db),
) -> None:
    sesion, _ = sesion_actual
    cerrar_sesion(db, sesion.token)
    db.commit()
    response.delete_cookie(key=_COOKIE)


@router.get("/auth/me", response_model=LoginResponse)
def me(sesion_actual: SesionActual, db: Session = Depends(get_db)) -> LoginResponse:
    _, usuario = sesion_actual
    db.commit()  # persiste ultima_actividad
    config = obtener_config(db)
    return LoginResponse(
        usuario=UsuarioResumen.model_validate(usuario),
        configuracion=ConfiguracionResumen(plazo_aviso_dias=config.plazo_aviso_dias),
    )

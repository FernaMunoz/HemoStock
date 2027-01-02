from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.jobs import reprogramar_revision
from app.modules.configuracion.configuracion_schema import ConfiguracionUpdate
from app.modules.configuracion.configuracion_service import (
    actualizar_configuracion,
    get_configuracion,
)
from app.modules.usuario.usuario_model import RolUsuario
from app.security import require_rol

router = APIRouter(tags=["configuracion"])


@router.get("/configuracion")
def get_conf(
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    resultado = get_configuracion(db)
    return JSONResponse(content=resultado.model_dump(mode="json", by_alias=True))


@router.put("/configuracion")
def put_conf(
    datos: ConfiguracionUpdate,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
    resultado = actualizar_configuracion(db, datos, usuario)
    db.commit()
    if datos.hora_revision is not None:
        reprogramar_revision(datos.hora_revision)
    return JSONResponse(content=resultado.model_dump(mode="json", by_alias=True))

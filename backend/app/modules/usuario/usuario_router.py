from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.base_schema import Pagina
from app.db import get_db
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.modules.usuario.usuario_schema import UsuarioCreate, UsuarioUpdate
from app.modules.usuario.usuario_service import (
    actualizar_usuario,
    crear_usuario,
    get_usuarios,
)
from app.security import require_rol

router = APIRouter(tags=["usuarios"])


@router.get("/usuarios")
def listar_usuarios(
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    activo: bool | None = Query(default=None),
    rol: RolUsuario | None = Query(default=None),
    pagina: Pagina = 1,
    db: Session = Depends(get_db),
) -> JSONResponse:
    resultado = get_usuarios(db, activo=activo, rol=rol, pagina=pagina)
    return JSONResponse(content=resultado.model_dump(mode="json", by_alias=True))


@router.post("/usuarios", status_code=201)
def post_usuario(
    datos: UsuarioCreate,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario_actual = sesion_usuario
    resultado = crear_usuario(db, datos, usuario_actual)
    db.commit()
    return JSONResponse(
        content=resultado.model_dump(mode="json", by_alias=True), status_code=201
    )


@router.put("/usuarios/{usuario_id}")
def put_usuario(
    usuario_id: int,
    datos: UsuarioUpdate,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario_actual = sesion_usuario
    resultado = actualizar_usuario(db, usuario_id, datos, usuario_actual)
    db.commit()
    return JSONResponse(content=resultado.model_dump(mode="json", by_alias=True))

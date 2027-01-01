from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.modules.producto.producto_schema import (
    LotesProductoResponse,
    ProductoCreate,
    ProductoOut,
    ProductoUpdate,
)
from app.modules.producto.producto_service import (
    actualizar_producto,
    buscar_por_codigo,
    crear_producto,
    get_lotes_producto,
)
from app.modules.usuario.usuario_model import RolUsuario
from app.security import SesionActual, require_rol

router = APIRouter(tags=["productos"])


@router.get("/productos", response_model=ProductoOut)
def get_producto(
    codigo: str,
    sesion_actual: SesionActual,
    db: Session = Depends(get_db),
) -> ProductoOut:
    return buscar_por_codigo(db, codigo)


@router.post("/productos", response_model=ProductoOut, status_code=201)
def post_producto(
    datos: ProductoCreate,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> ProductoOut:
    _, usuario = sesion_usuario
    resultado = crear_producto(db, datos, usuario)
    db.commit()
    return resultado


@router.put("/productos/{producto_id}", response_model=ProductoOut)
def put_producto(
    producto_id: int,
    datos: ProductoUpdate,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> ProductoOut:
    _, usuario = sesion_usuario
    resultado = actualizar_producto(db, producto_id, datos, usuario)
    db.commit()
    return resultado


@router.get("/productos/{producto_id}/lotes", response_model=LotesProductoResponse)
def get_lotes(
    producto_id: int,
    sesion_actual: SesionActual,
    incluir_vencidos: bool = Query(default=False, alias="incluirVencidos"),
    db: Session = Depends(get_db),
) -> LotesProductoResponse:
    return get_lotes_producto(db, producto_id, incluir_vencidos)

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.base_schema import TextoConsulta
from app.db import get_db
from app.modules.alerta.alerta_service import recalcular_alertas_producto
from app.modules.producto.producto_schema import (
    LotesProductoResponse,
    ProductoCreate,
    ProductoOut,
    ProductoUpdate,
    StockMinimoUpdate,
)
from app.modules.producto.producto_service import (
    actualizar_producto,
    actualizar_stock_minimo,
    buscar_por_codigo,
    crear_producto,
    get_lotes_producto,
)
from app.modules.usuario.usuario_model import RolUsuario
from app.security import SesionActual, require_rol

router = APIRouter(tags=["productos"])


@router.get("/productos", response_model=ProductoOut)
def get_producto(
    codigo: TextoConsulta,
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
    if datos.activo is not None:
        recalcular_alertas_producto(resultado.codigo_barras)
    return resultado


@router.put("/productos/{producto_id}/stock-minimo", response_model=ProductoOut)
def put_stock_minimo(
    producto_id: int,
    datos: StockMinimoUpdate,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    db: Session = Depends(get_db),
) -> ProductoOut:
    from app.modules.producto.producto_model import Producto as _Producto
    _, usuario = sesion_usuario
    resultado = actualizar_stock_minimo(db, producto_id, datos.stock_minimo, usuario)
    db.commit()
    prod = db.query(_Producto).filter(_Producto.id == producto_id).first()
    if prod:
        recalcular_alertas_producto(prod.codigo_barras)
    return resultado


@router.get("/productos/{producto_id}/lotes", response_model=LotesProductoResponse)
def get_lotes(
    producto_id: int,
    sesion_actual: SesionActual,
    incluir_vencidos: bool = Query(default=False, alias="incluirVencidos"),
    db: Session = Depends(get_db),
) -> LotesProductoResponse:
    return get_lotes_producto(db, producto_id, incluir_vencidos)

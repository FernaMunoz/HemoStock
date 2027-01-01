import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.modules.auth.auth_service import obtener_config
from app.modules.movimiento.movimiento_schema import (
    AjusteRequest,
    EntradaRequest,
    SalidaRequest,
)
from app.modules.movimiento.movimiento_service import (
    get_movimientos_recientes,
    registrar_ajuste,
    registrar_entrada,
    registrar_salida,
)
from app.modules.usuario.usuario_model import RolUsuario
from app.security import SesionActual, require_rol

logger = logging.getLogger(__name__)

router = APIRouter(tags=["movimientos"])


@router.post("/movimientos/entradas")
def crear_entrada(
    datos: EntradaRequest,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
    config = obtener_config(db)
    respuesta, status_code = registrar_entrada(db, datos, usuario, config)
    db.commit()
    _recalcular_alertas_por_codigo(datos.codigo_barras)
    return JSONResponse(
        content=respuesta.model_dump(mode="json", by_alias=True),
        status_code=status_code,
    )


@router.post("/movimientos/salidas")
def crear_salida(
    datos: SalidaRequest,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
    respuesta, status_code = registrar_salida(db, datos, usuario)
    db.commit()
    _recalcular_alertas_por_lote(db, datos.lote_id)
    return JSONResponse(
        content=respuesta.model_dump(mode="json", by_alias=True),
        status_code=status_code,
    )


@router.get("/movimientos/recientes")
def listar_recientes(
    sesion_actual: SesionActual,
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_actual
    items = get_movimientos_recientes(db, usuario.id)
    return JSONResponse(
        content={
            "items": [m.model_dump(mode="json", by_alias=True) for m in items]
        }
    )


@router.post("/movimientos/{movimiento_id}/ajustes")
def crear_ajuste(
    movimiento_id: int,
    datos: AjusteRequest,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
    respuesta, status_code = registrar_ajuste(db, movimiento_id, datos, usuario)
    db.commit()
    _recalcular_alertas_por_movimiento(db, movimiento_id)
    return JSONResponse(
        content=respuesta.model_dump(mode="json", by_alias=True),
        status_code=status_code,
    )


# ---------------------------------------------------------------------------
# Helpers para recalcular alertas (stub hasta RF-03)
# ---------------------------------------------------------------------------


def _recalcular_alertas_por_codigo(codigo_barras: str) -> None:
    try:
        from app.modules.alerta.alerta_service import recalcular_alertas_producto
        recalcular_alertas_producto(codigo_barras)
    except Exception:
        logger.exception("Error al recalcular alertas para %s", codigo_barras)


def _recalcular_alertas_por_lote(db: Session, lote_id: int) -> None:
    try:
        from app.modules.alerta.alerta_service import recalcular_alertas_producto
        from app.modules.lote.lote_model import Lote
        from app.modules.producto.producto_model import Producto
        lote = db.query(Lote).filter(Lote.id == lote_id).first()
        if lote:
            prod = db.query(Producto).filter(Producto.id == lote.producto_id).first()
            if prod:
                recalcular_alertas_producto(prod.codigo_barras)
    except Exception:
        logger.exception("Error al recalcular alertas para lote %s", lote_id)


def _recalcular_alertas_por_movimiento(db: Session, movimiento_id: int) -> None:
    try:
        from app.modules.alerta.alerta_service import recalcular_alertas_producto
        from app.modules.lote.lote_model import Lote
        from app.modules.movimiento.movimiento_model import Movimiento
        from app.modules.producto.producto_model import Producto
        mov = db.query(Movimiento).filter(Movimiento.id == movimiento_id).first()
        if mov:
            lote = db.query(Lote).filter(Lote.id == mov.lote_id).first()
            if lote:
                prod = db.query(Producto).filter(Producto.id == lote.producto_id).first()
                if prod:
                    recalcular_alertas_producto(prod.codigo_barras)
    except Exception:
        logger.exception("Error al recalcular alertas para movimiento %s", movimiento_id)

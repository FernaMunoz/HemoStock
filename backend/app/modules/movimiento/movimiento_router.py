import logging
from collections.abc import Callable
from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.base_schema import Pagina, TextoConsulta
from app.db import get_db
from app.modules.auth.auth_service import obtener_config
from app.modules.movimiento.movimiento_model import TipoMovimiento
from app.modules.movimiento.movimiento_schema import (
    AjusteRequest,
    EntradaRequest,
    MovimientoOut,
    SalidaRequest,
)
from app.modules.movimiento.movimiento_service import (
    ORDEN_HISTORIAL_VALIDO,
    get_movimientos,
    get_movimientos_producto,
    get_movimientos_recientes,
    registrar_ajuste,
    registrar_entrada,
    registrar_salida,
)
from app.modules.usuario.usuario_model import RolUsuario
from app.security import require_rol

_POR_PAGINA = 20

logger = logging.getLogger(__name__)

router = APIRouter(tags=["movimientos"])


def _guardar(db: Session, operacion: Callable[[], tuple]) -> tuple:
    """
    Ejecuta la operación y hace commit. Si otra solicitud simultánea creó el mismo
    lote o usó el mismo idCliente, la repite una vez: ahora encontrará ese registro.
    """
    try:
        resultado = operacion()
        db.commit()
    except IntegrityError:
        db.rollback()
        resultado = operacion()
        db.commit()
    return resultado


@router.post("/movimientos/entradas")
def crear_entrada(
    datos: EntradaRequest,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
    config = obtener_config(db)
    respuesta, status_code = _guardar(
        db, lambda: registrar_entrada(db, datos, usuario, config)
    )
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
    respuesta, status_code = _guardar(db, lambda: registrar_salida(db, datos, usuario))
    _recalcular_alertas_por_lote(db, datos.lote_id)
    return JSONResponse(
        content=respuesta.model_dump(mode="json", by_alias=True),
        status_code=status_code,
    )


@router.get("/movimientos")
def listar_movimientos(
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    producto: int | None = Query(default=None),
    lote: int | None = Query(default=None),
    codigo_lote: TextoConsulta | None = Query(default=None, alias="codigoLote"),
    desde: date | None = Query(default=None),
    hasta: date | None = Query(default=None),
    usuario: int | None = Query(default=None),
    tipo: TipoMovimiento | None = Query(default=None),
    orden: str = Query(default="fechaHora", pattern=ORDEN_HISTORIAL_VALIDO),
    pagina: Pagina = 1,
    db: Session = Depends(get_db),
) -> JSONResponse:
    items, total = get_movimientos(
        db,
        producto_id=producto,
        lote_id=lote,
        codigo_lote=codigo_lote,
        orden=orden,
        desde=desde,
        hasta=hasta,
        usuario_id=usuario,
        tipo=tipo,
        pagina=pagina,
    )
    return _respuesta_paginada(items, total, pagina)


@router.get("/productos/{producto_id}/movimientos")
def listar_movimientos_producto(
    producto_id: int,
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    pagina: Pagina = 1,
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
    items, total = get_movimientos_producto(db, producto_id, usuario, pagina)
    return _respuesta_paginada(items, total, pagina)


def _respuesta_paginada(
    items: list[MovimientoOut], total: int, pagina: int
) -> JSONResponse:
    return JSONResponse(
        content={
            "items": [m.model_dump(mode="json", by_alias=True) for m in items],
            "total": total,
            "pagina": pagina,
            "porPagina": _POR_PAGINA,
        }
    )


@router.get("/movimientos/recientes")
def listar_recientes(
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.tens, RolUsuario.tm)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_usuario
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
    respuesta, status_code = _guardar(
        db, lambda: registrar_ajuste(db, movimiento_id, datos, usuario)
    )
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

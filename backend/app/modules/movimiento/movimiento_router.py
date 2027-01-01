import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.modules.auth.auth_service import obtener_config
from app.modules.movimiento.movimiento_schema import EntradaRequest, EntradaResponse
from app.modules.movimiento.movimiento_service import registrar_entrada
from app.modules.usuario.usuario_model import RolUsuario
from app.security import require_rol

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

    _recalcular_alertas(datos.codigo_barras)

    return JSONResponse(
        content=respuesta.model_dump(mode="json", by_alias=True),
        status_code=status_code,
    )


def _recalcular_alertas(codigo_barras: str) -> None:
    """Stub: recalcula alertas en transacción separada después del commit. Implementado en RF-03."""
    try:
        from app.modules.alerta.alerta_service import recalcular_alertas_producto

        recalcular_alertas_producto(codigo_barras)
    except Exception:
        logger.exception("Error al recalcular alertas para %s (no revierte la entrada)", codigo_barras)

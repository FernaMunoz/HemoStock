from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.base_schema import Pagina
from app.db import get_db
from app.modules.alerta.alerta_model import TipoAlerta
from app.modules.alerta.alerta_schema import AlertaListResponse
from app.modules.alerta.alerta_service import ORDEN_VALIDO, get_alertas, marcar_revisada
from app.modules.producto.producto_model import TipoProducto
from app.security import SesionActual

router = APIRouter(tags=["alertas"])


@router.get("/alertas", response_model=AlertaListResponse)
def listar_alertas(
    sesion_actual: SesionActual,
    activa: bool = Query(default=True),
    tipo: TipoAlerta | None = Query(default=None),
    tipo_producto: TipoProducto | None = Query(default=None, alias="tipoProducto"),
    orden: str = Query(default="-creadaEn", pattern=ORDEN_VALIDO),
    pagina: Pagina = 1,
    db: Session = Depends(get_db),
) -> AlertaListResponse:
    _, usuario = sesion_actual
    return get_alertas(
        db,
        usuario,
        activa=activa,
        tipo=tipo,
        pagina=pagina,
        tipo_producto=tipo_producto,
        orden=orden,
    )


@router.patch("/alertas/{alerta_id}/revisada")
def patch_revisada(
    alerta_id: int,
    sesion_actual: SesionActual,
    db: Session = Depends(get_db),
) -> JSONResponse:
    _, usuario = sesion_actual
    alerta_out = marcar_revisada(db, alerta_id, usuario)
    db.commit()
    return JSONResponse(content=alerta_out.model_dump(mode="json", by_alias=True))

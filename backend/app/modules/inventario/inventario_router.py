from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.base_schema import Pagina, TextoConsulta
from app.db import get_db
from app.modules.inventario.inventario_service import ORDEN_VALIDO, get_inventario
from app.modules.producto.producto_model import TipoProducto
from app.modules.producto.producto_schema import EstadoProducto
from app.security import SesionActual

router = APIRouter(tags=["inventario"])


@router.get("/inventario")
def listar_inventario(
    sesion_actual: SesionActual,
    q: TextoConsulta | None = Query(default=None),
    tipo: TipoProducto | None = Query(default=None),
    estado: EstadoProducto | None = Query(default=None),
    vence_desde: date | None = Query(default=None, alias="venceDesde"),
    vence_hasta: date | None = Query(default=None, alias="venceHasta"),
    activo: bool = Query(default=True),
    orden: str = Query(default="nombre", pattern=ORDEN_VALIDO),
    pagina: Pagina = 1,
    db: Session = Depends(get_db),
) -> JSONResponse:
    resultado = get_inventario(
        db,
        q=q,
        tipo=tipo,
        estado=estado,
        orden=orden,
        pagina=pagina,
        vence_desde=vence_desde,
        vence_hasta=vence_hasta,
        activo=activo,
    )
    return JSONResponse(content=resultado.model_dump(mode="json", by_alias=True))

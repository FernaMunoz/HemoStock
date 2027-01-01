from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.modules.inventario.inventario_service import get_inventario
from app.modules.producto.producto_model import TipoProducto
from app.security import SesionActual

router = APIRouter(tags=["inventario"])


@router.get("/inventario")
def listar_inventario(
    sesion_actual: SesionActual,
    q: str | None = Query(default=None),
    tipo: TipoProducto | None = Query(default=None),
    estado: str | None = Query(default=None),
    orden: str = Query(default="nombre"),
    pagina: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
) -> JSONResponse:
    resultado = get_inventario(
        db, q=q, tipo=tipo, estado=estado, orden=orden, pagina=pagina
    )
    return JSONResponse(content=resultado.model_dump(mode="json", by_alias=True))

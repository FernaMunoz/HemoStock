from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ErrorNegocio
from app.modules.producto.producto_model import TipoProducto
from app.modules.registro_actividad.registro_actividad_service import registrar
from app.modules.reporte.reporte_service import (
    describir_filtros,
    generar_pdf,
    generar_reporte_datos,
    generar_xlsx,
)
from app.modules.usuario.usuario_model import RolUsuario
from app.security import require_rol

router = APIRouter(tags=["reportes"])

_MIME_PDF = "application/pdf"
_MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/reportes/consumo")
def get_reporte_consumo(
    sesion_usuario: tuple = Depends(require_rol(RolUsuario.jefatura)),
    desde: date = Query(...),
    hasta: date = Query(...),
    tipo: TipoProducto | None = Query(default=None),
    producto: int | None = Query(default=None),
    usuario: int | None = Query(default=None),
    formato: str = Query(default="json"),
    db: Session = Depends(get_db),
) -> Response:
    _, usuario_actual = sesion_usuario

    if formato not in ("json", "pdf", "xlsx"):
        raise ErrorNegocio(
            "DATO_INVALIDO",
            "El formato debe ser 'json', 'pdf' o 'xlsx'.",
            400,
            campo="formato",
        )

    reporte = generar_reporte_datos(
        db,
        desde=desde,
        hasta=hasta,
        tipo=tipo,
        producto_id=producto,
        usuario_id=usuario,
    )

    if formato == "json":
        return JSONResponse(content=reporte.model_dump(mode="json", by_alias=True))

    filtros = describir_filtros(db, tipo, producto, usuario)
    nombre = f"Reporte_consumo_{desde}_{hasta}"

    if formato == "pdf":
        contenido = generar_pdf(reporte, usuario_actual, filtros)
        registrar(
            db,
            "descarga_reporte",
            {"formato": "pdf", "desde": str(desde), "hasta": str(hasta)},
            usuario_id=usuario_actual.id,
        )
        db.commit()
        return Response(
            content=contenido,
            media_type=_MIME_PDF,
            headers={"Content-Disposition": f'attachment; filename="{nombre}.pdf"'},
        )

    # xlsx
    contenido = generar_xlsx(reporte, usuario_actual, filtros)
    registrar(
        db,
        "descarga_reporte",
        {"formato": "xlsx", "desde": str(desde), "hasta": str(hasta)},
        usuario_id=usuario_actual.id,
    )
    db.commit()
    return Response(
        content=contenido,
        media_type=_MIME_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{nombre}.xlsx"'},
    )

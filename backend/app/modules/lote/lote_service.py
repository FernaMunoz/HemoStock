from datetime import date

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.lote.lote_model import Lote
from app.reloj import fecha_hoy


def buscar_o_crear_lote(
    db: Session,
    producto_id: int,
    codigo_lote: str,
    fecha_vencimiento: date,
) -> Lote:
    lote = (
        db.query(Lote)
        .filter(Lote.producto_id == producto_id, Lote.codigo_lote == codigo_lote)
        .first()
    )
    if lote is None:
        lote = Lote(
            producto_id=producto_id,
            codigo_lote=codigo_lote,
            fecha_vencimiento=fecha_vencimiento,
            stock=0,
        )
        db.add(lote)
        db.flush()
    elif lote.fecha_vencimiento != fecha_vencimiento:
        raise ErrorNegocio(
            "VENCIMIENTO_DISTINTO",
            f"El lote {codigo_lote} ya existe con fecha de vencimiento "
            f"{lote.fecha_vencimiento.strftime('%d/%m/%Y')}.",
            409,
            campo="fechaVencimiento",
        )
    return lote


def stock_disponible_producto(db: Session, producto_id: int) -> int:
    """Suma el stock de los lotes no vencidos del producto."""
    hoy = fecha_hoy()
    resultado = (
        db.query(func.coalesce(func.sum(Lote.stock), 0))
        .filter(
            Lote.producto_id == producto_id,
            Lote.stock > 0,
            Lote.fecha_vencimiento > hoy,
        )
        .scalar()
    )
    return int(resultado)

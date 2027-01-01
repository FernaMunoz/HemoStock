import logging
from datetime import date

from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.lote.lote_model import Lote
from app.modules.lote.lote_service import buscar_o_crear_lote, stock_disponible_producto
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.movimiento.movimiento_schema import AdvertenciaOut, EntradaRequest, EntradaResponse
from app.modules.producto.producto_model import Producto, TipoProducto
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.reloj import ahora

logger = logging.getLogger(__name__)

_TIPO_POR_ROL = {
    RolUsuario.tens: TipoProducto.insumo,
    RolUsuario.tm: TipoProducto.reactivo,
}


def _verificar_tipo_producto(usuario: Usuario, producto: Producto) -> None:
    tipo_esperado = _TIPO_POR_ROL.get(usuario.rol)
    if tipo_esperado is None or producto.tipo != tipo_esperado:
        rol_correcto = "TENS" if producto.tipo == TipoProducto.insumo else "TM"
        raise ErrorNegocio(
            "TIPO_NO_PERMITIDO",
            f"Solo los {rol_correcto} pueden registrar movimientos de este producto.",
            403,
        )


def registrar_entrada(
    db: Session,
    datos: EntradaRequest,
    usuario: Usuario,
    config: Configuracion,
) -> tuple[EntradaResponse, int]:
    """Retorna (respuesta, status_code): 200 si idCliente ya existía, 201 si es nuevo."""

    # Idempotencia: si el idCliente ya existe, devolver el movimiento original
    existente = (
        db.query(Movimiento).filter(Movimiento.id_cliente == datos.id_cliente).first()
    )
    if existente is not None:
        lote = db.query(Lote).filter(Lote.id == existente.lote_id).first()
        producto = db.query(Producto).filter(Producto.id == lote.producto_id).first()
        return (
            EntradaResponse(
                id_movimiento=existente.id,
                producto=producto.nombre,
                lote=lote.codigo_lote,
                stock_lote=lote.stock,
                stock_disponible=stock_disponible_producto(db, producto.id),
                usuario=usuario.nombre_usuario,
                fecha_hora=existente.fecha_hora,
                advertencias=[],
            ),
            200,
        )

    # Validar producto
    producto = (
        db.query(Producto).filter(Producto.codigo_barras == datos.codigo_barras).first()
    )
    if producto is None:
        raise ErrorNegocio(
            "PRODUCTO_NO_ENCONTRADO",
            "No se encontró un producto con ese código de barras.",
            404,
        )
    if not producto.activo:
        raise ErrorNegocio("PRODUCTO_INACTIVO", "El producto está desactivado.", 409)

    _verificar_tipo_producto(usuario, producto)

    # Validar fecha de vencimiento > hoy
    hoy = date.today()
    if datos.fecha_vencimiento <= hoy:
        raise ErrorNegocio(
            "LOTE_VENCIDO",
            "No se puede registrar una entrada con fecha de vencimiento pasada.",
            409,
            campo="fechaVencimiento",
        )

    # Buscar o crear lote, luego bloquearlo con FOR UPDATE
    lote = buscar_o_crear_lote(db, producto.id, datos.lote, datos.fecha_vencimiento)
    lote = (
        db.query(Lote).filter(Lote.id == lote.id).with_for_update().first()
    )

    movimiento = Movimiento(
        tipo=TipoMovimiento.entrada,
        lote_id=lote.id,
        cantidad=datos.cantidad,
        variacion_stock=datos.cantidad,
        usuario_id=usuario.id,
        fecha_hora=ahora(),
        documento_respaldo=datos.documento_respaldo,
        id_cliente=datos.id_cliente,
    )
    db.add(movimiento)
    lote.stock += datos.cantidad
    db.flush()

    advertencias: list[AdvertenciaOut] = []
    dias_restantes = (datos.fecha_vencimiento - hoy).days
    if 0 < dias_restantes <= config.plazo_aviso_dias:
        advertencias.append(
            AdvertenciaOut(
                codigo="VENCIMIENTO_CERCANO",
                mensaje=(
                    f"La fecha de vencimiento está dentro del plazo de aviso "
                    f"({config.plazo_aviso_dias} días)."
                ),
            )
        )

    return (
        EntradaResponse(
            id_movimiento=movimiento.id,
            producto=producto.nombre,
            lote=lote.codigo_lote,
            stock_lote=lote.stock,
            stock_disponible=stock_disponible_producto(db, producto.id),
            usuario=usuario.nombre_usuario,
            fecha_hora=movimiento.fecha_hora,
            advertencias=advertencias,
        ),
        201,
    )

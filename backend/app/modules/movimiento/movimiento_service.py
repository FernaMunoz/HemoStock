import logging
import uuid
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import Query, Session

from app.errors import ErrorNegocio

_SANTIAGO = ZoneInfo("America/Santiago")

from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.lote.lote_model import Lote
from app.modules.lote.lote_service import buscar_o_crear_lote, stock_disponible_producto
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.movimiento.movimiento_schema import (
    AdvertenciaOut,
    AjusteRequest,
    AjusteResponse,
    EntradaRequest,
    EntradaResponse,
    LoteResumen,
    MovimientoOut,
    ProductoResumen,
    SalidaRequest,
    SalidaResponse,
    UsuarioResumenMov,
)
from app.modules.producto.producto_model import Producto, TipoProducto
from app.modules.registro_actividad.registro_actividad_service import registrar_rechazo
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.orden import ordenar, patron_orden
from app.reloj import ahora, fecha_hoy

logger = logging.getLogger(__name__)

_TIPO_POR_ROL = {
    RolUsuario.tens: TipoProducto.insumo,
    RolUsuario.tm: TipoProducto.reactivo,
}


def _verificar_tipo_producto(db: Session, usuario: Usuario, producto: Producto) -> None:
    tipo_esperado = _TIPO_POR_ROL.get(usuario.rol)
    if tipo_esperado is None or producto.tipo != tipo_esperado:
        rol_correcto = "TENS" if producto.tipo == TipoProducto.insumo else "TM"
        registrar_rechazo(db, usuario, "registrar movimiento", "TIPO_NO_PERMITIDO")
        raise ErrorNegocio(
            "TIPO_NO_PERMITIDO",
            f"Solo los {rol_correcto} pueden registrar movimientos de este producto.",
            403,
        )


# ---------------------------------------------------------------------------
# Idempotencia y bloqueo de lote (RNF-02)
# ---------------------------------------------------------------------------


def _buscar_por_id_cliente(db: Session, id_cliente: uuid.UUID) -> Movimiento | None:
    return db.query(Movimiento).filter(Movimiento.id_cliente == id_cliente).first()


def _bloquear_lote(db: Session, lote_id: int) -> Lote | None:
    """
    SELECT ... FOR UPDATE. populate_existing relee el stock después de obtener el
    bloqueo; sin él, SQLAlchemy conserva el valor leído antes y se pierden sumas.
    """
    return (
        db.query(Lote)
        .filter(Lote.id == lote_id)
        .populate_existing()
        .with_for_update()
        .first()
    )


def _respuesta_existente(
    db: Session, existente: Movimiento, usuario: Usuario
) -> EntradaResponse:
    """Respuesta para un idCliente repetido, en entradas y salidas."""
    lote = db.query(Lote).filter(Lote.id == existente.lote_id).first()
    producto = db.query(Producto).filter(Producto.id == lote.producto_id).first()
    return EntradaResponse(
        id_movimiento=existente.id,
        producto=producto.nombre,
        lote=lote.codigo_lote,
        stock_lote=lote.stock,
        stock_disponible=stock_disponible_producto(db, producto.id),
        usuario=usuario.nombre_usuario,
        fecha_hora=existente.fecha_hora,
        advertencias=[],
    )


def _respuesta_ajuste_existente(
    db: Session, existente: Movimiento, usuario: Usuario
) -> AjusteResponse:
    lote = db.query(Lote).filter(Lote.id == existente.lote_id).first()
    return AjusteResponse(
        id_movimiento=existente.id,
        movimiento_original_id=existente.movimiento_original_id,
        variacion_stock=existente.variacion_stock,
        stock_lote=lote.stock,
        usuario=usuario.nombre_usuario,
        fecha_hora=existente.fecha_hora,
        advertencias=[],
    )


# ---------------------------------------------------------------------------
# RF-01: Entradas
# ---------------------------------------------------------------------------


def registrar_entrada(
    db: Session,
    datos: EntradaRequest,
    usuario: Usuario,
    config: Configuracion,
) -> tuple[EntradaResponse, int]:
    """Retorna (respuesta, status_code): 200 si idCliente ya existía, 201 si es nuevo."""

    existente = _buscar_por_id_cliente(db, datos.id_cliente)
    if existente is not None:
        return _respuesta_existente(db, existente, usuario), 200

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

    _verificar_tipo_producto(db, usuario, producto)

    hoy = fecha_hoy()
    if datos.fecha_vencimiento <= hoy:
        raise ErrorNegocio(
            "LOTE_VENCIDO",
            "No se puede registrar una entrada con fecha de vencimiento pasada.",
            409,
            campo="fechaVencimiento",
        )

    lote = buscar_o_crear_lote(db, producto.id, datos.lote, datos.fecha_vencimiento)
    lote = _bloquear_lote(db, lote.id)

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


# ---------------------------------------------------------------------------
# RF-02: Salidas
# ---------------------------------------------------------------------------


def registrar_salida(
    db: Session,
    datos: SalidaRequest,
    usuario: Usuario,
) -> tuple[SalidaResponse, int]:
    """Retorna (respuesta, status_code): 200 si idCliente ya existía, 201 si es nuevo."""

    existente = _buscar_por_id_cliente(db, datos.id_cliente)
    if existente is not None:
        return _respuesta_existente(db, existente, usuario), 200

    lote = _bloquear_lote(db, datos.lote_id)
    if lote is None:
        raise ErrorNegocio("NO_ENCONTRADO", "El lote no existe.", 404)

    # Un reenvío simultáneo pudo guardarse mientras se esperaba el bloqueo
    existente = _buscar_por_id_cliente(db, datos.id_cliente)
    if existente is not None:
        return _respuesta_existente(db, existente, usuario), 200

    producto = db.query(Producto).filter(Producto.id == lote.producto_id).first()
    _verificar_tipo_producto(db, usuario, producto)

    if datos.tipo == "baja" and datos.motivo_baja is None:
        raise ErrorNegocio(
            "DATO_INVALIDO",
            "El motivo de baja es obligatorio.",
            400,
            campo="motivoBaja",
        )

    if lote.stock == 0:
        raise ErrorNegocio(
            "SIN_STOCK",
            "No hay stock registrado de este lote. Puede haber una diferencia con el "
            "stock físico: revíselo antes de continuar.",
            409,
        )

    if datos.cantidad > lote.stock:
        raise ErrorNegocio(
            "STOCK_INSUFICIENTE",
            f"La cantidad supera el stock del lote ({lote.stock} disponibles).",
            409,
            campo="cantidad",
            detalle={"stockLote": lote.stock},
        )

    hoy = fecha_hoy()
    if datos.tipo == "uso" and lote.fecha_vencimiento <= hoy:
        raise ErrorNegocio(
            "LOTE_VENCIDO",
            "El lote está vencido. Regístrelo como baja.",
            409,
        )

    advertencias: list[AdvertenciaOut] = []
    if datos.tipo == "uso":
        lote_sugerido = (
            db.query(Lote)
            .filter(
                Lote.producto_id == producto.id,
                Lote.stock > 0,
                Lote.fecha_vencimiento > hoy,
            )
            .order_by(Lote.fecha_vencimiento, Lote.id)
            .first()
        )
        if (
            lote_sugerido is not None
            and lote_sugerido.fecha_vencimiento < lote.fecha_vencimiento
        ):
            advertencias.append(
                AdvertenciaOut(
                    codigo="LOTE_NO_SUGERIDO",
                    mensaje="Hay un lote con fecha de vencimiento más próxima. Se recomienda usarlo primero.",
                )
            )

    tipo_mov = TipoMovimiento.uso if datos.tipo == "uso" else TipoMovimiento.baja
    movimiento = Movimiento(
        tipo=tipo_mov,
        lote_id=lote.id,
        cantidad=datos.cantidad,
        variacion_stock=-datos.cantidad,
        usuario_id=usuario.id,
        fecha_hora=ahora(),
        motivo=datos.motivo_baja.value if datos.motivo_baja else None,
        comentario=datos.comentario,
        id_cliente=datos.id_cliente,
    )
    db.add(movimiento)
    lote.stock -= datos.cantidad
    db.flush()

    return (
        SalidaResponse(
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


# ---------------------------------------------------------------------------
# RF-12: Ajustes
# ---------------------------------------------------------------------------


def registrar_ajuste(
    db: Session,
    movimiento_id: int,
    datos: AjusteRequest,
    usuario: Usuario,
) -> tuple[AjusteResponse, int]:
    """Retorna (respuesta, status_code): 200 si idCliente ya existía, 201 si es nuevo."""

    existente = _buscar_por_id_cliente(db, datos.id_cliente)
    if existente is not None:
        return _respuesta_ajuste_existente(db, existente, usuario), 200

    original = db.query(Movimiento).filter(Movimiento.id == movimiento_id).first()
    if original is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No existe el movimiento indicado.", 404)

    if original.tipo == TipoMovimiento.ajuste:
        raise ErrorNegocio(
            "MOVIMIENTO_YA_AJUSTADO",
            "No se puede ajustar un ajuste.",
            409,
            detalle={"ajusteId": original.id},
        )

    lote = _bloquear_lote(db, original.lote_id)

    # Un reenvío simultáneo pudo guardarse mientras se esperaba el bloqueo
    existente = _buscar_por_id_cliente(db, datos.id_cliente)
    if existente is not None:
        return _respuesta_ajuste_existente(db, existente, usuario), 200

    ajuste_previo = (
        db.query(Movimiento)
        .filter(Movimiento.movimiento_original_id == movimiento_id)
        .first()
    )
    if ajuste_previo is not None:
        raise ErrorNegocio(
            "MOVIMIENTO_YA_AJUSTADO",
            "Este movimiento ya fue corregido.",
            409,
            detalle={"ajusteId": ajuste_previo.id},
        )

    producto = db.query(Producto).filter(Producto.id == lote.producto_id).first()
    _verificar_tipo_producto(db, usuario, producto)

    if not producto.activo:
        raise ErrorNegocio(
            "PRODUCTO_INACTIVO",
            "El producto está desactivado. Reactívelo antes de registrar el ajuste.",
            409,
        )

    if original.tipo == TipoMovimiento.entrada:
        variacion = datos.cantidad_corregida - original.cantidad
    else:
        variacion = -(datos.cantidad_corregida - original.cantidad)

    nuevo_stock = lote.stock + variacion
    if nuevo_stock < 0:
        raise ErrorNegocio(
            "STOCK_INSUFICIENTE",
            f"El ajuste dejaría el stock en negativo (stock actual: {lote.stock}).",
            409,
            campo="cantidadCorregida",
        )

    ajuste = Movimiento(
        tipo=TipoMovimiento.ajuste,
        lote_id=original.lote_id,
        cantidad=datos.cantidad_corregida,
        variacion_stock=variacion,
        usuario_id=usuario.id,
        fecha_hora=ahora(),
        motivo=datos.motivo,
        movimiento_original_id=movimiento_id,
        id_cliente=datos.id_cliente,
    )
    db.add(ajuste)
    lote.stock += variacion
    db.flush()

    return (
        AjusteResponse(
            id_movimiento=ajuste.id,
            movimiento_original_id=movimiento_id,
            variacion_stock=variacion,
            stock_lote=lote.stock,
            usuario=usuario.nombre_usuario,
            fecha_hora=ajuste.fecha_hora,
            advertencias=[],
        ),
        201,
    )


# ---------------------------------------------------------------------------
# GET /movimientos/recientes (RF-12)
# ---------------------------------------------------------------------------


def get_movimientos_recientes(db: Session, usuario_id: int) -> list[MovimientoOut]:
    movimientos = (
        db.query(Movimiento)
        .filter(Movimiento.usuario_id == usuario_id)
        .order_by(Movimiento.fecha_hora.desc())
        .limit(20)
        .all()
    )
    return [_to_movimiento_out(db, m) for m in movimientos]


def _stock_lote_historico(
    db: Session, lote_id: int, fecha_hora: datetime, mov_id: int
) -> int:
    """Stock del lote justo después de mov_id, calculado como suma acumulada."""
    total = db.scalar(
        select(func.coalesce(func.sum(Movimiento.variacion_stock), 0)).where(
            Movimiento.lote_id == lote_id,
            or_(
                Movimiento.fecha_hora < fecha_hora,
                and_(
                    Movimiento.fecha_hora == fecha_hora,
                    Movimiento.id <= mov_id,
                ),
            ),
        )
    )
    return int(total or 0)


def _to_movimiento_out(
    db: Session, m: Movimiento, stock_lote: int | None = None
) -> MovimientoOut:
    lote = db.query(Lote).filter(Lote.id == m.lote_id).first()
    producto = db.query(Producto).filter(Producto.id == lote.producto_id).first()
    usuario = db.query(Usuario).filter(Usuario.id == m.usuario_id).first()
    ajuste = (
        db.query(Movimiento)
        .filter(Movimiento.movimiento_original_id == m.id)
        .first()
    )
    return MovimientoOut(
        id=m.id,
        tipo=m.tipo.value,
        producto=ProductoResumen(
            id=producto.id,
            nombre=producto.nombre,
            tipo=producto.tipo.value,
        ),
        lote=LoteResumen(
            id=lote.id,
            codigo_lote=lote.codigo_lote,
            fecha_vencimiento=lote.fecha_vencimiento,
        ),
        cantidad=m.cantidad,
        variacion_stock=m.variacion_stock,
        stock_lote=stock_lote if stock_lote is not None else lote.stock,
        usuario=UsuarioResumenMov(id=usuario.id, nombre_completo=usuario.nombre_completo),
        fecha_hora=m.fecha_hora,
        documento_respaldo=m.documento_respaldo,
        motivo=m.motivo,
        comentario=m.comentario,
        movimiento_original_id=m.movimiento_original_id,
        ajuste_id=ajuste.id if ajuste else None,
    )


# ---------------------------------------------------------------------------
# RF-09: Historial de movimientos
# ---------------------------------------------------------------------------

_POR_PAGINA_HISTORIAL = 20

# Stock de cada lote después de cada movimiento, para poder ordenar por él
_STOCK_LOTE = select(
    Movimiento.id.label("movimiento_id"),
    func.sum(Movimiento.variacion_stock)
    .over(
        partition_by=Movimiento.lote_id,
        order_by=(Movimiento.fecha_hora, Movimiento.id),
    )
    .label("stock"),
).subquery()

_ORDEN_HISTORIAL = {
    "fechaHora": Movimiento.fecha_hora,
    "tipo": cast(Movimiento.tipo, String),
    "producto": func.lower(Producto.nombre),
    "lote": func.lower(Lote.codigo_lote),
    "cantidad": Movimiento.cantidad,
    "stockLote": _STOCK_LOTE.c.stock,
    "usuario": func.lower(Usuario.nombre_completo),
    "motivo": func.lower(Movimiento.motivo),
}
ORDEN_HISTORIAL_VALIDO = patron_orden(_ORDEN_HISTORIAL)


def get_movimientos(
    db: Session,
    producto_id: int | None = None,
    lote_id: int | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    usuario_id: int | None = None,
    tipo: TipoMovimiento | None = None,
    pagina: int = 1,
    codigo_lote: str | None = None,
    orden: str = "fechaHora",
) -> tuple[list[MovimientoOut], int]:
    if desde is not None and hasta is not None and desde > hasta:
        raise ErrorNegocio(
            "PERIODO_INVALIDO",
            "La fecha inicial no puede ser posterior a la fecha final.",
            400,
        )

    query = (
        db.query(Movimiento)
        .join(Lote, Movimiento.lote_id == Lote.id)
        .join(Producto, Lote.producto_id == Producto.id)
        .join(Usuario, Movimiento.usuario_id == Usuario.id)
    )

    if producto_id is not None:
        query = query.filter(Lote.producto_id == producto_id)

    if lote_id is not None:
        query = query.filter(Movimiento.lote_id == lote_id)

    if codigo_lote is not None:
        query = query.filter(
            func.lower(Lote.codigo_lote) == codigo_lote.strip().lower()
        )

    if desde is not None:
        dt_desde = datetime.combine(desde, time.min).replace(tzinfo=_SANTIAGO)
        query = query.filter(Movimiento.fecha_hora >= dt_desde)

    if hasta is not None:
        dt_hasta = datetime.combine(hasta, time.max).replace(tzinfo=_SANTIAGO)
        query = query.filter(Movimiento.fecha_hora <= dt_hasta)

    if usuario_id is not None:
        query = query.filter(Movimiento.usuario_id == usuario_id)

    if tipo is not None:
        query = query.filter(Movimiento.tipo == tipo)

    if orden.removeprefix("-") == "stockLote":
        query = query.join(_STOCK_LOTE, _STOCK_LOTE.c.movimiento_id == Movimiento.id)
    sentido = Movimiento.id.desc() if orden == "-fechaHora" else Movimiento.id.asc()
    query = ordenar(query, _ORDEN_HISTORIAL, orden, Movimiento.fecha_hora, sentido)

    return _paginar_historial(db, query, pagina)


def get_movimientos_producto(
    db: Session, producto_id: int, usuario: Usuario, pagina: int = 1
) -> tuple[list[MovimientoOut], int]:
    """Historial de un producto, para elegir el movimiento que se va a ajustar (RF-12)."""
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if producto is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No se encontró el producto.", 404)
    _verificar_tipo_producto(db, usuario, producto)

    query = (
        db.query(Movimiento)
        .join(Lote, Movimiento.lote_id == Lote.id)
        .filter(Lote.producto_id == producto_id)
        .order_by(Movimiento.fecha_hora.desc(), Movimiento.id.desc())
    )
    return _paginar_historial(db, query, pagina)


def _paginar_historial(
    db: Session, query: Query[Movimiento], pagina: int
) -> tuple[list[MovimientoOut], int]:
    total = query.count()
    movimientos = (
        query.offset((pagina - 1) * _POR_PAGINA_HISTORIAL)
        .limit(_POR_PAGINA_HISTORIAL)
        .all()
    )

    items = [
        _to_movimiento_out(
            db,
            m,
            stock_lote=_stock_lote_historico(db, m.lote_id, m.fecha_hora, m.id),
        )
        for m in movimientos
    ]
    return items, total

import logging
from datetime import date

from sqlalchemy import String, case, cast, func, select
from sqlalchemy.orm import Session, aliased

from app.errors import ErrorNegocio
from app.modules.alerta.alerta_model import Alerta, TipoAlerta
from app.modules.alerta.alerta_schema import (
    AlertaListResponse,
    AlertaOut,
    LoteResumenAlerta,
    ProductoResumenAlerta,
    ResumenAlertas,
    UsuarioResumenAlerta,
)
from app.modules.lote.lote_model import Lote
from app.modules.lote.lote_service import stock_disponible_producto
from app.modules.producto.producto_model import Producto, TipoProducto
from app.modules.registro_actividad.registro_actividad_service import (
    registrar,
    registrar_rechazo,
)
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.orden import ordenar, patron_orden
from app.reloj import ahora, fecha_hoy

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Recálculo de alertas
# ---------------------------------------------------------------------------


def recalcular_alertas_producto(codigo_barras: str) -> None:
    """Abre su propia sesión. Se llama después del commit de un movimiento."""
    from app.db import SessionLocal
    from app.modules.configuracion.configuracion_model import Configuracion

    db = SessionLocal()
    try:
        producto = (
            db.query(Producto).filter(Producto.codigo_barras == codigo_barras).first()
        )
        if producto is None:
            return
        config = db.query(Configuracion).filter(Configuracion.id == 1).first()
        plazo = config.plazo_aviso_dias if config else 30
        _recalcular_para_producto(db, producto, plazo)
        db.commit()
    except Exception:
        logger.exception("Error al recalcular alertas para %s", codigo_barras)
        db.rollback()
    finally:
        db.close()


def _recalcular_para_producto(
    db: Session, producto: Producto, plazo_aviso_dias: int
) -> None:
    """Calcula y actualiza alertas para un producto. La sesión no se comitea aquí."""
    if not producto.activo:
        # Un producto desactivado no genera alertas: se cierran las que tenga
        db.query(Alerta).filter(
            Alerta.producto_id == producto.id, Alerta.activa.is_(True)
        ).update({"activa": False, "cerrada_en": ahora()})
        return

    hoy = fecha_hoy()
    lotes = db.query(Lote).filter(Lote.producto_id == producto.id).all()

    # 1. Stock disponible (suma de lotes no vencidos)
    stock_disp = sum(l.stock for l in lotes if l.fecha_vencimiento > hoy)

    # 2. Alerta de stock bajo
    alerta_sb = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto.id,
            Alerta.tipo == TipoAlerta.stock_bajo,
            Alerta.activa == True,  # noqa: E712
        )
        .first()
    )
    necesita_sb = (
        producto.stock_minimo is not None and stock_disp <= producto.stock_minimo
    )
    if necesita_sb and alerta_sb is None:
        db.add(
            Alerta(
                tipo=TipoAlerta.stock_bajo,
                producto_id=producto.id,
                lote_id=None,
                activa=True,
                creada_en=ahora(),
            )
        )
    elif not necesita_sb and alerta_sb is not None:
        alerta_sb.activa = False
        alerta_sb.cerrada_en = ahora()

    # 3. Alertas de vencimiento por lote
    for lote in lotes:
        alerta_vc = (
            db.query(Alerta)
            .filter(
                Alerta.lote_id == lote.id,
                Alerta.activa == True,  # noqa: E712
            )
            .first()
        )

        # Sin stock: cerrar alerta si existe
        if lote.stock == 0:
            if alerta_vc is not None:
                alerta_vc.activa = False
                alerta_vc.cerrada_en = ahora()
            continue

        dias_restantes = (lote.fecha_vencimiento - hoy).days
        if dias_restantes <= 0:
            tipo_necesario: TipoAlerta | None = TipoAlerta.vencido
        elif dias_restantes <= plazo_aviso_dias:
            tipo_necesario = TipoAlerta.proximo_vencimiento
        else:
            tipo_necesario = None

        if tipo_necesario is None:
            if alerta_vc is not None:
                alerta_vc.activa = False
                alerta_vc.cerrada_en = ahora()
        else:
            if alerta_vc is None:
                db.add(
                    Alerta(
                        tipo=tipo_necesario,
                        producto_id=producto.id,
                        lote_id=lote.id,
                        activa=True,
                        creada_en=ahora(),
                    )
                )
            elif alerta_vc.tipo != tipo_necesario:
                # Actualizar tipo (p. ej. proximo_vencimiento → vencido)
                alerta_vc.tipo = tipo_necesario
                if tipo_necesario == TipoAlerta.vencido:
                    _pedir_nueva_revision(db, alerta_vc)


def _pedir_nueva_revision(db: Session, alerta: Alerta) -> None:
    """Un lote que vence es una situación nueva: hay que revisar la alerta otra vez."""
    if alerta.revisada_en is None:
        return
    registrar(
        db,
        "alerta_revision_reiniciada",
        {
            "alerta_id": alerta.id,
            "revisada_por": alerta.revisada_por,
            "revisada_en": alerta.revisada_en.isoformat(),
        },
    )
    alerta.revisada_por = None
    alerta.revisada_en = None


# ---------------------------------------------------------------------------
# GET /alertas
# ---------------------------------------------------------------------------

_POR_PAGINA = 20

_ORDEN = {
    "creadaEn": Alerta.creada_en,
    # Del más urgente al menos urgente
    "tipo": case(
        (Alerta.tipo == TipoAlerta.vencido, 0),
        (Alerta.tipo == TipoAlerta.proximo_vencimiento, 1),
        else_=2,
    ),
    "producto": func.lower(Producto.nombre),
    "tipoProducto": cast(Producto.tipo, String),
    "lote": func.lower(Lote.codigo_lote),
    "stockLote": Lote.stock,
    "stockMinimo": Producto.stock_minimo,
    "diasRestantes": Lote.fecha_vencimiento,
    "revisadaEn": Alerta.revisada_en,
    "cerradaEn": Alerta.cerrada_en,
}
ORDEN_VALIDO = patron_orden([*_ORDEN, "stockDisponible"])


def get_alertas(
    db: Session,
    usuario: Usuario,
    activa: bool = True,
    tipo: TipoAlerta | None = None,
    pagina: int = 1,
    tipo_producto: TipoProducto | None = None,
    orden: str = "-creadaEn",
) -> AlertaListResponse:
    hoy = fecha_hoy()

    base = db.query(Alerta).join(Producto, Alerta.producto_id == Producto.id)

    if usuario.rol == RolUsuario.tens:
        base = base.filter(Producto.tipo == TipoProducto.insumo)
    elif usuario.rol == RolUsuario.tm:
        base = base.filter(Producto.tipo == TipoProducto.reactivo)

    # Resumen: conteo de alertas activas según rol (ignora el filtro activa/tipo del request)
    resumen_rows = (
        base.filter(Alerta.activa == True)  # noqa: E712
        .with_entities(Alerta.tipo, func.count(Alerta.id))
        .group_by(Alerta.tipo)
        .all()
    )
    resumen_dict = {row[0].value: row[1] for row in resumen_rows}
    resumen = ResumenAlertas(
        stock_bajo=resumen_dict.get("stock_bajo", 0),
        proximo_vencimiento=resumen_dict.get("proximo_vencimiento", 0),
        vencido=resumen_dict.get("vencido", 0),
    )

    # Filtros de la petición
    query = base.outerjoin(Lote, Alerta.lote_id == Lote.id).filter(Alerta.activa == activa)
    if tipo is not None:
        query = query.filter(Alerta.tipo == tipo)
    if tipo_producto is not None:
        query = query.filter(Producto.tipo == tipo_producto)

    total = query.count()
    del_producto = aliased(Lote)
    stock_disponible = (
        select(func.coalesce(func.sum(del_producto.stock), 0))
        .where(
            del_producto.producto_id == Producto.id, del_producto.fecha_vencimiento > hoy
        )
        .correlate(Producto)
        .scalar_subquery()
    )
    columnas = {**_ORDEN, "stockDisponible": stock_disponible}
    alertas = (
        ordenar(query, columnas, orden, Alerta.creada_en.desc(), Alerta.id)
        .offset((pagina - 1) * _POR_PAGINA)
        .limit(_POR_PAGINA)
        .all()
    )

    return AlertaListResponse(
        items=[_to_alerta_out(db, a, hoy) for a in alertas],
        total=total,
        pagina=pagina,
        por_pagina=_POR_PAGINA,
        resumen=resumen,
    )


# ---------------------------------------------------------------------------
# PATCH /alertas/{id}/revisada
# ---------------------------------------------------------------------------


def marcar_revisada(db: Session, alerta_id: int, usuario: Usuario) -> AlertaOut:
    hoy = fecha_hoy()
    alerta = db.query(Alerta).filter(Alerta.id == alerta_id).first()
    if alerta is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No existe la alerta indicada.", 404)

    producto = db.query(Producto).filter(Producto.id == alerta.producto_id).first()
    _verificar_tipo_para_alerta(db, usuario, producto)

    alerta.revisada_por = usuario.id
    alerta.revisada_en = ahora()
    db.flush()

    return _to_alerta_out(db, alerta, hoy)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------


def _verificar_tipo_para_alerta(
    db: Session, usuario: Usuario, producto: Producto
) -> None:
    if usuario.rol == RolUsuario.jefatura:
        return
    tipo_esperado = {
        RolUsuario.tens: TipoProducto.insumo,
        RolUsuario.tm: TipoProducto.reactivo,
    }.get(usuario.rol)
    if tipo_esperado is None or producto.tipo != tipo_esperado:
        registrar_rechazo(db, usuario, "marcar alerta revisada", "TIPO_NO_PERMITIDO")
        rol_correcto = "TENS" if producto.tipo == TipoProducto.insumo else "TM"
        raise ErrorNegocio(
            "TIPO_NO_PERMITIDO",
            f"Solo los {rol_correcto} y la jefatura pueden marcar esta alerta.",
            403,
        )


def _to_alerta_out(db: Session, alerta: Alerta, hoy: date) -> AlertaOut:
    producto = db.query(Producto).filter(Producto.id == alerta.producto_id).first()
    lote = (
        db.query(Lote).filter(Lote.id == alerta.lote_id).first()
        if alerta.lote_id
        else None
    )
    revisada_por = (
        db.query(Usuario).filter(Usuario.id == alerta.revisada_por).first()
        if alerta.revisada_por
        else None
    )

    dias_restantes = (lote.fecha_vencimiento - hoy).days if lote else None

    return AlertaOut(
        id=alerta.id,
        tipo=alerta.tipo.value,
        producto=ProductoResumenAlerta(
            id=producto.id,
            nombre=producto.nombre,
            tipo=producto.tipo.value,
        ),
        lote=LoteResumenAlerta(
            id=lote.id,
            codigo_lote=lote.codigo_lote,
            fecha_vencimiento=lote.fecha_vencimiento,
            stock=lote.stock,
        )
        if lote
        else None,
        stock_disponible=stock_disponible_producto(db, producto.id),
        stock_minimo=producto.stock_minimo,
        dias_restantes=dias_restantes,
        activa=alerta.activa,
        creada_en=alerta.creada_en,
        revisada_por=UsuarioResumenAlerta(
            id=revisada_por.id,
            nombre_completo=revisada_por.nombre_completo,
        )
        if revisada_por
        else None,
        revisada_en=alerta.revisada_en,
        cerrada_en=alerta.cerrada_en,
    )

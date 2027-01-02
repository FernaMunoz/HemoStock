from datetime import time

from sqlalchemy.orm import Session

from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.configuracion.configuracion_schema import (
    ConfiguracionOut,
    ConfiguracionUpdate,
    ProductoPendienteOut,
    UsuarioResumenConfig,
)
from app.modules.producto.producto_model import Producto
from app.modules.registro_actividad.registro_actividad_service import registrar
from app.modules.usuario.usuario_model import Usuario
from app.reloj import ahora


def _to_config_out(db: Session, config: Configuracion) -> ConfiguracionOut:
    actualizado_por = None
    if config.actualizado_por is not None:
        u = db.query(Usuario).filter(Usuario.id == config.actualizado_por).first()
        if u:
            actualizado_por = UsuarioResumenConfig(
                id=u.id, nombre_completo=u.nombre_completo
            )

    pendientes = (
        db.query(Producto)
        .filter(Producto.activo == True, Producto.stock_minimo == None)  # noqa: E711 E712
        .order_by(Producto.nombre)
        .all()
    )

    return ConfiguracionOut(
        plazo_aviso_dias=config.plazo_aviso_dias,
        hora_revision=config.hora_revision.strftime("%H:%M"),
        actualizado_por=actualizado_por,
        actualizado_en=config.actualizado_en,
        productos_pendientes=[
            ProductoPendienteOut(
                id=p.id,
                codigo_barras=p.codigo_barras,
                nombre=p.nombre,
                tipo=p.tipo.value,
            )
            for p in pendientes
        ],
    )


def _obtener_o_crear(db: Session) -> Configuracion:
    config = db.query(Configuracion).filter(Configuracion.id == 1).first()
    if config is None:
        config = Configuracion(id=1, plazo_aviso_dias=30, hora_revision=time(7, 0))
        db.add(config)
        db.flush()
    return config


def get_configuracion(db: Session) -> ConfiguracionOut:
    config = _obtener_o_crear(db)
    return _to_config_out(db, config)


def actualizar_configuracion(
    db: Session, datos: ConfiguracionUpdate, usuario: Usuario
) -> ConfiguracionOut:
    config = _obtener_o_crear(db)

    if datos.plazo_aviso_dias is not None:
        config.plazo_aviso_dias = datos.plazo_aviso_dias

    if datos.hora_revision is not None:
        partes = datos.hora_revision.split(":")
        config.hora_revision = time(int(partes[0]), int(partes[1]))

    config.actualizado_por = usuario.id
    config.actualizado_en = ahora()
    registrar(
        db,
        "configuracion_actualizada",
        datos.model_dump(mode="json", exclude_none=True),
        usuario.id,
    )
    db.flush()

    # Recalcular todas las alertas con el nuevo plazo
    from app.modules.alerta.alerta_service import _recalcular_para_producto

    productos = db.query(Producto).filter(Producto.activo == True).all()  # noqa: E712
    for producto in productos:
        _recalcular_para_producto(db, producto, config.plazo_aviso_dias)

    return _to_config_out(db, config)

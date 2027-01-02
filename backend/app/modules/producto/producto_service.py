import logging

from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.auth.auth_service import obtener_config
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.lote.lote_model import Lote
from app.modules.lote.lote_schema import EstadoLote, LoteOut
from app.modules.producto.producto_model import Producto, TipoProducto
from app.modules.producto.producto_schema import (
    EstadoProducto,
    LotesProductoResponse,
    ProductoCreate,
    ProductoOut,
    ProductoUpdate,
)
from app.modules.registro_actividad.registro_actividad_service import (
    registrar,
    registrar_rechazo,
)
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.reloj import ahora, fecha_hoy

logger = logging.getLogger(__name__)


def _tipo_para_rol(rol: RolUsuario) -> TipoProducto:
    return TipoProducto.insumo if rol == RolUsuario.tens else TipoProducto.reactivo


def calcular_estados(
    stock_minimo: int | None, lotes_con_stock: list[Lote], plazo_aviso_dias: int
) -> list[EstadoProducto]:
    """Todas las condiciones que cumple el producto, de la más a la menos urgente (RF-08)."""
    hoy = fecha_hoy()
    dias = [(lote.fecha_vencimiento - hoy).days for lote in lotes_con_stock]
    disponible = sum(
        lote.stock for lote in lotes_con_stock if lote.fecha_vencimiento > hoy
    )
    estados: list[EstadoProducto] = []
    if any(d <= 0 for d in dias):
        estados.append("vencido")
    if any(0 < d <= plazo_aviso_dias for d in dias):
        estados.append("por_vencer")
    if stock_minimo is not None and disponible <= stock_minimo:
        estados.append("stock_bajo")
    return estados or ["disponible"]


def _to_producto_out(db: Session, producto: Producto, config: Configuracion) -> ProductoOut:
    hoy = fecha_hoy()
    lotes_con_stock = (
        db.query(Lote).filter(Lote.producto_id == producto.id, Lote.stock > 0).all()
    )
    stock_disp = sum(
        l.stock for l in lotes_con_stock if l.fecha_vencimiento > hoy
    )
    estados = calcular_estados(
        producto.stock_minimo, lotes_con_stock, config.plazo_aviso_dias
    )
    return ProductoOut(
        id=producto.id,
        codigo_barras=producto.codigo_barras,
        nombre=producto.nombre,
        tipo=producto.tipo,
        unidad_medida=producto.unidad_medida,
        stock_minimo=producto.stock_minimo,
        stock_disponible=stock_disp,
        estado=estados[0],
        estados=estados,
        activo=producto.activo,
    )


def buscar_por_codigo(db: Session, codigo_barras: str) -> ProductoOut:
    producto = db.query(Producto).filter(Producto.codigo_barras == codigo_barras).first()
    if producto is None:
        raise ErrorNegocio(
            "PRODUCTO_NO_ENCONTRADO",
            "No se encontró un producto con ese código de barras.",
            404,
        )
    if not producto.activo:
        raise ErrorNegocio("PRODUCTO_INACTIVO", "El producto está desactivado.", 409)
    config = obtener_config(db)
    return _to_producto_out(db, producto, config)


def crear_producto(db: Session, datos: ProductoCreate, usuario: Usuario) -> ProductoOut:
    existente = (
        db.query(Producto).filter(Producto.codigo_barras == datos.codigo_barras).first()
    )
    if existente is not None:
        config = obtener_config(db)
        raise ErrorNegocio(
            "CODIGO_DUPLICADO",
            f"Ya existe un producto con el código {datos.codigo_barras}.",
            409,
            detalle={"producto": _to_producto_out(db, existente, config).model_dump(by_alias=True)},
        )

    tipo = _tipo_para_rol(usuario.rol)
    producto = Producto(
        codigo_barras=datos.codigo_barras,
        nombre=datos.nombre,
        tipo=tipo,
        unidad_medida=datos.unidad_medida,
        stock_minimo=None,
        activo=True,
        creado_por=usuario.id,
        creado_en=ahora(),
    )
    db.add(producto)
    db.flush()
    registrar(
        db,
        "producto_creado",
        {"producto_id": producto.id, "codigo_barras": producto.codigo_barras},
        usuario.id,
    )
    config = obtener_config(db)
    return _to_producto_out(db, producto, config)


def actualizar_producto(
    db: Session, producto_id: int, datos: ProductoUpdate, usuario: Usuario
) -> ProductoOut:
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if producto is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No se encontró el producto.", 404)

    tipo_usuario = _tipo_para_rol(usuario.rol)
    if producto.tipo != tipo_usuario:
        rol_correcto = "TENS" if producto.tipo == TipoProducto.insumo else "TM"
        registrar_rechazo(db, usuario, "editar producto", "TIPO_NO_PERMITIDO")
        raise ErrorNegocio(
            "TIPO_NO_PERMITIDO",
            f"Solo los {rol_correcto} pueden modificar este producto.",
            403,
        )

    if datos.activo is False:
        # Cuenta también los lotes vencidos: primero hay que darlos de baja
        con_stock = (
            db.query(Lote).filter(Lote.producto_id == producto.id, Lote.stock > 0).first()
        )
        if con_stock is not None:
            raise ErrorNegocio(
                "PRODUCTO_CON_STOCK",
                "El producto tiene stock. Registre primero la salida o la baja de lo que queda.",
                409,
            )

    if datos.nombre is not None:
        producto.nombre = datos.nombre
    if datos.unidad_medida is not None:
        producto.unidad_medida = datos.unidad_medida
    if datos.activo is not None:
        producto.activo = datos.activo

    producto.actualizado_por = usuario.id
    producto.actualizado_en = ahora()
    registrar(
        db,
        "producto_actualizado",
        {
            "producto_id": producto.id,
            "cambios": datos.model_dump(mode="json", exclude_none=True),
        },
        usuario.id,
    )
    db.flush()
    config = obtener_config(db)
    return _to_producto_out(db, producto, config)


def actualizar_stock_minimo(
    db: Session, producto_id: int, stock_minimo: int, usuario: Usuario
) -> ProductoOut:
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if producto is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No se encontró el producto.", 404)
    registrar(
        db,
        "stock_minimo_actualizado",
        {
            "producto_id": producto.id,
            "anterior": producto.stock_minimo,
            "nuevo": stock_minimo,
        },
        usuario.id,
    )
    producto.stock_minimo = stock_minimo
    producto.actualizado_por = usuario.id
    producto.actualizado_en = ahora()
    db.flush()
    config = obtener_config(db)
    return _to_producto_out(db, producto, config)


def get_lotes_producto(
    db: Session, producto_id: int, incluir_vencidos: bool
) -> LotesProductoResponse:
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if producto is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No se encontró el producto.", 404)

    config = obtener_config(db)
    hoy = fecha_hoy()

    query = db.query(Lote).filter(Lote.producto_id == producto_id, Lote.stock > 0)
    if not incluir_vencidos:
        query = query.filter(Lote.fecha_vencimiento > hoy)
    lotes = query.order_by(Lote.fecha_vencimiento, Lote.id).all()

    primer_no_vencido_id = next(
        (l.id for l in lotes if l.fecha_vencimiento > hoy), None
    )

    lotes_out: list[LoteOut] = []
    for lote in lotes:
        dias = (lote.fecha_vencimiento - hoy).days
        if dias <= 0:
            estado_lote: EstadoLote = "vencido"
        elif dias <= config.plazo_aviso_dias:
            estado_lote = "por_vencer"
        else:
            estado_lote = "disponible"

        lotes_out.append(
            LoteOut(
                id=lote.id,
                codigo_lote=lote.codigo_lote,
                fecha_vencimiento=lote.fecha_vencimiento,
                stock=lote.stock,
                dias_restantes=dias,
                estado=estado_lote,
                sugerido=lote.id == primer_no_vencido_id,
            )
        )

    return LotesProductoResponse(
        producto=_to_producto_out(db, producto, config),
        lotes=lotes_out,
    )

"""
Pruebas de la Fase 1: conexión, invariante de stock y seed idempotente.
"""
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, text

from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.security import hashear_contrasena, verificar_contrasena

ZONA = ZoneInfo("America/Santiago")


def _ahora() -> datetime:
    return datetime.now(ZONA)


# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------


def test_conexion_db(db):
    resultado = db.execute(text("SELECT 1")).scalar()
    assert resultado == 1


# ---------------------------------------------------------------------------
# Contraseña con argon2 (IND-01)
# ---------------------------------------------------------------------------


def test_hash_contrasena_no_es_texto_plano():
    h = hashear_contrasena("hemostock123")
    assert h != "hemostock123"
    assert h.startswith("$argon2")


def test_verificar_contrasena_correcta():
    h = hashear_contrasena("hemostock123")
    assert verificar_contrasena(h, "hemostock123") is True


def test_verificar_contrasena_incorrecta():
    h = hashear_contrasena("hemostock123")
    assert verificar_contrasena(h, "clave-equivocada") is False


# ---------------------------------------------------------------------------
# Invariante de stock: lote.stock == SUM(movimiento.variacion_stock) (IND-01)
# ---------------------------------------------------------------------------


def test_invariante_stock_lote_vacio(db):
    """Un lote recién creado con stock 0 y sin movimientos cumple la invariante."""
    usuario = Usuario(
        nombre_completo="Test Invariante",
        nombre_usuario="inv_test_user",
        hash_contrasena=hashear_contrasena("test"),
        rol=RolUsuario.tens,
        creado_en=_ahora(),
    )
    db.add(usuario)
    db.flush()

    producto = Producto(
        codigo_barras="TEST-INV-001",
        nombre="Producto Test Invariante",
        tipo=TipoProducto.insumo,
        unidad_medida=UnidadMedida.unidad,
        activo=True,
        creado_por=usuario.id,
        creado_en=_ahora(),
    )
    db.add(producto)
    db.flush()

    lote = Lote(
        producto_id=producto.id,
        codigo_lote="LINV-001",
        fecha_vencimiento=date(2027, 12, 31),
        stock=0,
    )
    db.add(lote)
    db.flush()

    suma = (
        db.query(func.coalesce(func.sum(Movimiento.variacion_stock), 0))
        .filter(Movimiento.lote_id == lote.id)
        .scalar()
    )
    assert lote.stock == suma


def test_invariante_stock_con_movimientos(db):
    """Entrada + uso → invariante se cumple en ambos pasos."""
    usuario = Usuario(
        nombre_completo="Test Inv2",
        nombre_usuario="inv_test_user2",
        hash_contrasena=hashear_contrasena("test"),
        rol=RolUsuario.tm,
        creado_en=_ahora(),
    )
    db.add(usuario)
    db.flush()

    producto = Producto(
        codigo_barras="TEST-INV-002",
        nombre="Reactivo Test Invariante",
        tipo=TipoProducto.reactivo,
        unidad_medida=UnidadMedida.frasco,
        activo=True,
        creado_por=usuario.id,
        creado_en=_ahora(),
    )
    db.add(producto)
    db.flush()

    lote = Lote(
        producto_id=producto.id,
        codigo_lote="LINV-002",
        fecha_vencimiento=date(2027, 12, 31),
        stock=0,
    )
    db.add(lote)
    db.flush()

    # Entrada: +20
    db.add(
        Movimiento(
            tipo=TipoMovimiento.entrada,
            lote_id=lote.id,
            cantidad=20,
            variacion_stock=20,
            usuario_id=usuario.id,
            fecha_hora=_ahora(),
            documento_respaldo="FAC-TEST",
            id_cliente=uuid.uuid4(),
        )
    )
    lote.stock += 20
    db.flush()

    suma = (
        db.query(func.coalesce(func.sum(Movimiento.variacion_stock), 0))
        .filter(Movimiento.lote_id == lote.id)
        .scalar()
    )
    assert lote.stock == suma == 20

    # Uso: -8
    db.add(
        Movimiento(
            tipo=TipoMovimiento.uso,
            lote_id=lote.id,
            cantidad=8,
            variacion_stock=-8,
            usuario_id=usuario.id,
            fecha_hora=_ahora(),
            id_cliente=uuid.uuid4(),
        )
    )
    lote.stock -= 8
    db.flush()

    suma = (
        db.query(func.coalesce(func.sum(Movimiento.variacion_stock), 0))
        .filter(Movimiento.lote_id == lote.id)
        .scalar()
    )
    assert lote.stock == suma == 12


# ---------------------------------------------------------------------------
# Idempotencia del seed
# ---------------------------------------------------------------------------


def test_seed_idempotente_y_con_todos_los_estados(db):
    from app.modules.alerta.alerta_model import Alerta
    from app.modules.producto.producto_service import calcular_estados
    from app.seed import cargar

    def contar():
        return [db.query(m).count() for m in (Usuario, Producto, Lote, Movimiento, Alerta)]

    cargar(db)
    primera = contar()
    cargar(db)
    assert contar() == primera

    estados = {TipoProducto.insumo: set(), TipoProducto.reactivo: set()}
    for producto in db.query(Producto).filter(Producto.activo.is_(True)):
        lotes = db.query(Lote).filter(Lote.producto_id == producto.id, Lote.stock > 0).all()
        estados[producto.tipo].add(tuple(calcular_estados(producto.stock_minimo, lotes, 30)))
    for tipo, vistos in estados.items():
        unicos = {e for combinacion in vistos for e in combinacion}
        assert unicos == {"disponible", "stock_bajo", "por_vencer", "vencido"}, tipo
        assert ("por_vencer", "stock_bajo") in vistos, tipo

    assert {t for (t,) in db.query(Movimiento.tipo).distinct()} == set(TipoMovimiento)
    for lote in db.query(Lote):
        suma = (
            db.query(func.sum(Movimiento.variacion_stock))
            .filter(Movimiento.lote_id == lote.id)
            .scalar()
        )
        assert lote.stock == suma, lote.codigo_lote

    # Cada movimiento lo registró el rol que corresponde al tipo de producto
    roles = (
        db.query(Producto.tipo, Usuario.rol)
        .select_from(Movimiento)
        .join(Lote, Lote.id == Movimiento.lote_id)
        .join(Producto, Producto.id == Lote.producto_id)
        .join(Usuario, Usuario.id == Movimiento.usuario_id)
        .distinct()
    )
    assert {tuple(r) for r in roles} == {
        (TipoProducto.insumo, RolUsuario.tens),
        (TipoProducto.reactivo, RolUsuario.tm),
    }

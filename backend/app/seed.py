"""
Datos de prueba para HemoStock.
Idempotente: se puede ejecutar varias veces sin duplicar datos.
Ejecutar desde backend/ con:  python -m app.seed
"""
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.modules.alerta.alerta_service import _recalcular_para_producto
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.security import hashear_contrasena

ZONA = ZoneInfo("America/Santiago")


def _ahora() -> datetime:
    return datetime.now(ZONA)


def _hace(meses: int) -> datetime:
    hoy = _ahora()
    return hoy.replace(month=((hoy.month - 1 - meses) % 12) + 1) - timedelta(
        days=(meses * 30) % 365
    )


def _fecha_hace(dias: int) -> date:
    return date.today() - timedelta(days=dias)


def _fecha_en(dias: int) -> date:
    return date.today() + timedelta(days=dias)


# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------


def _seed_configuracion(db: Session) -> None:
    if db.query(Configuracion).first():
        return
    db.add(
        Configuracion(
            id=1,
            plazo_aviso_dias=30,
            hora_revision=time(7, 0),
        )
    )
    print("  Configuración creada.")


# ---------------------------------------------------------------------------
# Usuarios
# ---------------------------------------------------------------------------


def _seed_usuarios(db: Session) -> dict[str, Usuario]:
    nombres = ["jefatura1", "tens1", "tm1"]
    existentes = {
        u.nombre_usuario: u
        for u in db.query(Usuario).filter(Usuario.nombre_usuario.in_(nombres)).all()
    }
    if len(existentes) == 3:
        return existentes

    datos = [
        ("jefatura1", "Usuario Jefatura de Prueba", RolUsuario.jefatura, "TARJ-0001"),
        ("tens1", "Usuario TENS de Prueba", RolUsuario.tens, "TARJ-0002"),
        ("tm1", "Usuario TM de Prueba", RolUsuario.tm, "TARJ-0003"),
    ]
    for nombre_usuario, nombre_completo, rol, tarjeta in datos:
        if nombre_usuario not in existentes:
            u = Usuario(
                nombre_completo=nombre_completo,
                nombre_usuario=nombre_usuario,
                hash_contrasena=hashear_contrasena("hemostock123"),
                id_tarjeta=tarjeta,
                rol=rol,
                activo=True,
                intentos_fallidos=0,
                creado_en=_ahora(),
            )
            db.add(u)
            existentes[nombre_usuario] = u

    db.flush()
    print("  Usuarios creados.")
    return existentes


# ---------------------------------------------------------------------------
# Productos e insumos
# ---------------------------------------------------------------------------

_INSUMOS = [
    ("INS-001", "Guantes de nitrilo M", UnidadMedida.caja, 20),
    ("INS-002", "Guantes de nitrilo L", UnidadMedida.caja, 10),
    ("INS-003", 'Agujas 21G x 1.5"', UnidadMedida.caja, 30),
    ("INS-004", "Tubos EDTA 4ml", UnidadMedida.caja, 10),
    ("INS-005", "Tubos citrato 3.2%", UnidadMedida.caja, 15),
    ("INS-006", "Jeringas 5ml", UnidadMedida.caja, 20),
    ("INS-007", "Alcohol isopropílico 70%", UnidadMedida.frasco, 5),
    ("INS-008", "Gasas estériles 10x10", UnidadMedida.caja, 50),
    ("INS-009", "Torniquetes", UnidadMedida.unidad, 10),
    ("INS-010", "Bolsas colectoras 450ml", UnidadMedida.unidad, None),  # sin stock_minimo
    ("INS-011", "Parches adhesivos", UnidadMedida.caja, 5),  # agotado
    ("INS-012", "Lancetas modelo antiguo", UnidadMedida.caja, 5),  # desactivado
]

_REACTIVOS = [
    ("REA-001", "Reactivo anti-A", UnidadMedida.frasco, 5),
    ("REA-002", "Reactivo anti-B", UnidadMedida.frasco, 5),
    ("REA-003", "Reactivo anti-D", UnidadMedida.frasco, 10),
    ("REA-004", "Suero de Coombs", UnidadMedida.frasco, 10),
    ("REA-005", "Tarjetas de gel ID-Card", UnidadMedida.kit, 10),
    ("REA-006", "Tarjetas de gel Liss/Coombs", UnidadMedida.kit, 10),
    ("REA-007", "Pool de hematíes O+", UnidadMedida.bolsa, 3),
    ("REA-008", "Suero anti-IgG", UnidadMedida.frasco, 5),
    ("REA-009", "Suero albumina bovina 22%", UnidadMedida.frasco, 4),
    ("REA-010", "Bromelina", UnidadMedida.frasco, 5),
    ("REA-011", "Solución LISS", UnidadMedida.frasco, 4),  # agotado
    ("REA-012", "Control de grupo modelo antiguo", UnidadMedida.kit, 2),  # desactivado
]

_INACTIVOS = {"INS-012", "REA-012"}


def _seed_productos(
    db: Session, usuarios: dict[str, Usuario]
) -> dict[str, Producto]:
    codigos = [r[0] for r in _INSUMOS] + [r[0] for r in _REACTIVOS]
    existentes = {
        p.codigo_barras: p
        for p in db.query(Producto).filter(Producto.codigo_barras.in_(codigos)).all()
    }
    if len(existentes) == len(codigos):
        return existentes

    tens = usuarios["tens1"]
    tm = usuarios["tm1"]

    for codigo, nombre, unidad, stock_min in _INSUMOS:
        if codigo not in existentes:
            p = Producto(
                codigo_barras=codigo,
                nombre=nombre,
                tipo=TipoProducto.insumo,
                unidad_medida=unidad,
                stock_minimo=stock_min,
                activo=codigo not in _INACTIVOS,
                creado_por=tens.id,
                creado_en=_ahora(),
            )
            db.add(p)
            existentes[codigo] = p

    for codigo, nombre, unidad, stock_min in _REACTIVOS:
        if codigo not in existentes:
            p = Producto(
                codigo_barras=codigo,
                nombre=nombre,
                tipo=TipoProducto.reactivo,
                unidad_medida=unidad,
                stock_minimo=stock_min,
                activo=codigo not in _INACTIVOS,
                creado_por=tm.id,
                creado_en=_ahora(),
            )
            db.add(p)
            existentes[codigo] = p

    db.flush()
    print("  Productos creados.")
    return existentes


# ---------------------------------------------------------------------------
# Lotes
# ---------------------------------------------------------------------------

# (codigo_producto, codigo_lote, fecha_vencimiento, stock_final, movimientos)
# movimientos: lista de (dias_atras, tipo, cantidad, doc_o_motivo)
# Un ajuste corrige el movimiento anterior de la lista y su cantidad es la corregida.
_LOTES_DATA = [
    # Insumos
    # INS-001 Guantes M: histórico con entradas y usos → estado disponible
    (
        "INS-001", "LINS001-01", date(2027, 6, 30), 50,
        [
            (180, TipoMovimiento.entrada, 70, "FAC-1001"),
            (120, TipoMovimiento.uso, 10, None),
            (60, TipoMovimiento.uso, 10, None),
        ],
    ),
    # INS-002 Guantes L: stock_bajo (stock=5 < min=10)
    ("INS-002", "LINS002-01", date(2027, 6, 30), 5, [(180, TipoMovimiento.entrada, 5, "FAC-1002")]),
    # INS-003 Agujas: histórico → disponible
    (
        "INS-003", "LINS003-01", date(2027, 12, 31), 100,
        [
            (180, TipoMovimiento.entrada, 150, "FAC-1003"),
            (120, TipoMovimiento.uso, 30, None),
            (60, TipoMovimiento.uso, 20, None),
        ],
    ),
    # INS-004 Tubos EDTA: disponible
    ("INS-004", "LINS004-01", date(2027, 9, 30), 30, [(180, TipoMovimiento.entrada, 30, "FAC-1004")]),
    # INS-005 Tubos citrato: stock_bajo (stock=8 < min=15)
    ("INS-005", "LINS005-01", date(2027, 9, 30), 8, [(180, TipoMovimiento.entrada, 8, "FAC-1005")]),
    # INS-006 Jeringas: disponible
    ("INS-006", "LINS006-01", date(2027, 12, 31), 60, [(180, TipoMovimiento.entrada, 60, "FAC-1006")]),
    # INS-007 Alcohol: por_vencer (vence en 15 días)
    ("INS-007", "LINS007-01", _fecha_en(15), 10, [(180, TipoMovimiento.entrada, 10, "FAC-1007")]),
    # INS-008 Gasas: disponible
    ("INS-008", "LINS008-01", date(2027, 12, 31), 200, [(180, TipoMovimiento.entrada, 200, "FAC-1008")]),
    # INS-009 Torniquetes: disponible
    ("INS-009", "LINS009-01", date(2027, 12, 31), 15, [(180, TipoMovimiento.entrada, 15, "FAC-1009")]),
    # INS-010 Bolsas: sin stock_minimo, disponible
    ("INS-010", "LINS010-01", date(2027, 12, 31), 25, [(180, TipoMovimiento.entrada, 25, "FAC-1010")]),
    # Reactivos
    # REA-001 anti-A: histórico → disponible
    (
        "REA-001", "LREA001-01", date(2027, 6, 30), 20,
        [
            (180, TipoMovimiento.entrada, 30, "FAC-2001"),
            (120, TipoMovimiento.uso, 10, None),
        ],
    ),
    # REA-002 anti-B: disponible
    ("REA-002", "LREA002-01", date(2027, 6, 30), 15, [(180, TipoMovimiento.entrada, 15, "FAC-2002")]),
    # REA-003 anti-D: histórico → disponible
    (
        "REA-003", "LREA003-01", date(2027, 6, 30), 30,
        [
            (180, TipoMovimiento.entrada, 50, "FAC-2003"),
            (120, TipoMovimiento.uso, 10, None),
            (60, TipoMovimiento.uso, 10, None),
        ],
    ),
    # REA-004 Suero Coombs: stock_bajo (stock=3 < min=10)
    ("REA-004", "LREA004-01", date(2027, 9, 30), 3, [(180, TipoMovimiento.entrada, 3, "FAC-2004")]),
    # REA-005 Tarjetas gel ID-Card: histórico → disponible
    (
        "REA-005", "LREA005-01", date(2027, 9, 30), 25,
        [
            (180, TipoMovimiento.entrada, 40, "FAC-2005"),
            (120, TipoMovimiento.uso, 10, None),
            (60, TipoMovimiento.uso, 5, None),
        ],
    ),
    # REA-006 Tarjetas Liss/Coombs: vencido (vence hace 30 días, aún tiene stock)
    ("REA-006", "LREA006-01", _fecha_hace(30), 5, [(180, TipoMovimiento.entrada, 5, "FAC-2006")]),
    # REA-007 Pool hematíes O+: por_vencer (vence en 10 días)
    ("REA-007", "LREA007-01", _fecha_en(10), 5, [(180, TipoMovimiento.entrada, 5, "FAC-2007")]),
    # REA-008 Suero anti-IgG: disponible
    ("REA-008", "LREA008-01", date(2027, 9, 30), 12, [(180, TipoMovimiento.entrada, 12, "FAC-2008")]),
    # REA-009 Albumina: disponible
    ("REA-009", "LREA009-01", date(2027, 12, 31), 6, [(180, TipoMovimiento.entrada, 6, "FAC-2009")]),
    # REA-010 Bromelina: stock_bajo (stock=2 < min=5)
    ("REA-010", "LREA010-01", date(2027, 12, 31), 2, [(180, TipoMovimiento.entrada, 2, "FAC-2010")]),
    # -----------------------------------------------------------------------
    # Segundos lotes: productos con varios lotes y estados combinados.
    # Los vencimientos son relativos al día en que se cargan los datos.
    # -----------------------------------------------------------------------
    # INS-001: un lote disponible y otro por vencer, que debe usarse primero
    (
        "INS-001", "LINS001-02", _fecha_en(20), 15,
        [(90, TipoMovimiento.entrada, 20, "FAC-1101"), (30, TipoMovimiento.uso, 5, None)],
    ),
    # INS-003: un lote disponible y otro vencido, con una parte ya dada de baja
    (
        "INS-003", "LINS003-02", _fecha_hace(5), 10,
        [(150, TipoMovimiento.entrada, 14, "FAC-1103"), (2, TipoMovimiento.baja, 4, "vencido")],
    ),
    # INS-004: lote agotado (stock 0)
    (
        "INS-004", "LINS004-02", _fecha_en(100), 0,
        [(150, TipoMovimiento.entrada, 20, "FAC-1104"), (45, TipoMovimiento.uso, 20, None)],
    ),
    # INS-005: stock bajo y por vencer a la vez
    ("INS-005", "LINS005-02", _fecha_en(7), 4, [(60, TipoMovimiento.entrada, 4, "FAC-1105")]),
    # INS-006: lote con una baja por daño
    (
        "INS-006", "LINS006-02", _fecha_en(200), 12,
        [(75, TipoMovimiento.entrada, 15, "FAC-1106"), (20, TipoMovimiento.baja, 3, "danado")],
    ),
    # INS-008: entrada mal digitada (100) y corregida a 10 con un ajuste
    (
        "INS-008", "LINS008-02", _fecha_en(300), 10,
        [
            (15, TipoMovimiento.entrada, 100, "FAC-1108"),
            (14, TipoMovimiento.ajuste, 10, "Se escribió un cero de más en la cantidad"),
        ],
    ),
    # INS-011: agotado, sin stock en ningún lote
    (
        "INS-011", "LINS011-01", _fecha_en(150), 0,
        [(120, TipoMovimiento.entrada, 12, "FAC-1111"), (10, TipoMovimiento.uso, 12, None)],
    ),
    # INS-012: producto desactivado, con historial
    (
        "INS-012", "LINS012-01", _fecha_en(90), 0,
        [(170, TipoMovimiento.entrada, 8, "FAC-1112"), (100, TipoMovimiento.uso, 8, None)],
    ),
    # REA-001: un lote disponible y otro que vence mañana
    (
        "REA-001", "LREA001-02", _fecha_en(1), 4,
        [(90, TipoMovimiento.entrada, 10, "FAC-2101"), (25, TipoMovimiento.uso, 6, None)],
    ),
    # REA-002: un lote disponible y otro vencido
    ("REA-002", "LREA002-02", _fecha_hace(12), 3, [(140, TipoMovimiento.entrada, 3, "FAC-2102")]),
    # REA-004: stock bajo y por vencer a la vez
    ("REA-004", "LREA004-02", _fecha_en(25), 5, [(50, TipoMovimiento.entrada, 5, "FAC-2104")]),
    # REA-005: entrada mal digitada y corregida con un ajuste
    (
        "REA-005", "LREA005-02", _fecha_en(240), 8,
        [
            (20, TipoMovimiento.entrada, 18, "FAC-2105"),
            (19, TipoMovimiento.ajuste, 8, "La guía de despacho indica 8 kits, no 18"),
        ],
    ),
    # REA-008: lote con una baja por daño
    (
        "REA-008", "LREA008-02", _fecha_en(180), 6,
        [(70, TipoMovimiento.entrada, 8, "FAC-2108"), (12, TipoMovimiento.baja, 2, "danado")],
    ),
    # REA-011: agotado, sin stock en ningún lote
    (
        "REA-011", "LREA011-01", _fecha_en(120), 0,
        [(110, TipoMovimiento.entrada, 6, "FAC-2111"), (8, TipoMovimiento.uso, 6, None)],
    ),
    # REA-012: producto desactivado, con historial
    (
        "REA-012", "LREA012-01", _fecha_en(60), 0,
        [(160, TipoMovimiento.entrada, 3, "FAC-2112"), (95, TipoMovimiento.uso, 3, None)],
    ),
]


def _seed_lotes_y_movimientos(
    db: Session,
    productos: dict[str, Producto],
    usuarios: dict[str, Usuario],
) -> None:
    codigos_lote = [r[1] for r in _LOTES_DATA]
    existentes = {
        f"{lote.producto_id}:{lote.codigo_lote}"
        for lote in db.query(Lote).filter(Lote.codigo_lote.in_(codigos_lote)).all()
    }

    tens = usuarios["tens1"]
    tm = usuarios["tm1"]

    for cod_prod, cod_lote, fecha_venc, stock_final, movs in _LOTES_DATA:
        prod = productos[cod_prod]
        clave = f"{prod.id}:{cod_lote}"
        if clave in existentes:
            continue

        lote = Lote(
            producto_id=prod.id,
            codigo_lote=cod_lote,
            fecha_vencimiento=fecha_venc,
            stock=stock_final,
        )
        db.add(lote)
        db.flush()  # necesitamos lote.id para los movimientos

        # Elegir usuario según tipo de producto
        usuario = tens if prod.tipo == TipoProducto.insumo else tm

        stock_acumulado = 0
        anterior: Movimiento | None = None
        for dias_atras, tipo, cantidad, doc_motivo in movs:
            if tipo == TipoMovimiento.entrada:
                variacion = cantidad
            elif tipo == TipoMovimiento.ajuste:
                signo = 1 if anterior.tipo == TipoMovimiento.entrada else -1
                variacion = signo * (cantidad - anterior.cantidad)
            else:
                variacion = -cantidad
            stock_acumulado += variacion

            m = Movimiento(
                tipo=tipo,
                lote_id=lote.id,
                cantidad=cantidad,
                variacion_stock=variacion,
                usuario_id=usuario.id,
                fecha_hora=_ahora() - timedelta(days=dias_atras),
                documento_respaldo=doc_motivo if tipo == TipoMovimiento.entrada else None,
                motivo=(
                    doc_motivo
                    if tipo in (TipoMovimiento.baja, TipoMovimiento.ajuste)
                    else None
                ),
                movimiento_original_id=(
                    anterior.id if tipo == TipoMovimiento.ajuste else None
                ),
                id_cliente=uuid.uuid4(),
            )
            db.add(m)
            db.flush()  # un ajuste necesita el id del movimiento que corrige
            anterior = m

        # Verificar invariante
        assert stock_acumulado == stock_final, (
            f"Invariante rota para lote {cod_lote}: "
            f"sum(variacion)={stock_acumulado} != stock={stock_final}"
        )

    print("  Lotes y movimientos creados.")


# ---------------------------------------------------------------------------
# Alertas
# ---------------------------------------------------------------------------


def _seed_alertas(db: Session) -> None:
    """Deja las alertas al día, sin esperar la revisión diaria."""
    plazo = db.query(Configuracion).filter(Configuracion.id == 1).one().plazo_aviso_dias
    for producto in db.query(Producto).all():
        _recalcular_para_producto(db, producto, plazo)
    db.flush()
    print("  Alertas actualizadas.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def cargar(db: Session) -> None:
    """Carga todos los datos en la sesión recibida, sin confirmar la transacción."""
    _seed_configuracion(db)
    usuarios = _seed_usuarios(db)
    productos = _seed_productos(db, usuarios)
    _seed_lotes_y_movimientos(db, productos, usuarios)
    _seed_alertas(db)


def seed() -> None:
    print("Iniciando seed...")
    db = SessionLocal()
    try:
        cargar(db)
        db.commit()
        print("Seed completado correctamente.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()

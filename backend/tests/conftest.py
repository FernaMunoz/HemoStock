from collections.abc import Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

# Deshabilitar el scheduler APScheduler antes de que se cree cualquier TestClient
from app.config import settings as _settings
_settings.habilitar_scheduler = False  # type: ignore[misc]
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.base import Base
from app.config import settings
from app.db import get_db
from app.main import app
from app.modules.sesion.sesion_model import Sesion  # noqa: F401
from app.modules.usuario.usuario_model import RolUsuario, Usuario

# Importar modelos para registrarlos en Base.metadata
from app.modules.alerta.alerta_model import Alerta  # noqa: F401
from app.modules.configuracion.configuracion_model import Configuracion  # noqa: F401
from app.modules.lote.lote_model import Lote  # noqa: F401
from app.modules.movimiento.movimiento_model import Movimiento  # noqa: F401
from app.modules.producto.producto_model import Producto  # noqa: F401
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad  # noqa: F401

TEST_URL = settings.test_database_url or settings.database_url.replace(
    "/hemostock", "/hemostock_test"
)

test_engine = create_engine(TEST_URL, pool_pre_ping=True)


@pytest.fixture(scope="session", autouse=True)
def crear_tablas():
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db():
    """
    Sesión de BD con patrón savepoint: los commits del servicio solo liberan
    el savepoint interno; el rollback final deshace todo al terminar el test.
    """
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db: Session):
    """TestClient con get_db sobreescrito para usar la sesión del test."""

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Fixtures de usuarios
# ---------------------------------------------------------------------------


def _crear_usuario(db: Session, nombre_usuario: str, rol: RolUsuario, tarjeta: str) -> Usuario:
    from app.reloj import ahora
    from app.security import hashear_contrasena

    u = Usuario(
        nombre_completo=f"Usuario {rol.value.upper()} de Prueba",
        nombre_usuario=nombre_usuario,
        hash_contrasena=hashear_contrasena("hemostock123"),
        id_tarjeta=tarjeta,
        rol=rol,
        activo=True,
        intentos_fallidos=0,
        creado_en=ahora(),
    )
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def usuario_tens(db: Session) -> Usuario:
    return _crear_usuario(db, "test_tens", RolUsuario.tens, "TARJ-TEST-01")


@pytest.fixture
def usuario_tm(db: Session) -> Usuario:
    return _crear_usuario(db, "test_tm", RolUsuario.tm, "TARJ-TEST-02")


@pytest.fixture
def usuario_jefatura(db: Session) -> Usuario:
    return _crear_usuario(db, "test_jefatura", RolUsuario.jefatura, "TARJ-TEST-03")


# ---------------------------------------------------------------------------
# Fixtures de clientes autenticados
# ---------------------------------------------------------------------------


def _cliente_autenticado(client: TestClient, nombre_usuario: str) -> TestClient:
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": nombre_usuario, "contrasena": "hemostock123"},
    )
    assert resp.status_code == 200, f"Login falló: {resp.text}"
    return client


def _nuevo_cliente_autenticado(db: Session, nombre_usuario: str):
    """Crea un TestClient independiente para evitar conflictos de cookie cuando
    se usan dos roles distintos en el mismo test."""
    def _override():
        yield db

    app.dependency_overrides[get_db] = _override
    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.post(
            "/api/auth/login",
            json={"nombreUsuario": nombre_usuario, "contrasena": "hemostock123"},
        )
        assert resp.status_code == 200, f"Login falló: {resp.text}"
        yield c
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def cliente_tens(db: Session, usuario_tens: Usuario):
    yield from _nuevo_cliente_autenticado(db, usuario_tens.nombre_usuario)


@pytest.fixture
def cliente_tm(db: Session, usuario_tm: Usuario):
    yield from _nuevo_cliente_autenticado(db, usuario_tm.nombre_usuario)


@pytest.fixture
def cliente_jefatura(db: Session, usuario_jefatura: Usuario):
    yield from _nuevo_cliente_autenticado(db, usuario_jefatura.nombre_usuario)


# ---------------------------------------------------------------------------
# Fixtures de productos
# ---------------------------------------------------------------------------


@pytest.fixture
def producto_insumo(db: Session, usuario_tens: Usuario):
    from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
    from app.reloj import ahora

    p = Producto(
        codigo_barras="TEST-INS-001",
        nombre="Insumo de Prueba",
        tipo=TipoProducto.insumo,
        unidad_medida=UnidadMedida.caja,
        stock_minimo=10,
        activo=True,
        creado_por=usuario_tens.id,
        creado_en=ahora(),
    )
    db.add(p)
    db.flush()
    return p


@pytest.fixture
def lote_insumo(db: Session, producto_insumo):
    from datetime import date, timedelta
    from app.modules.lote.lote_model import Lote
    lote = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LTEST-SAL-001",
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=20,
    )
    db.add(lote)
    db.flush()
    return lote


@pytest.fixture
def movimiento_entrada_insumo(db: Session, lote_insumo, usuario_tens: Usuario):
    import uuid
    from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
    from app.reloj import ahora
    m = Movimiento(
        tipo=TipoMovimiento.entrada,
        lote_id=lote_insumo.id,
        cantidad=20,
        variacion_stock=20,
        usuario_id=usuario_tens.id,
        fecha_hora=ahora(),
        documento_respaldo="FAC-TEST-001",
        id_cliente=uuid.uuid4(),
    )
    db.add(m)
    db.flush()
    return m


@pytest.fixture
def movimiento_uso_insumo(db: Session, lote_insumo, usuario_tens: Usuario):
    import uuid
    from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
    from app.reloj import ahora
    lote_insumo.stock -= 5
    m = Movimiento(
        tipo=TipoMovimiento.uso,
        lote_id=lote_insumo.id,
        cantidad=5,
        variacion_stock=-5,
        usuario_id=usuario_tens.id,
        fecha_hora=ahora(),
        id_cliente=uuid.uuid4(),
    )
    db.add(m)
    db.flush()
    return m


@pytest.fixture
def producto_reactivo(db: Session, usuario_tm: Usuario):
    from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
    from app.reloj import ahora

    p = Producto(
        codigo_barras="TEST-REA-001",
        nombre="Reactivo de Prueba",
        tipo=TipoProducto.reactivo,
        unidad_medida=UnidadMedida.frasco,
        stock_minimo=5,
        activo=True,
        creado_por=usuario_tm.id,
        creado_en=ahora(),
    )
    db.add(p)
    db.flush()
    return p


# ---------------------------------------------------------------------------
# Sesiones reales
# ---------------------------------------------------------------------------


@pytest.fixture
def bd_real() -> Generator[None, None, None]:
    """Una sesión de BD por solicitud, igual que en producción. Borra todo al final."""
    from app.modules.producto.producto_model import TipoProducto, UnidadMedida
    from app.reloj import ahora, fijar_ahora

    assert "test" in (test_engine.url.database or ""), "Solo contra la base de prueba"

    def _get_db() -> Generator[Session, None, None]:
        with Session(test_engine, autoflush=False) as sesion:
            yield sesion

    with Session(test_engine) as s:
        tens = _crear_usuario(s, "real_tens", RolUsuario.tens, "TARJ-REAL-01")
        tm = _crear_usuario(s, "real_tm", RolUsuario.tm, "TARJ-REAL-02")
        for codigo, tipo, autor in (
            ("REAL-INS", TipoProducto.insumo, tens),
            ("REAL-REA", TipoProducto.reactivo, tm),
        ):
            producto = Producto(
                codigo_barras=codigo,
                nombre=f"Producto {codigo}",
                tipo=tipo,
                unidad_medida=UnidadMedida.caja,
                activo=True,
                creado_por=autor.id,
                creado_en=ahora(),
            )
            s.add(producto)
            s.flush()
            s.add(
                Lote(
                    producto_id=producto.id,
                    codigo_lote=f"L-{codigo}",
                    fecha_vencimiento=date.today() + timedelta(days=180),
                    stock=5,
                )
            )
        s.commit()

    app.dependency_overrides[get_db] = _get_db
    yield
    app.dependency_overrides.clear()
    fijar_ahora(None)
    tablas = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with test_engine.begin() as conexion:
        conexion.execute(text(f"TRUNCATE {tablas} RESTART IDENTITY CASCADE"))

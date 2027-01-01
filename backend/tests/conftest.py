import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.base import Base
from app.config import settings

# Importar modelos para registrarlos en Base.metadata
from app.modules.alerta.alerta_model import Alerta  # noqa: F401
from app.modules.configuracion.configuracion_model import Configuracion  # noqa: F401
from app.modules.lote.lote_model import Lote  # noqa: F401
from app.modules.movimiento.movimiento_model import Movimiento  # noqa: F401
from app.modules.producto.producto_model import Producto  # noqa: F401
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad  # noqa: F401
from app.modules.sesion.sesion_model import Sesion  # noqa: F401
from app.modules.usuario.usuario_model import Usuario  # noqa: F401

TEST_URL = settings.test_database_url or settings.database_url.replace(
    "/hemostock", "/hemostock_test"
)

test_engine = create_engine(TEST_URL, pool_pre_ping=True)
TestSessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture(scope="session", autouse=True)
def crear_tablas():
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db():
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestSessionLocal(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()

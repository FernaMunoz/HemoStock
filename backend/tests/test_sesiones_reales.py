"""
Pruebas con una sesión de BD por solicitud, igual que en producción.

El fixture `client` comparte una sola sesión entre todas las solicitudes, así que
no detecta un commit olvidado ni los problemas de concurrencia. Aquí cada solicitud
abre y cierra la suya, y los datos se borran al terminar cada prueba.
"""

import uuid
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta
from threading import Barrier

import pytest
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi.testclient import TestClient
from sqlalchemy import func, text
from sqlalchemy.orm import Session, sessionmaker

from app import jobs
from app.base import Base
from app.config import settings
from app.db import get_db
from app.main import app
from app.modules.alerta.alerta_model import Alerta, TipoAlerta
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento
from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.modules.usuario.usuario_model import RolUsuario
from app.reloj import ahora, fecha_hoy, fijar_ahora
from tests.conftest import _crear_usuario, test_engine

_HILOS = 8


@pytest.fixture
def bd_real() -> Generator[None, None, None]:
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


def _login(contrasena: str = "hemostock123", usuario: str = "real_tens"):
    cliente = TestClient(app, raise_server_exceptions=False)
    resp = cliente.post(
        "/api/auth/login", json={"nombreUsuario": usuario, "contrasena": contrasena}
    )
    return cliente, resp


def _acciones() -> list[str]:
    with Session(test_engine) as s:
        return [r.accion for r in s.query(RegistroActividad).order_by(RegistroActividad.id)]


def _lote(codigo: str = "L-REAL-INS") -> Lote:
    with Session(test_engine) as s:
        return s.query(Lote).filter(Lote.codigo_lote == codigo).one()


def _en_paralelo(url: str, cuerpos: list[dict]) -> list[int]:
    """Envía todas las solicitudes a la vez, cada una desde su propio cliente."""
    base, _ = _login()
    barrera = Barrier(len(cuerpos))

    def _enviar(cuerpo: dict) -> int:
        cliente = TestClient(app, raise_server_exceptions=False, cookies=dict(base.cookies))
        barrera.wait()
        return cliente.post(url, json=cuerpo).status_code

    with ThreadPoolExecutor(len(cuerpos)) as hilos:
        return sorted(hilos.map(_enviar, cuerpos))


def _entrada(lote: str = "L-REAL-INS", id_cliente: str | None = None) -> dict:
    return {
        "codigoBarras": "REAL-INS",
        "lote": lote,
        "fechaVencimiento": (date.today() + timedelta(days=180)).isoformat(),
        "cantidad": 1,
        "documentoRespaldo": "FAC-1",
        "idCliente": id_cliente or str(uuid.uuid4()),
    }


# --- RF-04 ------------------------------------------------------------------


def test_bloqueo_persiste_entre_solicitudes(bd_real: None) -> None:
    codigos = [_login("incorrecta")[1].status_code for _ in range(5)]
    assert codigos == [401, 401, 401, 401, 423]
    assert _login()[1].status_code == 423  # ni con la contraseña correcta
    assert _acciones() == ["login_fallido"] * 4 + ["login_bloqueado"]


def test_login_desconocido_queda_registrado(bd_real: None) -> None:
    _login(usuario="no_existe")
    TestClient(app).post("/api/auth/login", json={"idTarjeta": "NO-EXISTE"})
    assert _acciones() == ["login_fallido", "login_fallido_tarjeta"]


@pytest.mark.parametrize("url", ["/api/inventario", "/api/alertas"])
def test_consultar_renueva_la_sesion(bd_real: None, url: str) -> None:
    cliente, _ = _login()
    inicio = ahora()
    for minutos in (10, 20, 30):
        fijar_ahora(inicio + timedelta(minutes=minutos))
        assert cliente.get(url).status_code == 200
    fijar_ahora(inicio + timedelta(minutes=46))
    assert cliente.get(url).json()["error"] == "SESION_EXPIRADA"


def test_consulta_automatica_no_renueva_la_sesion(bd_real: None) -> None:
    cliente, _ = _login()
    inicio = ahora()
    automatica = {"X-Consulta-Automatica": "true"}
    for minutos in (5, 10, 14):
        fijar_ahora(inicio + timedelta(minutes=minutos))
        assert cliente.get("/api/alertas", headers=automatica).status_code == 200
    fijar_ahora(inicio + timedelta(minutes=16))
    resp = cliente.get("/api/alertas", headers=automatica)
    assert resp.json()["error"] == "SESION_EXPIRADA"


# --- RF-03: revisión diaria ---------------------------------------------------


@pytest.mark.parametrize(
    ("hora_arranque", "dias_desde_ultima", "se_ejecuta"),
    [(8, 1, True), (8, 3, True), (6, 1, False), (8, 0, False)],
)
def test_revision_diaria_se_recupera_tras_una_caida(
    bd_real: None,
    monkeypatch: pytest.MonkeyPatch,
    hora_arranque: int,
    dias_desde_ultima: int,
    se_ejecuta: bool,
) -> None:
    """Al arrancar después de las 07:00 sin la revisión de hoy, se ejecuta enseguida."""
    hoy = fecha_hoy()
    ultima = hoy - timedelta(days=dias_desde_ultima)
    with Session(test_engine) as s:
        s.add(Configuracion(id=1, plazo_aviso_dias=30, hora_revision=time(7), ultima_revision=ultima))
        lote = s.query(Lote).filter(Lote.codigo_lote == "L-REAL-INS").one()
        lote.fecha_vencimiento = hoy - timedelta(days=1)  # venció durante la caída
        s.commit()

    monkeypatch.setattr("app.db.SessionLocal", sessionmaker(bind=test_engine, autoflush=False))
    monkeypatch.setattr(settings, "habilitar_scheduler", True)
    monkeypatch.setattr(jobs, "_scheduler", BackgroundScheduler(timezone="America/Santiago"))
    fijar_ahora(ahora().replace(hour=hora_arranque, minute=0))
    try:
        jobs.iniciar_scheduler()
    finally:
        jobs.detener_scheduler()

    with Session(test_engine) as s:
        alertas = [a.tipo for a in s.query(Alerta).filter(Alerta.activa.is_(True))]
        assert alertas == ([TipoAlerta.vencido] if se_ejecuta else [])
        assert s.get(Configuracion, 1).ultima_revision == (hoy if se_ejecuta else ultima)


# --- RF-05 ------------------------------------------------------------------


def test_rechazos_quedan_registrados(bd_real: None) -> None:
    cliente, _ = _login()
    assert cliente.get("/api/usuarios").status_code == 403
    cuerpo = {**_entrada(), "codigoBarras": "REAL-REA"}
    assert cliente.post("/api/movimientos/entradas", json=cuerpo).status_code == 403
    salida = {"loteId": _lote("L-REAL-REA").id, "cantidad": 1, "idCliente": str(uuid.uuid4())}
    assert cliente.post("/api/movimientos/salidas", json=salida).status_code == 403
    assert _acciones() == ["login_exitoso"] + ["acceso_rechazado"] * 3


# --- RNF-02 -----------------------------------------------------------------


def test_entradas_simultaneas_no_pierden_stock(bd_real: None) -> None:
    codigos = _en_paralelo("/api/movimientos/entradas", [_entrada() for _ in range(_HILOS)])
    assert codigos == [201] * _HILOS
    assert _lote().stock == 5 + _HILOS


def test_entradas_simultaneas_a_lote_nuevo(bd_real: None) -> None:
    cuerpos = [_entrada("L-NUEVO") for _ in range(_HILOS)]
    assert _en_paralelo("/api/movimientos/entradas", cuerpos) == [201] * _HILOS
    assert _lote("L-NUEVO").stock == _HILOS


def test_mismo_id_cliente_simultaneo_no_duplica(bd_real: None) -> None:
    cuerpo = _entrada()
    codigos = _en_paralelo("/api/movimientos/entradas", [cuerpo] * _HILOS)
    assert codigos == [200] * (_HILOS - 1) + [201]
    assert _lote().stock == 6


def test_reenvio_simultaneo_del_ultimo_stock(bd_real: None) -> None:
    """Un doble clic que agota el lote no debe responder que falta stock."""
    cuerpo = {"loteId": _lote().id, "cantidad": 5, "idCliente": str(uuid.uuid4())}
    codigos = _en_paralelo("/api/movimientos/salidas", [cuerpo] * _HILOS)
    assert codigos == [200] * (_HILOS - 1) + [201]
    assert _lote().stock == 0


def test_salidas_simultaneas_no_dejan_stock_negativo(bd_real: None) -> None:
    lote_id = _lote().id
    cuerpos = [
        {"loteId": lote_id, "cantidad": 1, "idCliente": str(uuid.uuid4())}
        for _ in range(_HILOS)
    ]
    codigos = _en_paralelo("/api/movimientos/salidas", cuerpos)
    assert codigos == [201] * 5 + [409] * (_HILOS - 5)
    assert _lote().stock == 0
    with Session(test_engine) as s:
        assert s.query(func.sum(Movimiento.variacion_stock)).scalar() == -5

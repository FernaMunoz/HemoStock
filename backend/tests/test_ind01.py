"""
IND-01 (RNF-01): control de acceso y trazabilidad. Medidas M1 a M4 del Anexo B.

M5 (TLS 1.2) se mide en el servidor de despliegue con testssl.sh.
"""

import uuid
from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.modules.usuario.usuario_model import Usuario
from app.reloj import ahora, fecha_hoy, fijar_ahora

_ROLES = ("tens", "tm", "jefatura")


@pytest.fixture
def sistema(
    db: Session,
    cliente_tens: TestClient,
    cliente_tm: TestClient,
    cliente_jefatura: TestClient,
    producto_insumo,
    producto_reactivo,
    lote_insumo,
    movimiento_entrada_insumo,
) -> Generator[dict, None, None]:
    """Un cliente por rol, uno sin sesión, y un insumo y un reactivo con stock."""
    lote_reactivo = Lote(
        producto_id=producto_reactivo.id,
        codigo_lote="LTEST-REA-001",
        fecha_vencimiento=fecha_hoy() + timedelta(days=180),
        stock=0,
    )
    db.add(lote_reactivo)
    db.flush()
    yield {
        "tens": cliente_tens,
        "tm": cliente_tm,
        "jefatura": cliente_jefatura,
        "nadie": TestClient(app, raise_server_exceptions=False),
        "ids": {
            "insumo": producto_insumo.id,
            "reactivo": producto_reactivo.id,
            "loteInsumo": lote_insumo.id,
            "loteReactivo": lote_reactivo.id,
            "movimiento": movimiento_entrada_insumo.id,
        },
    }
    fijar_ahora(None)


def _entrada(codigo: str) -> dict:
    return {
        "codigoBarras": codigo,
        "lote": "L-IND01",
        "fechaVencimiento": (fecha_hoy() + timedelta(days=180)).isoformat(),
        "cantidad": 1,
        "documentoRespaldo": "FAC-1",
        "idCliente": str(uuid.uuid4()),
    }


def _cuerpo(ruta: str, ids: dict) -> dict | None:
    """Un cuerpo válido: así el rechazo se debe al permiso y no a los datos."""
    nuevo = str(uuid.uuid4())
    return {
        "entrada insumo": _entrada("TEST-INS-001"),
        "entrada reactivo": _entrada("TEST-REA-001"),
        "salida insumo": {"loteId": ids["loteInsumo"], "cantidad": 1, "idCliente": nuevo},
        "salida reactivo": {"loteId": ids["loteReactivo"], "cantidad": 1, "idCliente": nuevo},
        "ajuste": {"cantidadCorregida": 19, "motivo": "Error al contar", "idCliente": nuevo},
        "producto": {"codigoBarras": "X-1", "nombre": "Producto X", "unidadMedida": "caja"},
        "nombre": {"nombre": "Otro nombre"},
        "minimo": {"stockMinimo": 1},
        "plazo": {"plazoAvisoDias": 10},
        "usuario": {
            "nombreCompleto": "Usuario X",
            "nombreUsuario": "x1",
            "contrasena": "hemostock123",
            "rol": "jefatura",
        },
    }.get(ruta)


_REPORTE = "/reportes/consumo?desde=2026-01-01&hasta=2026-01-31"

# Solicitudes protegidas: método, ruta y cuerpo
_SOLICITUDES = {
    "inventario": ("GET", "/inventario", None),
    "producto por código": ("GET", "/productos?codigo=TEST-INS-001", None),
    "lotes": ("GET", "/productos/{insumo}/lotes", None),
    "alertas": ("GET", "/alertas", None),
    "historial": ("GET", "/movimientos", None),
    "recientes": ("GET", "/movimientos/recientes", None),
    "reporte": ("GET", _REPORTE, None),
    "descarga PDF": ("GET", _REPORTE + "&formato=pdf", None),
    "descarga Excel": ("GET", _REPORTE + "&formato=xlsx", None),
    "configuración": ("GET", "/configuracion", None),
    "usuarios": ("GET", "/usuarios", None),
    "entrada de insumo": ("POST", "/movimientos/entradas", "entrada insumo"),
    "entrada de reactivo": ("POST", "/movimientos/entradas", "entrada reactivo"),
    "salida de insumo": ("POST", "/movimientos/salidas", "salida insumo"),
    "salida de reactivo": ("POST", "/movimientos/salidas", "salida reactivo"),
    "ajuste de insumo": ("POST", "/movimientos/{movimiento}/ajustes", "ajuste"),
    "movimientos de insumo": ("GET", "/productos/{insumo}/movimientos", None),
    "crear producto": ("POST", "/productos", "producto"),
    "editar insumo": ("PUT", "/productos/{insumo}", "nombre"),
    "editar reactivo": ("PUT", "/productos/{reactivo}", "nombre"),
    "stock mínimo": ("PUT", "/productos/{insumo}/stock-minimo", "minimo"),
    "cambiar plazo": ("PUT", "/configuracion", "plazo"),
    "crear usuario": ("POST", "/usuarios", "usuario"),
}


def _enviar(sistema: dict, quien: str, nombre: str):
    metodo, ruta, cuerpo = _SOLICITUDES[nombre]
    ids = sistema["ids"]
    return sistema[quien].request(
        metodo, "/api" + ruta.format(**ids), json=_cuerpo(cuerpo or "", ids)
    )


# --- M1: intentos no autorizados ---------------------------------------------------


@pytest.mark.parametrize("nombre", _SOLICITUDES)
def test_m1_sin_sesion(sistema: dict, nombre: str) -> None:
    resp = _enviar(sistema, "nadie", nombre)
    assert resp.status_code == 401
    assert resp.json()["error"] == "NO_AUTENTICADO"


@pytest.mark.parametrize("nombre", ["inventario", "entrada de insumo", "salida de insumo"])
def test_m1_sesion_expirada(sistema: dict, nombre: str) -> None:
    fijar_ahora(ahora() + timedelta(minutes=16))
    resp = _enviar(sistema, "tens", nombre)
    assert resp.status_code == 401
    assert resp.json()["error"] == "SESION_EXPIRADA"


_SOLO_JEFATURA = [
    "historial", "reporte", "descarga PDF", "descarga Excel", "configuración",
    "usuarios", "stock mínimo", "cambiar plazo", "crear usuario",
]
_SOLO_REGISTRO = [
    "entrada de insumo", "salida de insumo", "ajuste de insumo", "recientes",
    "movimientos de insumo", "crear producto", "editar insumo",
]


@pytest.mark.parametrize(
    ("rol", "nombre"),
    [("tens", n) for n in _SOLO_JEFATURA]
    + [("tm", n) for n in _SOLO_JEFATURA]
    + [("jefatura", n) for n in _SOLO_REGISTRO],
)
def test_m1_rol_sin_permiso(sistema: dict, rol: str, nombre: str) -> None:
    assert _enviar(sistema, rol, nombre).status_code == 403


@pytest.mark.parametrize(
    ("rol", "nombre"),
    [
        ("tens", "entrada de reactivo"),
        ("tens", "salida de reactivo"),
        ("tens", "editar reactivo"),
        ("tm", "entrada de insumo"),
        ("tm", "salida de insumo"),
        ("tm", "ajuste de insumo"),
        ("tm", "movimientos de insumo"),
        ("tm", "editar insumo"),
    ],
)
def test_m1_producto_de_otro_tipo(sistema: dict, rol: str, nombre: str) -> None:
    resp = _enviar(sistema, rol, nombre)
    assert resp.status_code == 403
    assert resp.json()["error"] == "TIPO_NO_PERMITIDO"


@pytest.mark.parametrize(
    ("datos", "codigo"),
    [
        ({"nombreUsuario": "test_tens", "contrasena": "incorrecta"}, 401),
        ({"nombreUsuario": "no_existe", "contrasena": "hemostock123"}, 401),
        ({"idTarjeta": "NO-REGISTRADA"}, 401),
        ({"nombreUsuario": "test_tens", "contrasena": "hemostock123"}, 403),
        ({"idTarjeta": "TARJ-TEST-01"}, 403),
    ],
    ids=["contraseña", "usuario", "tarjeta", "inactivo", "tarjeta de inactivo"],
)
def test_m1_credenciales_rechazadas(
    client: TestClient, db: Session, usuario_tens: Usuario, datos: dict, codigo: int
) -> None:
    usuario_tens.activo = codigo != 403
    db.flush()
    resp = client.post("/api/auth/login", json=datos)
    assert resp.status_code == codigo
    assert not resp.cookies


@pytest.mark.parametrize(
    "datos",
    [{"nombreUsuario": "test_tens", "contrasena": "hemostock123"}, {"idTarjeta": "TARJ-TEST-01"}],
    ids=["contraseña", "tarjeta"],
)
def test_m1_cuenta_bloqueada(client: TestClient, usuario_tens: Usuario, datos: dict) -> None:
    for _ in range(5):
        client.post(
            "/api/auth/login", json={"nombreUsuario": "test_tens", "contrasena": "incorrecta"}
        )
    assert client.post("/api/auth/login", json=datos).status_code == 423


# --- M2: cada movimiento tiene responsable, fecha y hora ------------------------------


def test_m2_movimientos_atribuidos(sistema: dict, db: Session, usuario_tens: Usuario) -> None:
    inicio = ahora() - timedelta(seconds=5)
    for nombre, codigo in [
        ("entrada de insumo", 201),
        ("salida de insumo", 201),
        ("ajuste de insumo", 201),
        ("editar insumo", 200),
    ]:
        assert _enviar(sistema, "tens", nombre).status_code == codigo
    baja = {**_cuerpo("salida insumo", sistema["ids"]), "tipo": "baja", "motivoBaja": "danado"}
    assert sistema["tens"].post("/api/movimientos/salidas", json=baja).status_code == 201

    movimientos = db.query(Movimiento).filter(Movimiento.fecha_hora >= inicio).all()
    assert {m.tipo.value for m in movimientos} == {"entrada", "uso", "baja", "ajuste"}
    assert all(m.usuario_id == usuario_tens.id and m.fecha_hora for m in movimientos)
    edicion = db.query(RegistroActividad).order_by(RegistroActividad.id.desc()).first()
    assert edicion.usuario_id == usuario_tens.id and edicion.fecha_hora >= inicio
    assert "producto" in edicion.accion


def test_m2_la_base_exige_responsable_y_fecha() -> None:
    columnas = Movimiento.__table__.columns
    assert not columnas["usuario_id"].nullable and not columnas["fecha_hora"].nullable


# --- M3: el historial no se puede editar ni eliminar -----------------------------------


@pytest.mark.parametrize("metodo", ["PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("rol", _ROLES)
def test_m3_historial_inalterable(sistema: dict, db: Session, rol: str, metodo: str) -> None:
    id_ = sistema["ids"]["movimiento"]
    resp = sistema[rol].request(metodo, f"/api/movimientos/{id_}", json={"cantidad": 1})
    assert resp.status_code in (404, 405)
    db.expire_all()
    assert db.get(Movimiento, id_).cantidad == 20


# --- M4: contraseñas con hash y sal ------------------------------------------------------


def test_m4_contrasenas_con_hash_y_sal(
    usuario_tens: Usuario, usuario_tm: Usuario, usuario_jefatura: Usuario
) -> None:
    hashes = [u.hash_contrasena for u in (usuario_tens, usuario_tm, usuario_jefatura)]
    assert all(h.startswith("$argon2id$") and "hemostock123" not in h for h in hashes)
    assert len(set(hashes)) == 3  # la misma contraseña, tres hashes distintos

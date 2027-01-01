"""
Pruebas de RF-04 (autenticación) y RF-05 (roles).
Cubre el flujo normal y la tabla de excepciones del SRS.
"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.usuario.usuario_model import Usuario
from app.reloj import ahora, fijar_ahora


# ---------------------------------------------------------------------------
# RF-04: Login con usuario y contraseña
# ---------------------------------------------------------------------------


def test_login_usuario_contrasena_correcto(client: TestClient, usuario_tens: Usuario) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "hemostock123"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["usuario"]["nombreUsuario"] == usuario_tens.nombre_usuario
    assert data["usuario"]["rol"] == "tens"
    assert "configuracion" in data
    assert "hemostock_sesion" in resp.cookies


def test_login_contrasena_incorrecta(client: TestClient, usuario_tens: Usuario) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "mal"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"] == "CREDENCIALES_INVALIDAS"


def test_login_usuario_inexistente(client: TestClient) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": "no_existe", "contrasena": "algo"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"] == "CREDENCIALES_INVALIDAS"


def test_login_sin_campos_falla(client: TestClient) -> None:
    resp = client.post("/api/auth/login", json={})
    assert resp.status_code == 400


def test_login_usuario_inactivo(client: TestClient, db: Session, usuario_tens: Usuario) -> None:
    usuario_tens.activo = False
    db.flush()
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "hemostock123"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "USUARIO_INACTIVO"


# ---------------------------------------------------------------------------
# RF-04: Login con tarjeta
# ---------------------------------------------------------------------------


def test_login_tarjeta_correcto(client: TestClient, usuario_tm: Usuario) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"idTarjeta": usuario_tm.id_tarjeta},
    )
    assert resp.status_code == 200
    assert resp.json()["usuario"]["rol"] == "tm"
    assert "hemostock_sesion" in resp.cookies


def test_login_tarjeta_no_reconocida(client: TestClient) -> None:
    resp = client.post("/api/auth/login", json={"idTarjeta": "TARJ-NO-EXISTE"})
    assert resp.status_code == 401
    assert resp.json()["error"] == "TARJETA_NO_RECONOCIDA"


# ---------------------------------------------------------------------------
# RF-04: Bloqueo tras 5 intentos fallidos
# ---------------------------------------------------------------------------


def test_bloqueo_tras_cinco_intentos(client: TestClient, usuario_tens: Usuario) -> None:
    for _ in range(4):
        r = client.post(
            "/api/auth/login",
            json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "mal"},
        )
        assert r.status_code == 401

    # Quinto intento → bloqueo
    r = client.post(
        "/api/auth/login",
        json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "mal"},
    )
    assert r.status_code == 423
    assert r.json()["error"] == "CUENTA_BLOQUEADA"
    assert r.json()["detalle"]["minutosRestantes"] > 0


def test_cuenta_bloqueada_rechaza_login_correcto(
    client: TestClient, db: Session, usuario_tens: Usuario
) -> None:
    usuario_tens.bloqueado_hasta = ahora() + timedelta(minutes=10)
    db.flush()
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "hemostock123"},
    )
    assert resp.status_code == 423
    assert resp.json()["error"] == "CUENTA_BLOQUEADA"


# ---------------------------------------------------------------------------
# RF-04: Sesión, me, logout
# ---------------------------------------------------------------------------


def test_me_con_sesion(cliente_tens: TestClient, usuario_tens: Usuario) -> None:
    resp = cliente_tens.get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["usuario"]["nombreUsuario"] == usuario_tens.nombre_usuario


def test_me_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"] == "NO_AUTENTICADO"


def test_logout_invalida_sesion(cliente_tens: TestClient) -> None:
    r = cliente_tens.post("/api/auth/logout")
    assert r.status_code == 204

    r2 = cliente_tens.get("/api/auth/me")
    assert r2.status_code == 401


def test_sesion_expirada(client: TestClient, usuario_tens: Usuario) -> None:
    # Login
    r = client.post(
        "/api/auth/login",
        json={"nombreUsuario": usuario_tens.nombre_usuario, "contrasena": "hemostock123"},
    )
    assert r.status_code == 200

    # Avanzar el reloj 16 minutos
    fijar_ahora(ahora() + timedelta(minutes=16))
    try:
        r2 = client.get("/api/auth/me")
        assert r2.status_code == 401
        assert r2.json()["error"] == "SESION_EXPIRADA"
    finally:
        fijar_ahora(None)


# ---------------------------------------------------------------------------
# RF-05: Dependencias de rol (IND-01)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "/api/auth/me",
        "/api/auth/logout",
    ],
)
def test_endpoint_protegido_sin_sesion(client: TestClient, url: str) -> None:
    method = "post" if "logout" in url else "get"
    resp = getattr(client, method)(url)
    assert resp.status_code == 401


def test_no_existe_put_movimiento(cliente_tens: TestClient) -> None:
    """IND-01: PUT /movimientos/{id} no debe existir (los movimientos no se editan)."""
    resp = cliente_tens.put("/api/movimientos/1", json={})
    assert resp.status_code in (404, 405)


def test_no_existe_delete_movimiento(cliente_tens: TestClient) -> None:
    """IND-01: DELETE /movimientos/{id} no debe existir (los movimientos no se borran)."""
    resp = cliente_tens.delete("/api/movimientos/1")
    assert resp.status_code in (404, 405)

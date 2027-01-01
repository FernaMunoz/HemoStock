"""
Pruebas de RF-07: GET/POST/PUT /usuarios.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.usuario.usuario_model import RolUsuario, Usuario


# ---------------------------------------------------------------------------
# GET /usuarios
# ---------------------------------------------------------------------------


def test_listar_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/usuarios")
    assert resp.status_code == 401


def test_listar_tens_sin_permiso(cliente_tens: TestClient) -> None:
    resp = cliente_tens.get("/api/usuarios")
    assert resp.status_code == 403


def test_listar_jefatura(
    cliente_jefatura: TestClient, usuario_jefatura: Usuario
) -> None:
    resp = cliente_jefatura.get("/api/usuarios")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1


def test_listar_no_expone_contrasena(
    cliente_jefatura: TestClient,
) -> None:
    resp = cliente_jefatura.get("/api/usuarios")
    for item in resp.json()["items"]:
        assert "hashContrasena" not in item
        assert "hash_contrasena" not in item
        assert "contrasena" not in item


def test_listar_tiene_tarjeta_bool(
    cliente_jefatura: TestClient, usuario_tens: Usuario
) -> None:
    """tieneTarjeta debe ser bool; no se expone el idTarjeta real."""
    resp = cliente_jefatura.get("/api/usuarios")
    item_tens = next(
        (u for u in resp.json()["items"] if u["id"] == usuario_tens.id), None
    )
    assert item_tens is not None
    assert isinstance(item_tens["tieneTarjeta"], bool)
    assert "idTarjeta" not in item_tens


def test_listar_filtro_rol(
    cliente_jefatura: TestClient,
    usuario_tens: Usuario,
    usuario_tm: Usuario,
    usuario_jefatura: Usuario,
) -> None:
    resp = cliente_jefatura.get("/api/usuarios?rol=tens")
    assert resp.status_code == 200
    roles = [u["rol"] for u in resp.json()["items"]]
    assert all(r == "tens" for r in roles)
    ids = [u["id"] for u in resp.json()["items"]]
    assert usuario_tens.id in ids
    assert usuario_tm.id not in ids


# ---------------------------------------------------------------------------
# POST /usuarios
# ---------------------------------------------------------------------------


def test_crear_usuario(
    cliente_jefatura: TestClient, usuario_jefatura: Usuario
) -> None:
    resp = cliente_jefatura.post(
        "/api/usuarios",
        json={
            "nombreCompleto": "Nueva TENS",
            "nombreUsuario": "nueva_tens",
            "contrasena": "segura123",
            "rol": "tens",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["nombreUsuario"] == "nueva_tens"
    assert data["rol"] == "tens"
    assert data["activo"] is True
    assert "hashContrasena" not in data


def test_crear_usuario_nombre_duplicado(
    cliente_jefatura: TestClient, usuario_tens: Usuario
) -> None:
    resp = cliente_jefatura.post(
        "/api/usuarios",
        json={
            "nombreCompleto": "Otro",
            "nombreUsuario": usuario_tens.nombre_usuario,
            "contrasena": "segura123",
            "rol": "tens",
        },
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "NOMBRE_USUARIO_DUPLICADO"


def test_crear_usuario_tarjeta_duplicada(
    cliente_jefatura: TestClient, usuario_tens: Usuario
) -> None:
    resp = cliente_jefatura.post(
        "/api/usuarios",
        json={
            "nombreCompleto": "Otro TENS",
            "nombreUsuario": "otro_tens_unico",
            "contrasena": "segura123",
            "rol": "tens",
            "idTarjeta": usuario_tens.id_tarjeta,
        },
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "TARJETA_DUPLICADA"


def test_crear_usuario_contrasena_corta(
    cliente_jefatura: TestClient,
) -> None:
    resp = cliente_jefatura.post(
        "/api/usuarios",
        json={
            "nombreCompleto": "Alguien",
            "nombreUsuario": "alguien_unico",
            "contrasena": "corta",
            "rol": "tens",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


# ---------------------------------------------------------------------------
# PUT /usuarios/{id}
# ---------------------------------------------------------------------------


def test_actualizar_nombre(
    cliente_jefatura: TestClient, usuario_tens: Usuario
) -> None:
    resp = cliente_jefatura.put(
        f"/api/usuarios/{usuario_tens.id}",
        json={"nombreCompleto": "Nombre Actualizado"},
    )
    assert resp.status_code == 200
    assert resp.json()["nombreCompleto"] == "Nombre Actualizado"


def test_actualizar_no_encontrado(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/usuarios/999999",
        json={"nombreCompleto": "Inexistente"},
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "NO_ENCONTRADO"


def test_desactivar_usuario(
    cliente_jefatura: TestClient,
    db: Session,
    usuario_tens: Usuario,
) -> None:
    resp = cliente_jefatura.put(
        f"/api/usuarios/{usuario_tens.id}",
        json={"activo": False},
    )
    assert resp.status_code == 200
    assert resp.json()["activo"] is False


def test_ultima_jefatura_no_desactivar(
    cliente_jefatura: TestClient, usuario_jefatura: Usuario
) -> None:
    """No se puede desactivar el único jefatura activo."""
    resp = cliente_jefatura.put(
        f"/api/usuarios/{usuario_jefatura.id}",
        json={"activo": False},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "ULTIMA_JEFATURA"


def test_ultima_jefatura_no_cambiar_rol(
    cliente_jefatura: TestClient, usuario_jefatura: Usuario
) -> None:
    """No se puede cambiar el rol del único jefatura activo."""
    resp = cliente_jefatura.put(
        f"/api/usuarios/{usuario_jefatura.id}",
        json={"rol": "tens"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "ULTIMA_JEFATURA"


def test_actualizar_tarjeta_duplicada(
    cliente_jefatura: TestClient,
    usuario_tens: Usuario,
    usuario_tm: Usuario,
) -> None:
    """Asignar a tens la tarjeta que ya tiene tm → 409."""
    resp = cliente_jefatura.put(
        f"/api/usuarios/{usuario_tens.id}",
        json={"idTarjeta": usuario_tm.id_tarjeta},
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "TARJETA_DUPLICADA"

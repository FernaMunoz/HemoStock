"""
Pruebas de RF-11: GET/PUT /configuracion y PUT /productos/{id}/stock-minimo.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.producto.producto_model import Producto


# ---------------------------------------------------------------------------
# GET /configuracion
# ---------------------------------------------------------------------------


def test_get_config_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/configuracion")
    assert resp.status_code == 401


def test_get_config_tens_sin_permiso(cliente_tens: TestClient) -> None:
    resp = cliente_tens.get("/api/configuracion")
    assert resp.status_code == 403


def test_get_config_jefatura(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.get("/api/configuracion")
    assert resp.status_code == 200
    data = resp.json()
    assert "plazoAvisoDias" in data
    assert "horaRevision" in data
    assert "productosPendientes" in data
    assert isinstance(data["productosPendientes"], list)


def test_get_config_productos_pendientes(
    cliente_jefatura: TestClient, db: Session, producto_insumo: Producto
) -> None:
    """Un producto con stock_minimo=None aparece en productosPendientes."""
    producto_insumo.stock_minimo = None
    db.flush()

    resp = cliente_jefatura.get("/api/configuracion")
    assert resp.status_code == 200
    ids_pendientes = [p["id"] for p in resp.json()["productosPendientes"]]
    assert producto_insumo.id in ids_pendientes


def test_get_config_no_incluye_con_minimo(
    cliente_jefatura: TestClient, db: Session, producto_insumo: Producto
) -> None:
    """Un producto con stock_minimo configurado NO aparece en pendientes."""
    producto_insumo.stock_minimo = 5
    db.flush()

    resp = cliente_jefatura.get("/api/configuracion")
    ids_pendientes = [p["id"] for p in resp.json()["productosPendientes"]]
    assert producto_insumo.id not in ids_pendientes


# ---------------------------------------------------------------------------
# PUT /configuracion
# ---------------------------------------------------------------------------


def test_put_config_actualiza_plazo(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/configuracion", json={"plazoAvisoDias": 45}
    )
    assert resp.status_code == 200
    assert resp.json()["plazoAvisoDias"] == 45


def test_put_config_actualiza_hora(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/configuracion", json={"horaRevision": "06:30"}
    )
    assert resp.status_code == 200
    assert resp.json()["horaRevision"] == "06:30"


def test_put_config_devuelve_actualizado_por(
    cliente_jefatura: TestClient,
) -> None:
    resp = cliente_jefatura.put(
        "/api/configuracion", json={"plazoAvisoDias": 60}
    )
    assert resp.status_code == 200
    assert resp.json()["actualizadoPor"] is not None


def test_put_config_plazo_invalido_cero(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/configuracion", json={"plazoAvisoDias": 0}
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_put_config_plazo_invalido_alto(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/configuracion", json={"plazoAvisoDias": 181}
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_put_config_hora_formato_invalido(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/configuracion", json={"horaRevision": "7:00"}
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


# ---------------------------------------------------------------------------
# PUT /productos/{id}/stock-minimo
# ---------------------------------------------------------------------------


def test_stock_minimo_tens_sin_permiso(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.put(
        f"/api/productos/{producto_insumo.id}/stock-minimo",
        json={"stockMinimo": 5},
    )
    assert resp.status_code == 403


def test_stock_minimo_actualiza(
    cliente_jefatura: TestClient, db: Session, producto_insumo: Producto
) -> None:
    resp = cliente_jefatura.put(
        f"/api/productos/{producto_insumo.id}/stock-minimo",
        json={"stockMinimo": 15},
    )
    assert resp.status_code == 200
    assert resp.json()["stockMinimo"] == 15


def test_stock_minimo_cero_valido(
    cliente_jefatura: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_jefatura.put(
        f"/api/productos/{producto_insumo.id}/stock-minimo",
        json={"stockMinimo": 0},
    )
    assert resp.status_code == 200
    assert resp.json()["stockMinimo"] == 0


def test_stock_minimo_negativo(
    cliente_jefatura: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_jefatura.put(
        f"/api/productos/{producto_insumo.id}/stock-minimo",
        json={"stockMinimo": -1},
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_stock_minimo_no_encontrado(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.put(
        "/api/productos/999999/stock-minimo", json={"stockMinimo": 5}
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "NO_ENCONTRADO"

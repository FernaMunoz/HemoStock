"""
Pruebas de RF-06: catálogo de productos.
Cubre flujo normal y tabla de excepciones del SRS.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
from app.modules.usuario.usuario_model import Usuario


# ---------------------------------------------------------------------------
# GET /productos?codigo=
# ---------------------------------------------------------------------------


def test_buscar_producto_por_codigo(cliente_tens: TestClient, producto_insumo: Producto) -> None:
    resp = cliente_tens.get(f"/api/productos?codigo={producto_insumo.codigo_barras}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["codigoBarras"] == producto_insumo.codigo_barras
    assert data["tipo"] == "insumo"
    assert "stockDisponible" in data
    assert "estado" in data


def test_buscar_producto_no_encontrado(cliente_tens: TestClient) -> None:
    resp = cliente_tens.get("/api/productos?codigo=NOEXISTE")
    assert resp.status_code == 404
    assert resp.json()["error"] == "PRODUCTO_NO_ENCONTRADO"


def test_buscar_producto_inactivo(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    producto_insumo.activo = False
    db.flush()
    resp = cliente_tens.get(f"/api/productos?codigo={producto_insumo.codigo_barras}")
    assert resp.status_code == 409
    assert resp.json()["error"] == "PRODUCTO_INACTIVO"


def test_buscar_producto_sin_sesion(client: TestClient, producto_insumo: Producto) -> None:
    resp = client.get(f"/api/productos?codigo={producto_insumo.codigo_barras}")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# POST /productos
# ---------------------------------------------------------------------------


def test_crear_producto_tens(cliente_tens: TestClient) -> None:
    resp = cliente_tens.post(
        "/api/productos",
        json={"codigoBarras": "NUEVO-INS-001", "nombre": "Guantes L", "unidadMedida": "caja"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["tipo"] == "insumo"
    assert data["stockMinimo"] is None
    assert data["activo"] is True


def test_crear_producto_tm(cliente_tm: TestClient) -> None:
    resp = cliente_tm.post(
        "/api/productos",
        json={"codigoBarras": "NUEVO-REA-001", "nombre": "Anti-C", "unidadMedida": "frasco"},
    )
    assert resp.status_code == 201
    assert resp.json()["tipo"] == "reactivo"


def test_crear_producto_jefatura_rechazado(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.post(
        "/api/productos",
        json={"codigoBarras": "NUEVO-001", "nombre": "Algo", "unidadMedida": "unidad"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "SIN_PERMISO"


def test_crear_producto_codigo_duplicado(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.post(
        "/api/productos",
        json={
            "codigoBarras": producto_insumo.codigo_barras,
            "nombre": "Otro nombre",
            "unidadMedida": "caja",
        },
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "CODIGO_DUPLICADO"
    assert "producto" in resp.json()["detalle"]


def test_crear_producto_nombre_vacio(cliente_tens: TestClient) -> None:
    resp = cliente_tens.post(
        "/api/productos",
        json={"codigoBarras": "NUEVO-INS-002", "nombre": "   ", "unidadMedida": "caja"},
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_crear_producto_nombre_muy_largo(cliente_tens: TestClient) -> None:
    resp = cliente_tens.post(
        "/api/productos",
        json={"codigoBarras": "NUEVO-INS-003", "nombre": "A" * 121, "unidadMedida": "caja"},
    )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# PUT /productos/{id}
# ---------------------------------------------------------------------------


def test_actualizar_producto(cliente_tens: TestClient, producto_insumo: Producto) -> None:
    resp = cliente_tens.put(
        f"/api/productos/{producto_insumo.id}",
        json={"nombre": "Insumo Actualizado"},
    )
    assert resp.status_code == 200
    assert resp.json()["nombre"] == "Insumo Actualizado"


def test_actualizar_tipo_no_permitido(
    cliente_tm: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tm.put(
        f"/api/productos/{producto_insumo.id}",
        json={"nombre": "Intento TM"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "TIPO_NO_PERMITIDO"


def test_actualizar_producto_no_encontrado(cliente_tens: TestClient) -> None:
    resp = cliente_tens.put("/api/productos/999999", json={"nombre": "X"})
    assert resp.status_code == 404
    assert resp.json()["error"] == "NO_ENCONTRADO"


def test_desactivar_producto_con_stock(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from datetime import date, timedelta

    from app.modules.lote.lote_model import Lote

    lote = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LTEST-001",
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=5,
    )
    db.add(lote)
    db.flush()

    resp = cliente_tens.put(
        f"/api/productos/{producto_insumo.id}", json={"activo": False}
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "PRODUCTO_CON_STOCK"


def test_desactivar_producto_sin_stock(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.put(
        f"/api/productos/{producto_insumo.id}", json={"activo": False}
    )
    assert resp.status_code == 200
    assert resp.json()["activo"] is False


# ---------------------------------------------------------------------------
# GET /productos/{id}/lotes
# ---------------------------------------------------------------------------


def test_get_lotes_producto_vacio(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.get(f"/api/productos/{producto_insumo.id}/lotes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["lotes"] == []
    assert data["producto"]["id"] == producto_insumo.id


def test_get_lotes_producto_con_lote(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from datetime import date, timedelta

    from app.modules.lote.lote_model import Lote

    lote = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LTEST-002",
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=20,
    )
    db.add(lote)
    db.flush()

    resp = cliente_tens.get(f"/api/productos/{producto_insumo.id}/lotes")
    assert resp.status_code == 200
    lotes = resp.json()["lotes"]
    assert len(lotes) == 1
    assert lotes[0]["sugerido"] is True
    assert lotes[0]["diasRestantes"] > 0


def test_get_lotes_no_incluye_vencidos_por_defecto(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from datetime import date, timedelta

    from app.modules.lote.lote_model import Lote

    db.add(Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LVENC-001",
        fecha_vencimiento=date.today() - timedelta(days=1),
        stock=5,
    ))
    db.flush()

    resp = cliente_tens.get(f"/api/productos/{producto_insumo.id}/lotes")
    assert resp.status_code == 200
    assert resp.json()["lotes"] == []

    resp2 = cliente_tens.get(
        f"/api/productos/{producto_insumo.id}/lotes?incluirVencidos=true"
    )
    assert len(resp2.json()["lotes"]) == 1
    assert resp2.json()["lotes"][0]["estado"] == "vencido"

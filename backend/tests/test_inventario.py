"""
Pruebas de RF-08: GET /inventario con filtros, estado y orden.
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto, TipoProducto, UnidadMedida
from app.reloj import ahora


def _agregar_producto(
    db: Session,
    usuario_id: int,
    *,
    codigo: str,
    nombre: str,
    tipo: TipoProducto = TipoProducto.insumo,
    stock_minimo: int | None = 10,
) -> Producto:
    p = Producto(
        codigo_barras=codigo,
        nombre=nombre,
        tipo=tipo,
        unidad_medida=UnidadMedida.caja,
        stock_minimo=stock_minimo,
        activo=True,
        creado_por=usuario_id,
        creado_en=ahora(),
    )
    db.add(p)
    db.flush()
    return p


def _agregar_lote(
    db: Session,
    producto: Producto,
    *,
    codigo: str,
    dias: int,
    stock: int = 10,
) -> Lote:
    lote = Lote(
        producto_id=producto.id,
        codigo_lote=codigo,
        fecha_vencimiento=date.today() + timedelta(days=dias),
        stock=stock,
    )
    db.add(lote)
    db.flush()
    return lote


# ---------------------------------------------------------------------------
# Autenticación
# ---------------------------------------------------------------------------


def test_inventario_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/inventario")
    assert resp.status_code == 401


def test_inventario_autenticado_tens(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    _agregar_producto(db, usuario_tens.id, codigo="INV-001", nombre="Guantes")
    resp = cliente_tens.get("/api/inventario")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert "pagina" in data
    assert "porPagina" in data


def test_inventario_autenticado_jefatura(
    cliente_jefatura: TestClient, db: Session, usuario_tens
) -> None:
    _agregar_producto(db, usuario_tens.id, codigo="INV-002", nombre="Guantes")
    resp = cliente_jefatura.get("/api/inventario")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Filtro por tipo
# ---------------------------------------------------------------------------


def test_inventario_filtro_tipo_insumo(
    cliente_tens: TestClient, db: Session, usuario_tens, usuario_tm
) -> None:
    _agregar_producto(db, usuario_tens.id, codigo="INV-I01", nombre="Insumo Filtro", tipo=TipoProducto.insumo)
    _agregar_producto(db, usuario_tm.id, codigo="INV-R01", nombre="Reactivo Filtro", tipo=TipoProducto.reactivo)

    resp = cliente_tens.get("/api/inventario?tipo=insumo")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["tipo"] == "insumo"


def test_inventario_filtro_tipo_reactivo(
    cliente_tm: TestClient, db: Session, usuario_tens, usuario_tm
) -> None:
    _agregar_producto(db, usuario_tens.id, codigo="INV-I02", nombre="Insumo Filtro 2", tipo=TipoProducto.insumo)
    _agregar_producto(db, usuario_tm.id, codigo="INV-R02", nombre="Reactivo Filtro 2", tipo=TipoProducto.reactivo)

    resp = cliente_tm.get("/api/inventario?tipo=reactivo")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["tipo"] == "reactivo"


# ---------------------------------------------------------------------------
# Estado de productos
# ---------------------------------------------------------------------------


def test_inventario_estado_disponible(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-DISP", nombre="Disponible", stock_minimo=5)
    _agregar_lote(db, p, codigo="L-DISP", dias=180, stock=20)

    resp = cliente_tens.get("/api/inventario?estado=disponible")
    ids = [item["id"] for item in resp.json()["items"]]
    assert p.id in ids
    for item in resp.json()["items"]:
        if item["id"] == p.id:
            assert item["estado"] == "disponible"


def test_inventario_estado_stock_bajo(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-SB", nombre="Stock Bajo", stock_minimo=20)
    _agregar_lote(db, p, codigo="L-SB", dias=180, stock=5)

    resp = cliente_tens.get("/api/inventario?estado=stock_bajo")
    ids = [item["id"] for item in resp.json()["items"]]
    assert p.id in ids


def test_inventario_estado_por_vencer(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-PV", nombre="Por Vencer")
    _agregar_lote(db, p, codigo="L-PV", dias=15, stock=10)

    resp = cliente_tens.get("/api/inventario?estado=por_vencer")
    ids = [item["id"] for item in resp.json()["items"]]
    assert p.id in ids


def test_inventario_estado_vencido(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-VEN", nombre="Vencido")
    _agregar_lote(db, p, codigo="L-VEN", dias=-1, stock=5)

    resp = cliente_tens.get("/api/inventario?estado=vencido")
    ids = [item["id"] for item in resp.json()["items"]]
    assert p.id in ids


def test_inventario_estado_prioridad_vencido(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    """Vencido tiene prioridad sobre stock_bajo y por_vencer."""
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-PRIO", nombre="Prioridad", stock_minimo=50)
    _agregar_lote(db, p, codigo="L-PRIO-VEN", dias=-1, stock=3)   # vencido
    _agregar_lote(db, p, codigo="L-PRIO-PV", dias=10, stock=3)    # por_vencer

    resp = cliente_tens.get("/api/inventario")
    for item in resp.json()["items"]:
        if item["id"] == p.id:
            assert item["estado"] == "vencido"
            break


# ---------------------------------------------------------------------------
# Búsqueda con q
# ---------------------------------------------------------------------------


def test_inventario_busqueda_nombre(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-BNO", nombre="Guantes de Nitrilo")
    _agregar_producto(db, usuario_tens.id, codigo="INV-OTRO", nombre="Jeringa 5ml")

    resp = cliente_tens.get("/api/inventario?q=Nitrilo")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert p.id in ids


def test_inventario_busqueda_codigo(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="BCO-7890123", nombre="Producto Código")

    resp = cliente_tens.get("/api/inventario?q=7890")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert p.id in ids


def test_inventario_busqueda_corta(cliente_tens: TestClient) -> None:
    resp = cliente_tens.get("/api/inventario?q=A")
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"
    assert resp.json()["campo"] == "q"


# ---------------------------------------------------------------------------
# Campos derivados
# ---------------------------------------------------------------------------


def test_inventario_proximo_vencimiento(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-PROXVC", nombre="Próximo Vence")
    prox = date.today() + timedelta(days=45)
    _agregar_lote(db, p, codigo="L-PROX1", dias=45, stock=5)
    _agregar_lote(db, p, codigo="L-PROX2", dias=90, stock=5)

    resp = cliente_tens.get("/api/inventario")
    for item in resp.json()["items"]:
        if item["id"] == p.id:
            assert item["proximoVencimiento"] == prox.isoformat()
            break


def test_inventario_sin_lotes_proximo_vencimiento_nulo(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    p = _agregar_producto(db, usuario_tens.id, codigo="INV-SINLOTE", nombre="Sin Lote")

    resp = cliente_tens.get("/api/inventario")
    for item in resp.json()["items"]:
        if item["id"] == p.id:
            assert item["proximoVencimiento"] is None
            break


# ---------------------------------------------------------------------------
# Orden
# ---------------------------------------------------------------------------


def test_inventario_orden_nombre_desc(
    cliente_tens: TestClient, db: Session, usuario_tens
) -> None:
    _agregar_producto(db, usuario_tens.id, codigo="INV-ORD-A", nombre="Alfa")
    _agregar_producto(db, usuario_tens.id, codigo="INV-ORD-Z", nombre="Zeta")

    resp = cliente_tens.get("/api/inventario?tipo=insumo&orden=-nombre")
    assert resp.status_code == 200
    nombres = [item["nombre"] for item in resp.json()["items"]]
    assert nombres == sorted(nombres, reverse=True)

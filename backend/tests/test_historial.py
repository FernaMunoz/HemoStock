"""
Pruebas de RF-09: GET /movimientos (historial de trazabilidad, solo jefatura).
"""
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.producto.producto_model import Producto
from app.reloj import ahora


def _entrada(
    db: Session,
    lote: Lote,
    usuario_id: int,
    cantidad: int = 10,
) -> Movimiento:
    m = Movimiento(
        tipo=TipoMovimiento.entrada,
        lote_id=lote.id,
        cantidad=cantidad,
        variacion_stock=cantidad,
        usuario_id=usuario_id,
        fecha_hora=ahora(),
        documento_respaldo="FAC-TEST",
        id_cliente=uuid.uuid4(),
    )
    db.add(m)
    lote.stock += cantidad
    db.flush()
    return m


def _uso(
    db: Session,
    lote: Lote,
    usuario_id: int,
    cantidad: int = 3,
) -> Movimiento:
    m = Movimiento(
        tipo=TipoMovimiento.uso,
        lote_id=lote.id,
        cantidad=cantidad,
        variacion_stock=-cantidad,
        usuario_id=usuario_id,
        fecha_hora=ahora(),
        id_cliente=uuid.uuid4(),
    )
    db.add(m)
    lote.stock -= cantidad
    db.flush()
    return m


def _lote(db: Session, producto: Producto, codigo: str = "L-HIS-001") -> Lote:
    lote = Lote(
        producto_id=producto.id,
        codigo_lote=codigo,
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=0,
    )
    db.add(lote)
    db.flush()
    return lote


# ---------------------------------------------------------------------------
# Autenticación y permisos
# ---------------------------------------------------------------------------


def test_historial_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/movimientos")
    assert resp.status_code == 401


def test_historial_tens_sin_permiso(
    cliente_tens: TestClient,
) -> None:
    resp = cliente_tens.get("/api/movimientos")
    assert resp.status_code == 403


def test_historial_tm_sin_permiso(
    cliente_tm: TestClient,
) -> None:
    resp = cliente_tm.get("/api/movimientos")
    assert resp.status_code == 403


def test_historial_jefatura_autenticado(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo)
    _entrada(db, lote, usuario_tens.id)

    resp = cliente_jefatura.get("/api/movimientos")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert "pagina" in data
    assert "porPagina" in data
    assert data["total"] >= 1


# ---------------------------------------------------------------------------
# Filtros
# ---------------------------------------------------------------------------


def test_historial_filtro_producto(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
    usuario_tens,
    usuario_tm,
) -> None:
    lote_ins = _lote(db, producto_insumo, "L-FPROD-I")
    lote_rea = _lote(db, producto_reactivo, "L-FPROD-R")
    _entrada(db, lote_ins, usuario_tens.id)
    _entrada(db, lote_rea, usuario_tm.id)

    resp = cliente_jefatura.get(f"/api/movimientos?producto={producto_insumo.id}")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["producto"]["id"] == producto_insumo.id


def test_historial_filtro_lote(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote1 = _lote(db, producto_insumo, "L-FLOTE-1")
    lote2 = _lote(db, producto_insumo, "L-FLOTE-2")
    _entrada(db, lote1, usuario_tens.id)
    _entrada(db, lote2, usuario_tens.id)

    resp = cliente_jefatura.get(f"/api/movimientos?lote={lote1.id}")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["lote"]["id"] == lote1.id


def test_historial_filtro_tipo(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-FTIPO")
    _entrada(db, lote, usuario_tens.id, cantidad=20)
    _uso(db, lote, usuario_tens.id, cantidad=5)

    resp = cliente_jefatura.get("/api/movimientos?tipo=entrada")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["tipo"] == "entrada"


def test_historial_filtro_usuario(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
    usuario_tm,
) -> None:
    lote = _lote(db, producto_insumo, "L-FUSR")
    _entrada(db, lote, usuario_tens.id, cantidad=20)

    resp = cliente_jefatura.get(f"/api/movimientos?usuario={usuario_tens.id}")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["usuario"]["id"] == usuario_tens.id


def test_historial_filtro_periodo(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-FPER")
    _entrada(db, lote, usuario_tens.id)

    hoy = date.today()
    resp = cliente_jefatura.get(
        f"/api/movimientos?desde={hoy.isoformat()}&hasta={hoy.isoformat()}"
    )
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


def test_historial_periodo_invalido(
    cliente_jefatura: TestClient,
) -> None:
    resp = cliente_jefatura.get("/api/movimientos?desde=2026-12-31&hasta=2026-01-01")
    assert resp.status_code == 400
    assert resp.json()["error"] == "PERIODO_INVALIDO"


# ---------------------------------------------------------------------------
# Orden cronológico y stock histórico
# ---------------------------------------------------------------------------


def test_historial_orden_cronologico(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-ORDEN")
    _entrada(db, lote, usuario_tens.id, cantidad=20)
    _uso(db, lote, usuario_tens.id, cantidad=5)
    _uso(db, lote, usuario_tens.id, cantidad=3)

    resp = cliente_jefatura.get(f"/api/movimientos?lote={lote.id}")
    assert resp.status_code == 200
    items = resp.json()["items"]
    fechas = [item["fechaHora"] for item in items]
    assert fechas == sorted(fechas)


def test_historial_stock_lote_historico(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    """stockLote debe reflejar el stock después de cada movimiento, no el actual."""
    lote = _lote(db, producto_insumo, "L-STHIST")
    _entrada(db, lote, usuario_tens.id, cantidad=20)
    _uso(db, lote, usuario_tens.id, cantidad=5)

    resp = cliente_jefatura.get(f"/api/movimientos?lote={lote.id}")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2

    # Primera entrada: stock después = 20
    assert items[0]["tipo"] == "entrada"
    assert items[0]["stockLote"] == 20

    # Primer uso: stock después = 15
    assert items[1]["tipo"] == "uso"
    assert items[1]["stockLote"] == 15

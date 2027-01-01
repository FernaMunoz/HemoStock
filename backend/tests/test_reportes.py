"""
Pruebas de RF-10: GET /reportes/consumo (JSON, PDF, XLSX).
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


def _lote(db: Session, producto: Producto, codigo: str = "L-REP-001") -> Lote:
    lote = Lote(
        producto_id=producto.id,
        codigo_lote=codigo,
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=0,
    )
    db.add(lote)
    db.flush()
    return lote


def _mov(
    db: Session,
    lote: Lote,
    usuario_id: int,
    tipo: TipoMovimiento,
    cantidad: int,
    variacion: int,
    original_id: int | None = None,
) -> Movimiento:
    m = Movimiento(
        tipo=tipo,
        lote_id=lote.id,
        cantidad=cantidad,
        variacion_stock=variacion,
        usuario_id=usuario_id,
        fecha_hora=ahora(),
        documento_respaldo="FAC-TEST" if tipo == TipoMovimiento.entrada else None,
        motivo="motivo ajuste prueba" if tipo == TipoMovimiento.ajuste else None,
        movimiento_original_id=original_id,
        id_cliente=uuid.uuid4(),
    )
    db.add(m)
    lote.stock += variacion
    db.flush()
    return m


_HOY = date.today().isoformat()
_URL = f"/api/reportes/consumo?desde={_HOY}&hasta={_HOY}"


# ---------------------------------------------------------------------------
# Autenticación y permisos
# ---------------------------------------------------------------------------


def test_reporte_sin_sesion(client: TestClient) -> None:
    resp = client.get(_URL)
    assert resp.status_code == 401


def test_reporte_tens_sin_permiso(cliente_tens: TestClient) -> None:
    resp = cliente_tens.get(_URL)
    assert resp.status_code == 403


def test_reporte_tm_sin_permiso(cliente_tm: TestClient) -> None:
    resp = cliente_tm.get(_URL)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Validaciones de parámetros
# ---------------------------------------------------------------------------


def test_reporte_falta_desde(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.get(f"/api/reportes/consumo?hasta={_HOY}")
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_reporte_falta_hasta(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.get(f"/api/reportes/consumo?desde={_HOY}")
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_reporte_periodo_invalido(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.get(
        "/api/reportes/consumo?desde=2026-12-31&hasta=2026-01-01"
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "PERIODO_INVALIDO"


def test_reporte_formato_invalido(cliente_jefatura: TestClient) -> None:
    resp = cliente_jefatura.get(f"{_URL}&formato=csv")
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


# ---------------------------------------------------------------------------
# Respuesta JSON
# ---------------------------------------------------------------------------


def test_reporte_json_estructura(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo)
    _mov(db, lote, usuario_tens.id, TipoMovimiento.entrada, 10, 10)

    resp = cliente_jefatura.get(_URL)
    assert resp.status_code == 200
    data = resp.json()
    assert "periodo" in data
    assert "indicadores" in data
    assert "productos" in data
    assert "desde" in data["periodo"]
    assert "hasta" in data["periodo"]
    assert "movimientos" in data["indicadores"]
    assert "productosBajoMinimo" in data["indicadores"]
    assert "unidadesDadasDeBaja" in data["indicadores"]


def test_reporte_sin_movimientos(cliente_jefatura: TestClient) -> None:
    ayer = (date.today() - timedelta(days=1)).isoformat()
    antes_ayer = (date.today() - timedelta(days=2)).isoformat()
    resp = cliente_jefatura.get(
        f"/api/reportes/consumo?desde={antes_ayer}&hasta={ayer}"
    )
    assert resp.status_code == 200
    assert resp.json()["productos"] == []
    assert resp.json()["indicadores"]["movimientos"] == 0


def test_reporte_indicadores(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-IND-001")
    _mov(db, lote, usuario_tens.id, TipoMovimiento.entrada, 20, 20)
    _mov(db, lote, usuario_tens.id, TipoMovimiento.baja, 3, -3)

    resp = cliente_jefatura.get(_URL)
    assert resp.status_code == 200
    ind = resp.json()["indicadores"]
    assert ind["movimientos"] >= 2
    assert ind["unidadesDadasDeBaja"] >= 3


def test_reporte_consumo_basico(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-CONS-001")
    _mov(db, lote, usuario_tens.id, TipoMovimiento.entrada, 20, 20)
    _mov(db, lote, usuario_tens.id, TipoMovimiento.uso, 5, -5)
    _mov(db, lote, usuario_tens.id, TipoMovimiento.baja, 2, -2)

    resp = cliente_jefatura.get(_URL)
    assert resp.status_code == 200
    item = next(
        (p for p in resp.json()["productos"] if p["producto"]["id"] == producto_insumo.id),
        None,
    )
    assert item is not None
    assert item["entradas"] == 20
    assert item["usos"] == 5
    assert item["bajas"] == 2
    assert item["consumo"] == 5  # solo usos, sin ajustes


def test_reporte_consumo_con_ajuste(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    """Un ajuste sobre un uso reduce el consumo neto."""
    lote = _lote(db, producto_insumo, "L-AJUS-001")
    _mov(db, lote, usuario_tens.id, TipoMovimiento.entrada, 20, 20)
    uso = _mov(db, lote, usuario_tens.id, TipoMovimiento.uso, 10, -10)
    # Ajuste: en vez de 10, eran 8 → variacion_stock = -(8-10) = +2
    _mov(db, lote, usuario_tens.id, TipoMovimiento.ajuste, 8, 2, original_id=uso.id)

    resp = cliente_jefatura.get(_URL)
    assert resp.status_code == 200
    item = next(
        (p for p in resp.json()["productos"] if p["producto"]["id"] == producto_insumo.id),
        None,
    )
    assert item is not None
    assert item["usos"] == 10
    assert item["consumo"] == 8  # 10 ajustado a 8


def test_reporte_filtro_tipo(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
    usuario_tens,
    usuario_tm,
) -> None:
    lote_ins = _lote(db, producto_insumo, "L-FTIPO-I")
    lote_rea = _lote(db, producto_reactivo, "L-FTIPO-R")
    _mov(db, lote_ins, usuario_tens.id, TipoMovimiento.entrada, 5, 5)
    _mov(db, lote_rea, usuario_tm.id, TipoMovimiento.entrada, 5, 5)

    resp = cliente_jefatura.get(f"{_URL}&tipo=insumo")
    assert resp.status_code == 200
    for item in resp.json()["productos"]:
        assert item["producto"]["tipo"] == "insumo"


# ---------------------------------------------------------------------------
# Formatos PDF y XLSX
# ---------------------------------------------------------------------------


def test_reporte_pdf(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-PDF-001")
    _mov(db, lote, usuario_tens.id, TipoMovimiento.entrada, 5, 5)

    resp = cliente_jefatura.get(f"{_URL}&formato=pdf")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.headers["content-disposition"].endswith(".pdf\"")
    assert len(resp.content) > 100  # tiene bytes reales


def test_reporte_xlsx(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens,
) -> None:
    lote = _lote(db, producto_insumo, "L-XLSX-001")
    _mov(db, lote, usuario_tens.id, TipoMovimiento.entrada, 5, 5)

    resp = cliente_jefatura.get(f"{_URL}&formato=xlsx")
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers["content-type"]
    assert "attachment" in resp.headers["content-disposition"]
    assert resp.headers["content-disposition"].endswith(".xlsx\"")
    assert len(resp.content) > 100

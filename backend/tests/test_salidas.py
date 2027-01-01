"""
Pruebas de RF-02: registro de salidas (uso y baja).
Cubre flujo normal, idempotencia (IND-02) y tabla de excepciones del SRS.
"""
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto


def _body_salida(
    lote_id: int,
    *,
    tipo: str = "uso",
    cantidad: int = 5,
    motivo_baja: str | None = None,
    comentario: str | None = None,
    id_cliente: uuid.UUID | None = None,
) -> dict:
    body: dict = {
        "tipo": tipo,
        "loteId": lote_id,
        "cantidad": cantidad,
        "idCliente": str(id_cliente or uuid.uuid4()),
    }
    if motivo_baja is not None:
        body["motivoBaja"] = motivo_baja
    if comentario is not None:
        body["comentario"] = comentario
    return body


# ---------------------------------------------------------------------------
# Flujo normal
# ---------------------------------------------------------------------------


def test_registrar_uso(cliente_tens: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["stockLote"] == 15  # 20 - 5
    assert data["stockDisponible"] == 15
    assert data["advertencias"] == []
    assert "idMovimiento" in data
    assert "fechaHora" in data


def test_registrar_baja(cliente_tens: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id, tipo="baja", motivo_baja="danado", comentario="Caja caída"),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["stockLote"] == 15


def test_salida_acumula_descuento(
    cliente_tens: TestClient, db: Session, lote_insumo: Lote
) -> None:
    for _ in range(3):
        resp = cliente_tens.post(
            "/api/movimientos/salidas",
            json=_body_salida(lote_insumo.id, cantidad=2),
        )
        assert resp.status_code == 201
    db.refresh(lote_insumo)
    assert lote_insumo.stock == 14  # 20 - 6


# ---------------------------------------------------------------------------
# Idempotencia (IND-02)
# ---------------------------------------------------------------------------


def test_salida_idempotente(cliente_tens: TestClient, lote_insumo: Lote) -> None:
    id_cliente = uuid.uuid4()
    r1 = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id, id_cliente=id_cliente),
    )
    assert r1.status_code == 201

    r2 = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id, id_cliente=id_cliente),
    )
    assert r2.status_code == 200
    assert r1.json()["idMovimiento"] == r2.json()["idMovimiento"]


# ---------------------------------------------------------------------------
# Advertencia LOTE_NO_SUGERIDO
# ---------------------------------------------------------------------------


def test_advertencia_lote_no_sugerido(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    lote_proximo = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LFEFO-PROX",
        fecha_vencimiento=date.today() + timedelta(days=30),
        stock=10,
    )
    lote_lejano = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LFEFO-LEJ",
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=10,
    )
    db.add(lote_proximo)
    db.add(lote_lejano)
    db.flush()

    # Usar el lote de vencimiento lejano cuando hay uno más próximo → LOTE_NO_SUGERIDO
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_lejano.id),
    )
    assert resp.status_code == 201
    advertencias = resp.json()["advertencias"]
    assert any(a["codigo"] == "LOTE_NO_SUGERIDO" for a in advertencias)


def test_sin_advertencia_si_lote_es_sugerido(
    cliente_tens: TestClient, lote_insumo: Lote
) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id),
    )
    assert resp.status_code == 201
    assert resp.json()["advertencias"] == []


# ---------------------------------------------------------------------------
# Errores (tabla de excepciones RF-02)
# ---------------------------------------------------------------------------


def test_uso_lote_vencido(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    lote = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LVENC-USO",
        fecha_vencimiento=date.today() - timedelta(days=1),
        stock=10,
    )
    db.add(lote)
    db.flush()
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote.id, tipo="uso"),
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "LOTE_VENCIDO"


def test_baja_lote_vencido_permitida(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    lote = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LVENC-BAJA",
        fecha_vencimiento=date.today() - timedelta(days=1),
        stock=10,
    )
    db.add(lote)
    db.flush()
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote.id, tipo="baja", motivo_baja="vencido"),
    )
    assert resp.status_code == 201


def test_baja_sin_motivo(cliente_tens: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id, tipo="baja"),
    )
    assert resp.status_code == 400
    data = resp.json()
    assert data["error"] == "DATO_INVALIDO"
    assert data.get("campo") == "motivoBaja"


def test_stock_insuficiente(cliente_tens: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id, cantidad=100),
    )
    assert resp.status_code == 409
    data = resp.json()
    assert data["error"] == "STOCK_INSUFICIENTE"
    assert data["detalle"]["stockLote"] == 20


def test_sin_stock(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    lote = Lote(
        producto_id=producto_insumo.id,
        codigo_lote="LSIN-STOCK",
        fecha_vencimiento=date.today() + timedelta(days=180),
        stock=0,
    )
    db.add(lote)
    db.flush()
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote.id),
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "SIN_STOCK"


def test_lote_no_encontrado(cliente_tens: TestClient) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(999999),
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "NO_ENCONTRADO"


def test_tipo_no_permitido(cliente_tm: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_tm.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id),
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "TIPO_NO_PERMITIDO"


def test_jefatura_sin_permiso(cliente_jefatura: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_jefatura.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id),
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "SIN_PERMISO"


def test_sin_sesion(client: TestClient, lote_insumo: Lote) -> None:
    resp = client.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id),
    )
    assert resp.status_code == 401


def test_cantidad_cero(cliente_tens: TestClient, lote_insumo: Lote) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json=_body_salida(lote_insumo.id, cantidad=0),
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"

"""
Pruebas de RF-12: ajustes de movimientos y GET /movimientos/recientes.
Cubre flujo normal, idempotencia (IND-02) y tabla de excepciones del SRS.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento


def _body_ajuste(
    *,
    cantidad_corregida: int = 15,
    motivo: str = "Se registró cantidad incorrecta en el sistema.",
    id_cliente: uuid.UUID | None = None,
) -> dict:
    return {
        "cantidadCorregida": cantidad_corregida,
        "motivo": motivo,
        "idCliente": str(id_cliente or uuid.uuid4()),
    }


# ---------------------------------------------------------------------------
# Flujo normal
# ---------------------------------------------------------------------------


def test_ajuste_entrada_reduce_stock(
    cliente_tens: TestClient,
    db: Session,
    movimiento_entrada_insumo: Movimiento,
    lote_insumo: Lote,
) -> None:
    resp = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(cantidad_corregida=15),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["movimientoOriginalId"] == movimiento_entrada_insumo.id
    assert data["variacionStock"] == -5  # 15 - 20
    assert data["stockLote"] == 15
    db.refresh(lote_insumo)
    assert lote_insumo.stock == 15


def test_ajuste_entrada_aumenta_stock(
    cliente_tens: TestClient,
    db: Session,
    movimiento_entrada_insumo: Movimiento,
    lote_insumo: Lote,
) -> None:
    resp = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(cantidad_corregida=25),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["variacionStock"] == 5  # 25 - 20
    db.refresh(lote_insumo)
    assert lote_insumo.stock == 25


def test_ajuste_uso_devuelve_stock(
    cliente_tens: TestClient,
    db: Session,
    movimiento_uso_insumo: Movimiento,
    lote_insumo: Lote,
) -> None:
    # uso original: cantidad=5, lote.stock=15 (20-5 aplicado en fixture)
    resp = cliente_tens.post(
        f"/api/movimientos/{movimiento_uso_insumo.id}/ajustes",
        json=_body_ajuste(cantidad_corregida=3),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["variacionStock"] == 2  # -(3 - 5) = +2
    db.refresh(lote_insumo)
    assert lote_insumo.stock == 17  # 15 + 2


# ---------------------------------------------------------------------------
# Idempotencia (IND-02)
# ---------------------------------------------------------------------------


def test_ajuste_idempotente(
    cliente_tens: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    id_cliente = uuid.uuid4()
    r1 = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(id_cliente=id_cliente),
    )
    assert r1.status_code == 201

    r2 = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(id_cliente=id_cliente),
    )
    assert r2.status_code == 200
    assert r1.json()["idMovimiento"] == r2.json()["idMovimiento"]


# ---------------------------------------------------------------------------
# Errores (tabla de excepciones RF-12)
# ---------------------------------------------------------------------------


def test_movimiento_ya_ajustado(
    cliente_tens: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    r1 = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(),
    )
    assert r1.status_code == 201
    ajuste_id = r1.json()["idMovimiento"]

    r2 = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(),
    )
    assert r2.status_code == 409
    data = r2.json()
    assert data["error"] == "MOVIMIENTO_YA_AJUSTADO"
    assert data["detalle"]["ajusteId"] == ajuste_id


def test_ajuste_de_ajuste_rechazado(
    cliente_tens: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    r1 = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(),
    )
    assert r1.status_code == 201
    ajuste_id = r1.json()["idMovimiento"]

    r2 = cliente_tens.post(
        f"/api/movimientos/{ajuste_id}/ajustes",
        json=_body_ajuste(),
    )
    assert r2.status_code == 409
    assert r2.json()["error"] == "MOVIMIENTO_YA_AJUSTADO"


def test_ajuste_deja_stock_negativo(
    cliente_tens: TestClient,
    lote_insumo: Lote,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    # Registrar un uso vía API para reducir el stock real del lote
    uso_resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json={
            "tipo": "uso",
            "loteId": lote_insumo.id,
            "cantidad": 15,
            "idCliente": str(uuid.uuid4()),
        },
    )
    assert uso_resp.status_code == 201
    # lote.stock = 5 ahora. Si ajustamos entrada de 20 a 0: variacion = -20, nuevo = -15 < 0
    resp = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(cantidad_corregida=0),
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "STOCK_INSUFICIENTE"


def test_ajuste_motivo_corto(
    cliente_tens: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    resp = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(motivo="corto"),
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_ajuste_cantidad_negativa(
    cliente_tens: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    resp = cliente_tens.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(cantidad_corregida=-1),
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_ajuste_movimiento_no_encontrado(cliente_tens: TestClient) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/999999/ajustes",
        json=_body_ajuste(),
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "NO_ENCONTRADO"


def test_ajuste_tipo_no_permitido(
    cliente_tm: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    resp = cliente_tm.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(),
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "TIPO_NO_PERMITIDO"


def test_ajuste_sin_sesion(
    client: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    resp = client.post(
        f"/api/movimientos/{movimiento_entrada_insumo.id}/ajustes",
        json=_body_ajuste(),
    )
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# GET /movimientos/recientes
# ---------------------------------------------------------------------------


def test_movimientos_recientes(
    cliente_tens: TestClient,
    movimiento_entrada_insumo: Movimiento,
) -> None:
    resp = cliente_tens.get("/api/movimientos/recientes")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert len(data["items"]) >= 1
    primer = data["items"][0]
    assert primer["tipo"] in ["entrada", "uso", "baja", "ajuste"]
    assert "producto" in primer
    assert "lote" in primer
    assert "cantidad" in primer
    assert "fechaHora" in primer


def test_movimientos_recientes_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/movimientos/recientes")
    assert resp.status_code == 401

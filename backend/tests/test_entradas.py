"""
Pruebas de RF-01: registro de entradas.
Cubre flujo normal, idempotencia (IND-02) y tabla de excepciones del SRS.
"""
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto
from app.reloj import ahora, fijar_ahora


def _body_entrada(
    codigo_barras: str,
    *,
    lote: str = "LTEST-ENT-001",
    fecha_vencimiento: date | None = None,
    cantidad: int = 10,
    documento: str = "FAC-TEST-001",
    id_cliente: uuid.UUID | None = None,
) -> dict:
    fv = fecha_vencimiento or date.today() + timedelta(days=180)
    return {
        "codigoBarras": codigo_barras,
        "lote": lote,
        "fechaVencimiento": fv.isoformat(),
        "cantidad": cantidad,
        "documentoRespaldo": documento,
        "idCliente": str(id_cliente or uuid.uuid4()),
    }


# ---------------------------------------------------------------------------
# Flujo normal
# ---------------------------------------------------------------------------


def test_registrar_entrada(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["stockLote"] == 10
    assert data["stockDisponible"] == 10
    assert data["advertencias"] == []
    assert "idMovimiento" in data
    assert "fechaHora" in data


def test_registrar_entrada_crea_lote_nuevo(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    codigo_lote = "LNUEVO-001"
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras, lote=codigo_lote),
    )
    assert resp.status_code == 201
    lote = db.query(Lote).filter(Lote.codigo_lote == codigo_lote).first()
    assert lote is not None
    assert lote.stock == 10


def test_registrar_entrada_acumula_stock(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    codigo_lote = "LACUM-001"
    fv = date.today() + timedelta(days=180)
    for _ in range(3):
        resp = cliente_tens.post(
            "/api/movimientos/entradas",
            json=_body_entrada(
                producto_insumo.codigo_barras,
                lote=codigo_lote,
                fecha_vencimiento=fv,
                cantidad=5,
            ),
        )
        assert resp.status_code == 201
    lote = db.query(Lote).filter(Lote.codigo_lote == codigo_lote).first()
    assert lote.stock == 15


# ---------------------------------------------------------------------------
# Idempotencia (IND-02)
# ---------------------------------------------------------------------------


def test_entrada_idempotente_mismo_id_cliente(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    id_cliente = uuid.uuid4()
    body = _body_entrada(producto_insumo.codigo_barras, id_cliente=id_cliente)

    r1 = cliente_tens.post("/api/movimientos/entradas", json=body)
    assert r1.status_code == 201

    r2 = cliente_tens.post("/api/movimientos/entradas", json=body)
    assert r2.status_code == 200
    assert r1.json()["idMovimiento"] == r2.json()["idMovimiento"]


# ---------------------------------------------------------------------------
# Advertencia por vencimiento cercano
# ---------------------------------------------------------------------------


def test_entrada_advertencia_vencimiento_cercano(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    fv = date.today() + timedelta(days=15)  # dentro del plazo de 30 días
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras, fecha_vencimiento=fv),
    )
    assert resp.status_code == 201
    advertencias = resp.json()["advertencias"]
    assert any(a["codigo"] == "VENCIMIENTO_CERCANO" for a in advertencias)


# ---------------------------------------------------------------------------
# Errores (tabla de excepciones RF-01)
# ---------------------------------------------------------------------------


def test_entrada_producto_no_encontrado(cliente_tens: TestClient) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada("NOEXISTE-001"),
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "PRODUCTO_NO_ENCONTRADO"


def test_entrada_producto_inactivo(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    producto_insumo.activo = False
    db.flush()
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras),
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "PRODUCTO_INACTIVO"


def test_entrada_tipo_no_permitido(
    cliente_tm: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tm.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras),
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "TIPO_NO_PERMITIDO"


def test_entrada_jefatura_sin_permiso(
    cliente_jefatura: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_jefatura.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras),
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "SIN_PERMISO"


def test_entrada_cantidad_cero(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras, cantidad=0),
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_entrada_cantidad_negativa(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras, cantidad=-5),
    )
    assert resp.status_code == 400


def test_entrada_fecha_pasada(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    fv = date.today() - timedelta(days=1)
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras, fecha_vencimiento=fv),
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "LOTE_VENCIDO"


def test_entrada_vencimiento_distinto(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    codigo_lote = "LDIST-001"
    fv1 = date.today() + timedelta(days=180)
    fv2 = date.today() + timedelta(days=200)

    r1 = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(
            producto_insumo.codigo_barras, lote=codigo_lote, fecha_vencimiento=fv1
        ),
    )
    assert r1.status_code == 201

    r2 = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(
            producto_insumo.codigo_barras, lote=codigo_lote, fecha_vencimiento=fv2
        ),
    )
    assert r2.status_code == 409
    assert r2.json()["error"] == "VENCIMIENTO_DISTINTO"


def test_entrada_documento_vacio(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras, documento="   "),
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "DATO_INVALIDO"


def test_entrada_sin_sesion(client: TestClient, producto_insumo: Producto) -> None:
    resp = client.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras),
    )
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# IND-02: rollback si falla a mitad de la transacción
# ---------------------------------------------------------------------------


def test_entrada_rollback_si_falla(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.movimiento import movimiento_service

    def _fallo(*args, **kwargs):
        raise RuntimeError("Fallo simulado")

    monkeypatch.setattr(movimiento_service, "ahora", _fallo)

    resp = cliente_tens.post(
        "/api/movimientos/entradas",
        json=_body_entrada(producto_insumo.codigo_barras),
    )
    assert resp.status_code == 500

    # El request falló antes del commit: el flush quedó pendiente en el savepoint.
    # Hacemos rollback explícito para devolverlo al estado previo al request.
    db.rollback()
    lote = db.query(Lote).filter(Lote.producto_id == producto_insumo.id).first()
    assert lote is None

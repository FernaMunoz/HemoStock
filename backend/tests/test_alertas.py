"""
Pruebas de RF-03: alertas de stock bajo, vencimiento y revisión diaria.
Cubre recálculo, GET /alertas y PATCH /alertas/{id}/revisada.
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.alerta.alerta_model import Alerta, TipoAlerta
from app.modules.alerta.alerta_service import _recalcular_para_producto
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto


def _config(db: Session, plazo: int = 30) -> Configuracion:
    config = db.query(Configuracion).filter(Configuracion.id == 1).first()
    if config is None:
        from datetime import time
        config = Configuracion(id=1, plazo_aviso_dias=plazo, hora_revision=time(7, 0))
        db.add(config)
    else:
        config.plazo_aviso_dias = plazo
    db.flush()
    return config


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
# Recálculo de alertas — stock bajo
# ---------------------------------------------------------------------------


def test_crea_alerta_stock_bajo(db: Session, producto_insumo: Producto) -> None:
    producto_insumo.stock_minimo = 20
    _agregar_lote(db, producto_insumo, codigo="LSB-001", dias=180, stock=5)
    _config(db)

    _recalcular_para_producto(db, producto_insumo, 30)

    alerta = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto_insumo.id,
            Alerta.tipo == TipoAlerta.stock_bajo,
            Alerta.activa == True,
        )
        .first()
    )
    assert alerta is not None


def test_cierra_alerta_stock_bajo_al_superarlo(
    db: Session, producto_insumo: Producto
) -> None:
    from app.reloj import ahora
    producto_insumo.stock_minimo = 5
    _agregar_lote(db, producto_insumo, codigo="LSB-002", dias=180, stock=20)

    # Crear alerta preexistente
    db.add(Alerta(
        tipo=TipoAlerta.stock_bajo,
        producto_id=producto_insumo.id,
        activa=True,
        creada_en=ahora(),
    ))
    db.flush()

    _recalcular_para_producto(db, producto_insumo, 30)

    alerta = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto_insumo.id,
            Alerta.tipo == TipoAlerta.stock_bajo,
            Alerta.activa == True,
        )
        .first()
    )
    assert alerta is None


def test_no_crea_stock_bajo_sin_minimo_configurado(
    db: Session, producto_insumo: Producto
) -> None:
    producto_insumo.stock_minimo = None
    _agregar_lote(db, producto_insumo, codigo="LSB-003", dias=180, stock=1)

    _recalcular_para_producto(db, producto_insumo, 30)

    count = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto_insumo.id,
            Alerta.tipo == TipoAlerta.stock_bajo,
        )
        .count()
    )
    assert count == 0


# ---------------------------------------------------------------------------
# Recálculo de alertas — vencimiento
# ---------------------------------------------------------------------------


def test_crea_alerta_proximo_vencimiento(
    db: Session, producto_insumo: Producto
) -> None:
    _agregar_lote(db, producto_insumo, codigo="LPV-001", dias=15, stock=10)

    _recalcular_para_producto(db, producto_insumo, plazo_aviso_dias=30)

    alerta = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto_insumo.id,
            Alerta.tipo == TipoAlerta.proximo_vencimiento,
            Alerta.activa == True,
        )
        .first()
    )
    assert alerta is not None


def test_crea_alerta_vencido(db: Session, producto_insumo: Producto) -> None:
    _agregar_lote(db, producto_insumo, codigo="LVE-001", dias=-1, stock=5)

    _recalcular_para_producto(db, producto_insumo, plazo_aviso_dias=30)

    alerta = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto_insumo.id,
            Alerta.tipo == TipoAlerta.vencido,
            Alerta.activa == True,
        )
        .first()
    )
    assert alerta is not None


def test_no_crea_alerta_lote_lejano(db: Session, producto_insumo: Producto) -> None:
    _agregar_lote(db, producto_insumo, codigo="LLE-001", dias=180, stock=10)

    _recalcular_para_producto(db, producto_insumo, plazo_aviso_dias=30)

    count = (
        db.query(Alerta)
        .filter(
            Alerta.producto_id == producto_insumo.id,
            Alerta.lote_id != None,
        )
        .count()
    )
    assert count == 0


def test_actualiza_proximo_a_vencido(db: Session, producto_insumo: Producto) -> None:
    from app.reloj import ahora
    lote = _agregar_lote(db, producto_insumo, codigo="LPV-002", dias=15, stock=10)

    # Crear alerta proximo_vencimiento preexistente
    db.add(Alerta(
        tipo=TipoAlerta.proximo_vencimiento,
        producto_id=producto_insumo.id,
        lote_id=lote.id,
        activa=True,
        creada_en=ahora(),
    ))
    db.flush()

    # Simular que el lote ya venció
    lote.fecha_vencimiento = date.today() - timedelta(days=1)
    db.flush()

    _recalcular_para_producto(db, producto_insumo, plazo_aviso_dias=30)

    alerta = (
        db.query(Alerta)
        .filter(
            Alerta.lote_id == lote.id,
            Alerta.activa == True,
        )
        .first()
    )
    assert alerta is not None
    assert alerta.tipo == TipoAlerta.vencido


def test_cierra_alerta_lote_sin_stock(db: Session, producto_insumo: Producto) -> None:
    from app.reloj import ahora
    lote = _agregar_lote(db, producto_insumo, codigo="LST-001", dias=-1, stock=0)

    db.add(Alerta(
        tipo=TipoAlerta.vencido,
        producto_id=producto_insumo.id,
        lote_id=lote.id,
        activa=True,
        creada_en=ahora(),
    ))
    db.flush()

    _recalcular_para_producto(db, producto_insumo, plazo_aviso_dias=30)

    alerta = (
        db.query(Alerta)
        .filter(Alerta.lote_id == lote.id, Alerta.activa == True)
        .first()
    )
    assert alerta is None


# ---------------------------------------------------------------------------
# GET /alertas
# ---------------------------------------------------------------------------


def test_get_alertas_autenticado(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from app.reloj import ahora
    lote = _agregar_lote(db, producto_insumo, codigo="LGET-001", dias=15, stock=10)
    db.add(Alerta(
        tipo=TipoAlerta.proximo_vencimiento,
        producto_id=producto_insumo.id,
        lote_id=lote.id,
        activa=True,
        creada_en=ahora(),
    ))
    db.flush()

    resp = cliente_tens.get("/api/alertas")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "resumen" in data
    assert "total" in data
    assert data["resumen"]["proximo_vencimiento"] >= 1


def test_get_alertas_tens_solo_insumos(
    cliente_tens: TestClient,
    cliente_tm: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
) -> None:
    from app.reloj import ahora
    lote_ins = _agregar_lote(db, producto_insumo, codigo="LROL-INS", dias=-1, stock=5)
    lote_rea = _agregar_lote(db, producto_reactivo, codigo="LROL-REA", dias=-1, stock=5)
    db.add(Alerta(tipo=TipoAlerta.vencido, producto_id=producto_insumo.id, lote_id=lote_ins.id, activa=True, creada_en=ahora()))
    db.add(Alerta(tipo=TipoAlerta.vencido, producto_id=producto_reactivo.id, lote_id=lote_rea.id, activa=True, creada_en=ahora()))
    db.flush()

    resp_tens = cliente_tens.get("/api/alertas")
    resp_tm = cliente_tm.get("/api/alertas")

    for item in resp_tens.json()["items"]:
        assert item["producto"]["tipo"] == "insumo"

    for item in resp_tm.json()["items"]:
        assert item["producto"]["tipo"] == "reactivo"


def test_get_alertas_jefatura_ve_todo(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
) -> None:
    from app.reloj import ahora
    lote_ins = _agregar_lote(db, producto_insumo, codigo="LJEF-INS", dias=-1, stock=5)
    lote_rea = _agregar_lote(db, producto_reactivo, codigo="LJEF-REA", dias=-1, stock=5)
    db.add(Alerta(tipo=TipoAlerta.vencido, producto_id=producto_insumo.id, lote_id=lote_ins.id, activa=True, creada_en=ahora()))
    db.add(Alerta(tipo=TipoAlerta.vencido, producto_id=producto_reactivo.id, lote_id=lote_rea.id, activa=True, creada_en=ahora()))
    db.flush()

    resp = cliente_jefatura.get("/api/alertas")
    assert resp.status_code == 200
    tipos_producto = {item["producto"]["tipo"] for item in resp.json()["items"]}
    assert "insumo" in tipos_producto
    assert "reactivo" in tipos_producto


def test_get_alertas_filtro_tipo(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from app.reloj import ahora
    lote = _agregar_lote(db, producto_insumo, codigo="LFIL-001", dias=-1, stock=5)
    db.add(Alerta(tipo=TipoAlerta.vencido, producto_id=producto_insumo.id, lote_id=lote.id, activa=True, creada_en=ahora()))
    db.flush()

    resp = cliente_tens.get("/api/alertas?tipo=vencido")
    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["tipo"] == "vencido"


def test_get_alertas_sin_sesion(client: TestClient) -> None:
    resp = client.get("/api/alertas")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# PATCH /alertas/{id}/revisada
# ---------------------------------------------------------------------------


def test_marcar_revisada(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from app.reloj import ahora
    lote = _agregar_lote(db, producto_insumo, codigo="LREV-001", dias=15, stock=10)
    alerta = Alerta(
        tipo=TipoAlerta.proximo_vencimiento,
        producto_id=producto_insumo.id,
        lote_id=lote.id,
        activa=True,
        creada_en=ahora(),
    )
    db.add(alerta)
    db.flush()

    resp = cliente_tens.patch(f"/api/alertas/{alerta.id}/revisada")
    assert resp.status_code == 200
    data = resp.json()
    assert data["revisadaPor"] is not None
    assert data["revisadaEn"] is not None
    assert data["activa"] is True  # marcar revisada no cierra la alerta


def test_marcar_revisada_no_encontrada(cliente_tens: TestClient) -> None:
    resp = cliente_tens.patch("/api/alertas/999999/revisada")
    assert resp.status_code == 404
    assert resp.json()["error"] == "NO_ENCONTRADO"


def test_marcar_revisada_tipo_no_permitido(
    cliente_tm: TestClient, db: Session, producto_insumo: Producto
) -> None:
    from app.reloj import ahora
    lote = _agregar_lote(db, producto_insumo, codigo="LREV-002", dias=15, stock=10)
    alerta = Alerta(
        tipo=TipoAlerta.proximo_vencimiento,
        producto_id=producto_insumo.id,
        lote_id=lote.id,
        activa=True,
        creada_en=ahora(),
    )
    db.add(alerta)
    db.flush()

    resp = cliente_tm.patch(f"/api/alertas/{alerta.id}/revisada")
    assert resp.status_code == 403
    assert resp.json()["error"] == "TIPO_NO_PERMITIDO"

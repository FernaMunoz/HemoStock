"""Rutas y filtros del contrato 1.1: RF-02, RF-03, RF-06, RF-08, RF-09 y RF-12."""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.alerta.alerta_model import Alerta, TipoAlerta
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.producto.producto_model import Producto
from app.modules.usuario.usuario_model import Usuario
from app.reloj import ahora, fecha_hoy


def _lote(db: Session, producto: Producto, codigo: str, dias: int, stock: int = 5) -> Lote:
    lote = Lote(
        producto_id=producto.id,
        codigo_lote=codigo,
        fecha_vencimiento=fecha_hoy() + timedelta(days=dias),
        stock=stock,
    )
    db.add(lote)
    db.flush()
    return lote


def _entradas(db: Session, lote: Lote, usuario: Usuario, cantidad: int = 1) -> list[Movimiento]:
    movimientos = [
        Movimiento(
            tipo=TipoMovimiento.entrada,
            lote_id=lote.id,
            cantidad=1,
            variacion_stock=1,
            usuario_id=usuario.id,
            fecha_hora=ahora() + timedelta(seconds=i),
            documento_respaldo="FAC-1",
            id_cliente=uuid.uuid4(),
        )
        for i in range(cantidad)
    ]
    db.add_all(movimientos)
    db.flush()
    return movimientos


def _ids(cliente: TestClient, filtros: str) -> list[int]:
    resp = cliente.get(f"/api/inventario?{filtros}")
    assert resp.status_code == 200, resp.text
    return [p["id"] for p in resp.json()["items"]]


# --- RF-08 -------------------------------------------------------------------


def test_muestra_todos_los_estados(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    _lote(db, producto_insumo, "L-VENC", -1)
    _lote(db, producto_insumo, "L-PRONTO", 10)  # 5 disponibles, mínimo 10
    esperado = ["vencido", "por_vencer", "stock_bajo"]

    item = cliente_tens.get("/api/inventario").json()["items"][0]
    assert (item["estado"], item["estados"]) == ("vencido", esperado)
    producto = cliente_tens.get(f"/api/productos?codigo={producto_insumo.codigo_barras}").json()
    assert (producto["estado"], producto["estados"]) == ("vencido", esperado)

    for estado in esperado:
        assert _ids(cliente_tens, f"estado={estado}") == [producto_insumo.id]
    assert _ids(cliente_tens, "estado=disponible") == []


def test_estado_disponible_va_solo(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    _lote(db, producto_insumo, "L-OK", 200, stock=50)
    assert cliente_tens.get("/api/inventario").json()["items"][0]["estados"] == ["disponible"]


def test_estado_no_valido(cliente_tens: TestClient) -> None:
    assert cliente_tens.get("/api/inventario?estado=otro").status_code == 400


def test_busca_por_codigo_de_lote(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
) -> None:
    _lote(db, producto_insumo, "ABC-777", 100)
    _lote(db, producto_reactivo, "XYZ-888", 100)
    _lote(db, producto_reactivo, "ABC-999", 100, stock=0)
    assert _ids(cliente_tens, "q=abc-") == [producto_insumo.id]


def test_filtra_por_vencimiento(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
) -> None:
    _lote(db, producto_insumo, "L-10", 10)
    _lote(db, producto_reactivo, "L-60", 60)
    hoy = fecha_hoy()

    def _dia(dias: int) -> date:
        return hoy + timedelta(days=dias)

    assert _ids(cliente_tens, f"venceHasta={_dia(10)}") == [producto_insumo.id]
    assert _ids(cliente_tens, f"venceDesde={_dia(11)}") == [producto_reactivo.id]
    assert _ids(cliente_tens, f"venceDesde={_dia(11)}&venceHasta={_dia(59)}") == []
    resp = cliente_tens.get(f"/api/inventario?venceDesde={_dia(5)}&venceHasta={_dia(1)}")
    assert (resp.status_code, resp.json()["error"]) == (400, "PERIODO_INVALIDO")


# --- RF-06 -------------------------------------------------------------------


def test_lista_y_reactiva_producto_inactivo(
    cliente_tens: TestClient, producto_insumo: Producto
) -> None:
    url = f"/api/productos/{producto_insumo.id}"
    cliente_tens.put(url, json={"activo": False})
    assert _ids(cliente_tens, "") == []
    assert _ids(cliente_tens, "activo=false") == [producto_insumo.id]
    assert cliente_tens.put(url, json={"activo": True}).status_code == 200
    assert _ids(cliente_tens, "") == [producto_insumo.id]


# --- RF-12 -------------------------------------------------------------------


def test_historial_del_producto_incluye_otros_usuarios(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_jefatura: Usuario,
) -> None:
    lote = _lote(db, producto_insumo, "L-HIST", 100, stock=21)
    movimientos = _entradas(db, lote, usuario_jefatura, cantidad=21)
    url = f"/api/productos/{producto_insumo.id}/movimientos"

    primera = cliente_tens.get(url).json()
    assert (primera["total"], len(primera["items"])) == (21, 20)
    assert primera["items"][0]["id"] == movimientos[-1].id  # el más reciente primero
    assert primera["items"][0]["stockLote"] == 21

    mas_antiguo = cliente_tens.get(f"{url}?pagina=2").json()["items"]
    assert [m["id"] for m in mas_antiguo] == [movimientos[0].id]
    ajuste = cliente_tens.post(
        f"/api/movimientos/{mas_antiguo[0]['id']}/ajustes",
        json={
            "cantidadCorregida": 0,
            "motivo": "Se registró dos veces.",
            "idCliente": str(uuid.uuid4()),
        },
    )
    assert ajuste.status_code == 201


def test_historial_del_producto_permisos(
    cliente_tens: TestClient, producto_reactivo: Producto
) -> None:
    resp = cliente_tens.get(f"/api/productos/{producto_reactivo.id}/movimientos")
    assert (resp.status_code, resp.json()["error"]) == (403, "TIPO_NO_PERMITIDO")
    assert cliente_tens.get("/api/productos/999999/movimientos").status_code == 404


def test_historial_del_producto_rechaza_jefatura_y_sin_sesion(
    cliente_jefatura: TestClient, producto_insumo: Producto
) -> None:
    url = f"/api/productos/{producto_insumo.id}/movimientos"
    assert cliente_jefatura.get(url).json()["error"] == "SIN_PERMISO"
    cliente_jefatura.cookies.clear()
    assert cliente_jefatura.get(url).status_code == 401


# --- RF-09 y RF-02 -----------------------------------------------------------


def test_historial_por_codigo_de_lote(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens: Usuario,
) -> None:
    buscado = _entradas(db, _lote(db, producto_insumo, "Lote-A1", 100), usuario_tens)[0]
    _entradas(db, _lote(db, producto_insumo, "Lote-A10", 100), usuario_tens)
    resp = cliente_jefatura.get("/api/movimientos?codigoLote=LOTE-a1").json()
    assert [m["id"] for m in resp["items"]] == [buscado.id]
    assert cliente_jefatura.get("/api/movimientos?codigoLote=NO").json()["total"] == 0


def test_comentario_de_la_baja_es_visible(
    cliente_tens: TestClient, lote_insumo: Lote, producto_insumo: Producto
) -> None:
    cliente_tens.post(
        "/api/movimientos/salidas",
        json={
            "tipo": "baja",
            "loteId": lote_insumo.id,
            "cantidad": 1,
            "motivoBaja": "danado",
            "comentario": "Caja mojada",
            "idCliente": str(uuid.uuid4()),
        },
    )
    for url in ("/api/movimientos/recientes", f"/api/productos/{producto_insumo.id}/movimientos"):
        item = cliente_tens.get(url).json()["items"][0]
        assert (item["motivo"], item["comentario"]) == ("danado", "Caja mojada")


# --- RF-03 -------------------------------------------------------------------


@pytest.mark.parametrize("tipo", ["insumo", "reactivo"])
def test_jefatura_filtra_alertas_por_tipo_de_producto(
    cliente_jefatura: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
    tipo: str,
) -> None:
    for producto in (producto_insumo, producto_reactivo):
        db.add(
            Alerta(
                tipo=TipoAlerta.stock_bajo,
                producto_id=producto.id,
                activa=True,
                creada_en=ahora(),
            )
        )
    db.flush()
    datos = cliente_jefatura.get(f"/api/alertas?tipoProducto={tipo}").json()
    assert [a["producto"]["tipo"] for a in datos["items"]] == [tipo]
    assert datos["total"] == 1
    assert datos["resumen"]["stock_bajo"] == 2  # el resumen no aplica filtros

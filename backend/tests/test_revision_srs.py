"""Diferencias con el SRS encontradas en la segunda revisión (02/01/2027)."""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.alerta.alerta_model import Alerta
from app.modules.alerta.alerta_service import _recalcular_para_producto
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento, TipoMovimiento
from app.modules.producto.producto_model import Producto
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.modules.usuario.usuario_model import Usuario
from app.reloj import ahora, fecha_hoy


def _ajuste(cantidad: int) -> dict:
    return {
        "cantidadCorregida": cantidad,
        "motivo": "Corrección de prueba.",
        "idCliente": str(uuid.uuid4()),
    }


# --- RF-03 y RF-06: productos desactivados -----------------------------------


def test_desactivar_cierra_las_alertas(db: Session, producto_insumo: Producto) -> None:
    def _activas() -> int:
        return db.query(Alerta).filter(Alerta.activa.is_(True)).count()

    _recalcular_para_producto(db, producto_insumo, 30)
    db.flush()
    assert _activas() == 1  # stock bajo: sin lotes y mínimo 10

    producto_insumo.activo = False
    _recalcular_para_producto(db, producto_insumo, 30)
    assert _activas() == 0
    assert db.query(Alerta).one().cerrada_en is not None

    producto_insumo.activo = True
    _recalcular_para_producto(db, producto_insumo, 30)
    db.flush()
    assert _activas() == 1


def test_desactivar_recalcula_las_alertas(
    cliente_tens: TestClient, producto_insumo: Producto, monkeypatch: pytest.MonkeyPatch
) -> None:
    llamadas: list[str] = []
    monkeypatch.setattr(
        "app.modules.producto.producto_router.recalcular_alertas_producto", llamadas.append
    )
    url = f"/api/productos/{producto_insumo.id}"
    cliente_tens.put(url, json={"nombre": "Otro"})
    assert llamadas == []
    cliente_tens.put(url, json={"activo": False})
    assert llamadas == [producto_insumo.codigo_barras]


# --- RF-12 -------------------------------------------------------------------


def test_no_ajusta_producto_desactivado(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    lote_insumo: Lote,
    movimiento_uso_insumo: Movimiento,
) -> None:
    lote_insumo.stock = 0
    producto_insumo.activo = False
    db.flush()
    url = f"/api/movimientos/{movimiento_uso_insumo.id}/ajustes"
    resp = cliente_tens.post(url, json=_ajuste(1))
    assert (resp.status_code, resp.json()["error"]) == (409, "PRODUCTO_INACTIVO")
    db.refresh(lote_insumo)
    assert lote_insumo.stock == 0


def test_ajustar_un_ajuste_indica_cual(
    cliente_tens: TestClient, movimiento_uso_insumo: Movimiento
) -> None:
    url = "/api/movimientos/{}/ajustes"
    ajuste = cliente_tens.post(url.format(movimiento_uso_insumo.id), json=_ajuste(1)).json()
    resp = cliente_tens.post(url.format(ajuste["idMovimiento"]), json=_ajuste(1))
    assert resp.json()["detalle"] == {"ajusteId": ajuste["idMovimiento"]}


# --- RF-10 -------------------------------------------------------------------


def test_bajo_minimo_respeta_los_filtros(
    cliente_jefatura: TestClient, producto_insumo: Producto, producto_reactivo: Producto
) -> None:
    producto_reactivo.stock_minimo = None
    hoy = fecha_hoy()

    def _bajo_minimo(filtro: str) -> int:
        url = f"/api/reportes/consumo?desde={hoy}&hasta={hoy}{filtro}"
        return cliente_jefatura.get(url).json()["indicadores"]["productosBajoMinimo"]

    assert _bajo_minimo("") == 1
    assert _bajo_minimo("&tipo=insumo") == 1
    assert _bajo_minimo("&tipo=reactivo") == 0
    assert _bajo_minimo(f"&producto={producto_reactivo.id}") == 0


def test_consumo_negativo_por_ajuste_de_otro_periodo(
    cliente_jefatura: TestClient,
    db: Session,
    lote_insumo: Lote,
    usuario_tens: Usuario,
) -> None:
    def _mov(tipo: TipoMovimiento, cantidad: int, variacion: int, dias: int, **extra: int):
        mov = Movimiento(
            tipo=tipo,
            lote_id=lote_insumo.id,
            cantidad=cantidad,
            variacion_stock=variacion,
            usuario_id=usuario_tens.id,
            fecha_hora=ahora() - timedelta(days=dias),
            id_cliente=uuid.uuid4(),
            **extra,
        )
        db.add(mov)
        db.flush()
        return mov

    uso = _mov(TipoMovimiento.uso, 5, -5, dias=40)
    _mov(TipoMovimiento.ajuste, 2, 3, dias=0, movimiento_original_id=uso.id)
    hoy = fecha_hoy()

    def _consumo(desde) -> int:
        url = f"/api/reportes/consumo?desde={desde}&hasta={hoy}"
        return cliente_jefatura.get(url).json()["productos"][0]["consumo"]

    assert _consumo(hoy) == -3
    assert _consumo(hoy - timedelta(days=60)) == 2


# --- RF-01 -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("campo", "valor", "codigo"),
    [
        ("lote", "###", 400),
        ("lote", "---", 400),
        ("documentoRespaldo", "???", 400),
        ("lote", "L2026-0417", 201),
        ("documentoRespaldo", "Guía 55/821.A", 201),
    ],
)
def test_lote_y_documento_alfanumericos(
    cliente_tens: TestClient, producto_insumo: Producto, campo: str, valor: str, codigo: int
) -> None:
    cuerpo = {
        "codigoBarras": producto_insumo.codigo_barras,
        "lote": "L-1",
        "fechaVencimiento": str(fecha_hoy() + timedelta(days=90)),
        "cantidad": 1,
        "documentoRespaldo": "FAC-1",
        "idCliente": str(uuid.uuid4()),
        campo: valor,
    }
    resp = cliente_tens.post("/api/movimientos/entradas", json=cuerpo)
    assert resp.status_code == codigo
    if codigo == 400:
        assert resp.json()["campo"] == campo
        assert "letras" in resp.json()["mensaje"]


# --- Mensajes de RF-02 y RF-04 ------------------------------------------------


def test_sin_stock_avisa_de_posible_diferencia(
    cliente_tens: TestClient, db: Session, lote_insumo: Lote
) -> None:
    lote_insumo.stock = 0
    db.flush()
    cuerpo = {"loteId": lote_insumo.id, "cantidad": 1, "idCliente": str(uuid.uuid4())}
    resp = cliente_tens.post("/api/movimientos/salidas", json=cuerpo).json()
    assert resp["error"] == "SIN_STOCK"
    assert "stock físico" in resp["mensaje"]


def test_mensajes_de_ingreso(client: TestClient, db: Session, usuario_tens: Usuario) -> None:
    def _mensaje(**cuerpo: str) -> str:
        return client.post("/api/auth/login", json=cuerpo).json()["mensaje"]

    assert _mensaje(idTarjeta="NO-EXISTE").startswith("Tarjeta no reconocida")
    usuario_tens.activo = False
    db.flush()
    esperado = "Usuario inactivo, contacte a la jefatura del servicio."
    assert _mensaje(idTarjeta=usuario_tens.id_tarjeta) == esperado
    assert _mensaje(nombreUsuario=usuario_tens.nombre_usuario, contrasena="x") == esperado


# --- RF-07 -------------------------------------------------------------------


def test_quitar_tarjeta(
    cliente_jefatura: TestClient, db: Session, usuario_tens: Usuario
) -> None:
    url = f"/api/usuarios/{usuario_tens.id}"
    assert cliente_jefatura.put(url, json={"activo": True}).json()["tieneTarjeta"] is True
    assert cliente_jefatura.put(url, json={"idTarjeta": None}).json()["tieneTarjeta"] is False
    registro = db.query(RegistroActividad).order_by(RegistroActividad.id.desc()).first()
    assert registro.detalle["cambio_tarjeta"] is True


# --- RF-08 -------------------------------------------------------------------


def test_ordena_por_cualquier_columna(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    producto_reactivo: Producto,
) -> None:
    producto_reactivo.stock_minimo = None
    for producto, dias, stock in ((producto_insumo, 100, 50), (producto_reactivo, 10, 5)):
        db.add(
            Lote(
                producto_id=producto.id,
                codigo_lote="L-1",
                fecha_vencimiento=fecha_hoy() + timedelta(days=dias),
                stock=stock,
            )
        )
    db.flush()

    def _orden(orden: str) -> list[str]:
        datos = cliente_tens.get(f"/api/inventario?orden={orden}").json()
        return [p["tipo"][0] for p in datos["items"]]

    for columna in ("nombre", "tipo"):
        assert _orden(columna) == ["i", "r"]
        assert _orden(f"-{columna}") == ["r", "i"]
    for columna in ("stockDisponible", "proximoVencimiento", "estado"):
        assert _orden(columna) == ["r", "i"]
        assert _orden(f"-{columna}") == ["i", "r"]
    # El reactivo no tiene mínimo configurado: va al final en ambos sentidos
    assert _orden("stockMinimo") == _orden("-stockMinimo") == ["i", "r"]


def test_orden_no_valido(cliente_tens: TestClient) -> None:
    resp = cliente_tens.get("/api/inventario?orden=otro")
    assert (resp.status_code, resp.json()["campo"]) == (400, "orden")

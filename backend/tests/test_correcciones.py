"""Casos del SRS que no tenían prueba: vencimiento hoy, auditoría, mensajes y filtros."""

from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app import jobs
from app.modules.lote.lote_model import Lote
from app.modules.producto.producto_model import Producto
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.modules.usuario.usuario_model import Usuario
from app.reloj import fecha_hoy


def _lote(db: Session, producto: Producto, codigo: str, dias: int) -> Lote:
    lote = Lote(
        producto_id=producto.id,
        codigo_lote=codigo,
        fecha_vencimiento=fecha_hoy() + timedelta(days=dias),
        stock=5,
    )
    db.add(lote)
    db.flush()
    return lote


def _ultimo_registro(db: Session, accion: str) -> RegistroActividad:
    return (
        db.query(RegistroActividad)
        .filter(RegistroActividad.accion == accion)
        .order_by(RegistroActividad.id.desc())
        .first()
    )


# --- Un lote que vence hoy está vencido en todas las rutas (RF-03) ------------


def test_lote_que_vence_hoy(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    _lote(db, producto_insumo, "L-HOY", 0)
    vigente = _lote(db, producto_insumo, "L-VIGENTE", 90)
    url = f"/api/productos/{producto_insumo.id}/lotes"

    datos = cliente_tens.get(url).json()
    assert [(x["codigoLote"], x["sugerido"]) for x in datos["lotes"]] == [("L-VIGENTE", True)]
    assert datos["producto"]["stockDisponible"] == 5

    todos = cliente_tens.get(f"{url}?incluirVencidos=true").json()["lotes"]
    assert [(x["estado"], x["sugerido"]) for x in todos] == [
        ("vencido", False),
        ("disponible", True),
    ]

    resp = cliente_tens.post(
        "/api/movimientos/salidas",
        json={
            "loteId": vigente.id,
            "cantidad": 1,
            "idCliente": "00000000-0000-4000-8000-000000000001",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["advertencias"] == []
    assert resp.json()["stockDisponible"] == 4


def test_no_desactiva_producto_con_stock_vencido(
    cliente_tens: TestClient, db: Session, producto_insumo: Producto
) -> None:
    _lote(db, producto_insumo, "L-VENCIDO", -3)
    resp = cliente_tens.put(f"/api/productos/{producto_insumo.id}", json={"activo": False})
    assert resp.status_code == 409
    assert resp.json()["error"] == "PRODUCTO_CON_STOCK"


# --- Auditoría (RNF-01) ------------------------------------------------------


def test_auditoria_usuarios_sin_credenciales(cliente_jefatura: TestClient, db: Session) -> None:
    nuevo = {
        "nombreCompleto": "Persona Nueva",
        "nombreUsuario": "nueva1",
        "contrasena": "secreta-123",
        "rol": "tens",
        "idTarjeta": "TARJ-SECRETA",
    }
    creado = cliente_jefatura.post("/api/usuarios", json=nuevo).json()
    cliente_jefatura.put(
        f"/api/usuarios/{creado['id']}",
        json={"activo": False, "contrasena": "otra-secreta", "idTarjeta": "TARJ-SECRETA-2"},
    )
    assert _ultimo_registro(db, "usuario_creado").detalle["usuario_id"] == creado["id"]
    cambio = _ultimo_registro(db, "usuario_actualizado").detalle
    assert cambio["cambios"] == {"activo": False}
    assert cambio["cambio_contrasena"] is True
    assert "secreta" not in str(cambio).lower()


def test_auditoria_productos_y_parametros(
    cliente_tens: TestClient,
    db: Session,
    producto_insumo: Producto,
    usuario_tens: Usuario,
) -> None:
    cliente_tens.post(
        "/api/productos", json={"codigoBarras": "AUD-1", "nombre": "X", "unidadMedida": "caja"}
    )
    cliente_tens.put(f"/api/productos/{producto_insumo.id}", json={"nombre": "Otro"})
    assert _ultimo_registro(db, "producto_creado").usuario_id == usuario_tens.id
    assert _ultimo_registro(db, "producto_actualizado").detalle["cambios"] == {"nombre": "Otro"}


def test_auditoria_parametros(
    cliente_jefatura: TestClient, db: Session, producto_insumo: Producto
) -> None:
    cliente_jefatura.put(
        f"/api/productos/{producto_insumo.id}/stock-minimo", json={"stockMinimo": 7}
    )
    cliente_jefatura.put("/api/configuracion", json={"plazoAvisoDias": 45})
    detalle = _ultimo_registro(db, "stock_minimo_actualizado").detalle
    assert (detalle["anterior"], detalle["nuevo"]) == (10, 7)
    assert _ultimo_registro(db, "configuracion_actualizada").detalle == {"plazo_aviso_dias": 45}


# --- Configuración (RF-11) ---------------------------------------------------


@pytest.mark.parametrize("hora", ["99:99", "24:00", "12:60"])
def test_hora_inexistente(cliente_jefatura: TestClient, hora: str) -> None:
    resp = cliente_jefatura.put("/api/configuracion", json={"horaRevision": hora})
    assert resp.status_code == 400
    assert resp.json()["campo"] == "horaRevision"


def test_reprogramar_revision_sin_reiniciar(monkeypatch: pytest.MonkeyPatch) -> None:
    from apscheduler.schedulers.background import BackgroundScheduler

    programador = BackgroundScheduler(timezone="America/Santiago")
    programador.add_job(lambda: None, "cron", hour=7, minute=0, id="revision_diaria")
    programador.start(paused=True)
    monkeypatch.setattr(jobs, "_scheduler", programador)
    try:
        jobs.reprogramar_revision("06:30")
        proxima = programador.get_job("revision_diaria").next_run_time
        assert (proxima.hour, proxima.minute) == (6, 30)
    finally:
        programador.shutdown(wait=False)


# --- Mensajes de validación --------------------------------------------------


@pytest.mark.parametrize(
    ("cuerpo", "campo", "texto"),
    [
        ({"plazoAvisoDias": 181}, "plazoAvisoDias", "entre 1 y 180"),
        ({"plazoAvisoDias": "abc"}, "plazoAvisoDias", "número entero"),
    ],
)
def test_mensaje_indica_el_motivo(
    cliente_jefatura: TestClient, cuerpo: dict, campo: str, texto: str
) -> None:
    datos = cliente_jefatura.put("/api/configuracion", json=cuerpo).json()
    assert datos["campo"] == campo
    assert texto in datos["mensaje"]


def test_mensajes_de_usuario(cliente_jefatura: TestClient, usuario_tens: Usuario) -> None:
    base = {
        "nombreCompleto": "Persona",
        "nombreUsuario": "persona1",
        "contrasena": "hemostock123",
        "rol": "tens",
    }

    def _mensaje(**cambios: str) -> str:
        return cliente_jefatura.post("/api/usuarios", json={**base, **cambios}).json()["mensaje"]

    assert "8 caracteres" in _mensaje(contrasena="corta")
    assert "120 caracteres" in _mensaje(nombreCompleto="a" * 121)
    assert usuario_tens.nombre_completo in _mensaje(nombreUsuario=usuario_tens.nombre_usuario)
    assert usuario_tens.nombre_completo in _mensaje(idTarjeta=usuario_tens.id_tarjeta)


# --- Filtros en el encabezado del reporte (RF-10) ----------------------------


def test_xlsx_muestra_filtros(
    cliente_jefatura: TestClient, producto_insumo: Producto, usuario_tens: Usuario
) -> None:
    url = "/api/reportes/consumo?desde=2026-01-01&hasta=2026-12-31&formato=xlsx"
    resp = cliente_jefatura.get(
        f"{url}&tipo=insumo&producto={producto_insumo.id}&usuario={usuario_tens.id}"
    )
    celdas = [c.value for c in load_workbook(BytesIO(resp.content)).active["A"]]
    assert (
        f"Filtros: tipo: insumo, producto: {producto_insumo.nombre}, "
        f"funcionario: {usuario_tens.nombre_completo}"
    ) in celdas
    sin_filtros = load_workbook(BytesIO(cliente_jefatura.get(url).content)).active
    assert sin_filtros["A3"].value == "Filtros: ninguno"

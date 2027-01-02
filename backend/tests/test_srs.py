"""
Revisión del SRS (rev. 2.7), requisito por requisito.

Recorre la API como lo haría cada rol, con una sesión de BD por solicitud. Sirve como
comprobación antes de cada entrega:  pytest tests/test_srs.py -v
"""

import uuid
from collections.abc import Generator
from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from openpyxl import load_workbook
from sqlalchemy import func
from sqlalchemy.orm import Session, sessionmaker

from app.jobs import _revisar_diaria
from app.main import app
from app.modules.auth.auth_service import obtener_config
from app.modules.lote.lote_model import Lote
from app.modules.movimiento.movimiento_model import Movimiento
from app.modules.registro_actividad.registro_actividad_model import RegistroActividad
from app.modules.usuario.usuario_model import RolUsuario
from app.reloj import ahora, fecha_hoy, fijar_ahora
from tests.conftest import _crear_usuario, test_engine

CLAVE = "hemostock123"


def dia(dias: int) -> str:
    return str(fecha_hoy() + timedelta(days=dias))


def entrar(**cuerpo: str) -> tuple[TestClient, Response]:
    cliente = TestClient(app, raise_server_exceptions=False)
    return cliente, cliente.post("/api/auth/login", json=cuerpo)


def es_error(resp: Response, estado: int, codigo: str, campo: str | None = None) -> bool:
    datos = resp.json()
    assert (resp.status_code, datos["error"], datos.get("campo", campo)) == (
        estado,
        codigo,
        campo if campo else datos.get("campo"),
    ), resp.text
    return True


class Servicio:
    """Un cliente por rol y atajos para registrar movimientos."""

    def __init__(self) -> None:
        self.tens, _ = entrar(nombreUsuario="real_tens", contrasena=CLAVE)
        self.tm, _ = entrar(nombreUsuario="real_tm", contrasena=CLAVE)
        self.jefatura, _ = entrar(nombreUsuario="real_jefa", contrasena=CLAVE)
        self.insumo = self.tens.get("/api/productos?codigo=REAL-INS").json()["id"]

    def entrada(self, cliente: TestClient | None = None, **cambios: object) -> Response:
        cuerpo = {
            "codigoBarras": "REAL-INS",
            "lote": "E1",
            "fechaVencimiento": dia(200),
            "cantidad": 10,
            "documentoRespaldo": "FAC-1",
            "idCliente": str(uuid.uuid4()),
            **cambios,
        }
        return (cliente or self.tens).post("/api/movimientos/entradas", json=cuerpo)

    def salida(self, codigo_lote: str, cliente: TestClient | None = None, **cambios: object):
        with Session(test_engine) as s:
            lote_id = s.query(Lote.id).filter(Lote.codigo_lote == codigo_lote).scalar()
        cuerpo = {
            "loteId": lote_id,
            "cantidad": 1,
            "idCliente": str(uuid.uuid4()),
            **cambios,
        }
        return (cliente or self.tens).post("/api/movimientos/salidas", json=cuerpo)

    def ajuste(self, movimiento: Response, cantidad: int, motivo: str = "Error al digitar."):
        return self.tens.post(
            f"/api/movimientos/{movimiento.json()['idMovimiento']}/ajustes",
            json={
                "cantidadCorregida": cantidad,
                "motivo": motivo,
                "idCliente": str(uuid.uuid4()),
            },
        )

    def alertas(self, filtros: str = "", cliente: TestClient | None = None) -> dict:
        return (cliente or self.jefatura).get(f"/api/alertas?{filtros}").json()

    def lote_vencido(self, codigo: str = "VENC", stock: int = 4) -> None:
        with Session(test_engine) as s:
            s.add(
                Lote(
                    producto_id=self.insumo,
                    codigo_lote=codigo,
                    fecha_vencimiento=fecha_hoy() - timedelta(days=1),
                    stock=stock,
                )
            )
            s.commit()


@pytest.fixture
def sv(bd_real: None, monkeypatch: pytest.MonkeyPatch) -> Generator[Servicio, None, None]:
    # El recálculo de alertas abre su propia sesión: aquí, sobre la base de prueba
    monkeypatch.setattr("app.db.SessionLocal", sessionmaker(bind=test_engine, autoflush=False))
    with Session(test_engine) as s:
        _crear_usuario(s, "real_jefa", RolUsuario.jefatura, "TARJ-REAL-03")
        _crear_usuario(s, "real_otro", RolUsuario.tens, "TARJ-REAL-04")
        obtener_config(s)
        s.commit()
    yield Servicio()


# --- RF-01 Registrar entrada --------------------------------------------------


def test_rf01_entrada(sv: Servicio) -> None:
    assert sv.entrada().json()["stockLote"] == 10
    assert sv.entrada(cantidad=5).json()["stockLote"] == 15
    assert sv.entrada(lote="C30", fechaVencimiento=dia(30)).json()["advertencias"]
    assert not sv.entrada(lote="C31", fechaVencimiento=dia(31)).json()["advertencias"]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("cantidad", 0),
        ("cantidad", -1),
        ("cantidad", "x"),
        ("cantidad", 1.5),
        ("lote", ""),
        ("documentoRespaldo", " "),
        ("fechaVencimiento", "31/12/2030"),
    ],
)
def test_rf01_datos_invalidos(sv: Servicio, campo: str, valor: object) -> None:
    assert es_error(sv.entrada(**{campo: valor}), 400, "DATO_INVALIDO", campo)


def test_rf01_excepciones(sv: Servicio) -> None:
    for dias in (-1, 0):
        es_error(sv.entrada(fechaVencimiento=dia(dias)), 409, "LOTE_VENCIDO")
    es_error(sv.entrada(codigoBarras="NO-EXISTE"), 404, "PRODUCTO_NO_ENCONTRADO")
    es_error(sv.entrada(TestClient(app)), 401, "NO_AUTENTICADO")
    es_error(sv.entrada(sv.jefatura), 403, "SIN_PERMISO")
    ajeno = sv.entrada(sv.tm)
    es_error(ajeno, 403, "TIPO_NO_PERMITIDO")
    assert "TENS" in ajeno.json()["mensaje"]  # informa qué rol puede hacerlo


# --- RF-02 Registrar salida ---------------------------------------------------


def test_rf02_salida(sv: Servicio) -> None:
    sv.entrada(lote="PRONTO", fechaVencimiento=dia(40))
    lotes = sv.tens.get(f"/api/productos/{sv.insumo}/lotes").json()["lotes"]
    assert [(x["codigoLote"], x["sugerido"]) for x in lotes] == [
        ("PRONTO", True),
        ("L-REAL-INS", False),
    ]
    uso = sv.salida("PRONTO").json()
    assert (uso["stockLote"], uso["advertencias"]) == (9, [])
    assert sv.salida("L-REAL-INS").json()["advertencias"][0]["codigo"] == "LOTE_NO_SUGERIDO"


def test_rf02_excepciones(sv: Servicio) -> None:
    exceso = sv.salida("L-REAL-INS", cantidad=99)
    es_error(exceso, 409, "STOCK_INSUFICIENTE", "cantidad")
    assert "5 disponibles" in exceso.json()["mensaje"]
    es_error(sv.salida("L-REAL-INS", tipo="baja"), 400, "DATO_INVALIDO", "motivoBaja")
    sv.lote_vencido()
    es_error(sv.salida("VENC"), 409, "LOTE_VENCIDO")
    assert sv.salida("VENC", tipo="baja", motivoBaja="vencido").status_code == 201


def test_rf02_cantidad_por_defecto(sv: Servicio) -> None:
    with Session(test_engine) as s:
        lote_id = s.query(Lote.id).filter(Lote.codigo_lote == "L-REAL-INS").scalar()
    cuerpo = {"loteId": lote_id, "idCliente": str(uuid.uuid4())}
    assert sv.tens.post("/api/movimientos/salidas", json=cuerpo).json()["stockLote"] == 4


def test_rf02_mismo_vencimiento_no_advierte(sv: Servicio) -> None:
    for codigo in ("A", "B"):
        sv.entrada(lote=codigo, fechaVencimiento=dia(40))
        assert sv.salida(codigo).json()["advertencias"] == []



# --- RF-03 Alertas --------------------------------------------------------------


def test_rf03_vencimientos(sv: Servicio) -> None:
    sv.lote_vencido()
    sv.entrada(lote="PRONTO", fechaVencimiento=dia(10))
    _revisar_diaria()
    _revisar_diaria()  # no duplica
    assert sv.alertas()["resumen"] == {"stock_bajo": 0, "proximo_vencimiento": 1, "vencido": 1}
    assert sv.alertas(cliente=sv.tm)["total"] == 0

    alerta = sv.alertas("tipo=vencido")["items"][0]
    assert (alerta["lote"]["stock"], alerta["diasRestantes"]) == (4, -1)
    revisada = sv.tens.patch(f"/api/alertas/{alerta['id']}/revisada").json()
    assert revisada["activa"] and revisada["revisadaPor"] and revisada["revisadaEn"]
    assert sv.tens.delete(f"/api/alertas/{alerta['id']}").status_code in (404, 405)

    sv.salida("VENC", cantidad=4, tipo="baja", motivoBaja="vencido")
    assert sv.alertas("tipo=vencido")["total"] == 0
    assert sv.alertas("tipo=vencido&activa=false")["items"][0]["cerradaEn"]


def test_rf03_stock_bajo(sv: Servicio) -> None:
    sv.jefatura.put(f"/api/productos/{sv.insumo}/stock-minimo", json={"stockMinimo": 5})
    assert sv.alertas("tipo=stock_bajo")["total"] == 1  # igual al mínimo también avisa
    sv.entrada(cantidad=1)
    assert sv.alertas("tipo=stock_bajo")["total"] == 0


def test_rf03_alerta_revisada_que_vence(sv: Servicio) -> None:
    sv.entrada(lote="PRONTO", fechaVencimiento=dia(5))
    alerta = sv.alertas()["items"][0]
    assert sv.tens.patch(f"/api/alertas/{alerta['id']}/revisada").json()["revisadaPor"]
    _revisar_diaria()
    assert sv.alertas()["items"][0]["revisadaPor"]  # mientras no venza, sigue revisada

    fijar_ahora(ahora() + timedelta(days=6))
    _revisar_diaria()
    jefatura, _ = entrar(nombreUsuario="real_jefa", contrasena=CLAVE)
    vencida = sv.alertas(cliente=jefatura)["items"][0]
    assert (vencida["id"], vencida["tipo"]) == (alerta["id"], "vencido")
    assert (vencida["revisadaPor"], vencida["revisadaEn"]) == (None, None)
    with Session(test_engine) as s:  # queda constancia de la revisión anterior
        registro = s.query(RegistroActividad).filter_by(accion="alerta_revision_reiniciada").one()
        assert registro.detalle["alerta_id"] == alerta["id"] and registro.detalle["revisada_por"]


def test_rf03_ordena_alertas(sv: Servicio) -> None:
    sv.lote_vencido("M", stock=4)
    sv.entrada(lote="Z", fechaVencimiento=dia(10), cantidad=1)
    sv.entrada(lote="A", fechaVencimiento=dia(20), cantidad=9)
    sv.jefatura.put(f"/api/productos/{sv.insumo}/stock-minimo", json={"stockMinimo": 100})

    def _lotes(orden: str) -> list[str | None]:
        items = sv.alertas(f"orden={orden}")["items"]
        return [a["lote"]["codigoLote"] if a["lote"] else None for a in items]

    assert _lotes("lote") == ["A", "M", "Z", None]
    assert _lotes("-lote") == ["Z", "M", "A", None]  # sin el dato, siempre al final
    assert _lotes("diasRestantes") == ["M", "Z", "A", None]
    assert _lotes("-stockLote") == ["A", "M", "Z", None]
    assert _lotes("tipo")[0] == "M" and _lotes("tipo")[-1] is None
    for columna in (
        "creadaEn",
        "producto",
        "tipoProducto",
        "stockDisponible",
        "stockMinimo",
        "revisadaEn",
        "cerradaEn",
    ):
        assert len(_lotes(columna)) == len(_lotes(f"-{columna}")) == 4
    es_error(sv.jefatura.get("/api/alertas?orden=otro"), 400, "DATO_INVALIDO", "orden")


def test_rf03_ordena_alertas_por_stock_disponible(sv: Servicio) -> None:
    for producto, minimo in ((sv.insumo, 50), (sv.insumo + 1, 60)):
        sv.jefatura.put(f"/api/productos/{producto}/stock-minimo", json={"stockMinimo": minimo})
    sv.lote_vencido(stock=99)  # lo vencido no cuenta
    sv.entrada(cantidad=3)
    for columna in ("stockDisponible", "stockMinimo"):
        for signo, inverso in (("", False), ("-", True)):
            items = sv.alertas(f"tipo=stock_bajo&orden={signo}{columna}")["items"]
            valores = [a[columna] for a in items]
            assert len(set(valores)) == 2
            assert valores == sorted(valores, reverse=inverso)



# --- RF-04 Autenticar -----------------------------------------------------------


def test_rf04_ingreso(sv: Servicio) -> None:
    _, resp = entrar(idTarjeta="TARJ-REAL-04")
    assert resp.status_code == 200
    cookie = resp.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    mala = entrar(nombreUsuario="real_otro", contrasena="mal")[1].json()
    assert mala == entrar(nombreUsuario="nadie", contrasena="mal")[1].json()


def test_rf04_bloqueo(sv: Servicio) -> None:
    def _intento(contrasena: str) -> Response:
        return entrar(nombreUsuario="real_otro", contrasena=contrasena)[1]

    for _ in range(4):
        _intento("mal")
    assert _intento(CLAVE).status_code == 200  # un ingreso correcto reinicia la cuenta
    assert [_intento("mal").status_code for _ in range(5)] == [401] * 4 + [423]
    assert _intento(CLAVE).json()["detalle"]["minutosRestantes"] == 15
    assert entrar(idTarjeta="TARJ-REAL-04")[1].status_code == 423
    fijar_ahora(ahora() + timedelta(minutes=15, seconds=5))
    assert _intento(CLAVE).status_code == 200


def test_rf04_registra_los_ingresos_rechazados(sv: Servicio) -> None:
    def _motivos() -> list[str]:
        with Session(test_engine) as s:
            filas = s.query(RegistroActividad).filter_by(accion="login_rechazado")
            return [f.detalle["motivo"] for f in filas.order_by(RegistroActividad.id)]

    def _ambos_ingresos() -> None:
        entrar(nombreUsuario="real_otro", contrasena=CLAVE)
        entrar(idTarjeta="TARJ-REAL-04")

    for _ in range(5):
        entrar(nombreUsuario="real_otro", contrasena="mal")
    _ambos_ingresos()
    assert _motivos() == ["CUENTA_BLOQUEADA"] * 2
    fijar_ahora(ahora() + timedelta(minutes=16))
    jefatura, _ = entrar(nombreUsuario="real_jefa", contrasena=CLAVE)
    sv.jefatura = jefatura
    jefatura.put(_usuario(sv, "real_otro"), json={"activo": False})
    _ambos_ingresos()
    assert _motivos()[2:] == ["USUARIO_INACTIVO"] * 2



# --- RF-05 Roles ------------------------------------------------------------------


@pytest.mark.parametrize("ruta", ["movimientos", "reportes/consumo", "configuracion", "usuarios"])
def test_rf05_solo_jefatura(sv: Servicio, ruta: str) -> None:
    for cliente in (sv.tens, sv.tm):
        resp = cliente.get(f"/api/{ruta}?desde={dia(0)}&hasta={dia(0)}")
        es_error(resp, 403, "SIN_PERMISO")
        assert resp.json()["mensaje"] == "No tiene permiso para realizar esta acción."


def test_rf05_alerta_ajena_informa_el_rol(sv: Servicio) -> None:
    sv.lote_vencido()
    _revisar_diaria()
    alerta = sv.alertas()["items"][0]["id"]
    resp = sv.tm.patch(f"/api/alertas/{alerta}/revisada")
    es_error(resp, 403, "TIPO_NO_PERMITIDO")
    assert "TENS" in resp.json()["mensaje"]



def _usuario(sv: Servicio, nombre: str) -> str:
    usuarios = sv.jefatura.get("/api/usuarios").json()["items"]
    return next(f"/api/usuarios/{u['id']}" for u in usuarios if u["nombreUsuario"] == nombre)


def test_rf05_cambio_de_rol_en_sesion_abierta(sv: Servicio) -> None:
    otro, _ = entrar(nombreUsuario="real_otro", contrasena=CLAVE)
    assert otro.get("/api/usuarios").status_code == 403
    sv.jefatura.put(_usuario(sv, "real_otro"), json={"rol": "jefatura"})
    assert otro.get("/api/usuarios").status_code == 200


# --- RF-06 Catálogo ----------------------------------------------------------------


def test_rf06_catalogo(sv: Servicio) -> None:
    nuevo = {"codigoBarras": "N1", "nombre": "Nuevo", "unidadMedida": "kit"}
    creado = sv.tm.post("/api/productos", json=nuevo).json()
    assert (creado["tipo"], creado["stockMinimo"]) == ("reactivo", None)
    pendientes = sv.jefatura.get("/api/configuracion").json()["productosPendientes"]
    assert "N1" in [p["codigoBarras"] for p in pendientes]

    repetido = sv.tm.post("/api/productos", json=nuevo)
    es_error(repetido, 409, "CODIGO_DUPLICADO")
    assert repetido.json()["detalle"]["producto"]["nombre"] == "Nuevo"
    for campo, valor in (("nombre", ""), ("nombre", "a" * 121), ("unidadMedida", "litro")):
        cuerpo = {**nuevo, "codigoBarras": "N2", campo: valor}
        es_error(sv.tm.post("/api/productos", json=cuerpo), 400, "DATO_INVALIDO", campo)

    url = f"/api/productos/{sv.insumo}"
    es_error(sv.tens.put(url, json={"activo": False}), 409, "PRODUCTO_CON_STOCK")
    es_error(sv.tm.put(url, json={"nombre": "x"}), 403, "TIPO_NO_PERMITIDO")


# --- RF-07 Usuarios -----------------------------------------------------------------


def test_rf07_usuarios(sv: Servicio) -> None:
    nuevo = {"nombreCompleto": "N", "nombreUsuario": "n1", "contrasena": "12345678", "rol": "tm"}
    assert sv.jefatura.post("/api/usuarios", json=nuevo).status_code == 201
    for campo, valor in (
        ("nombreCompleto", ""),
        ("nombreUsuario", ""),
        ("contrasena", "1234567"),
        ("rol", "otro"),
    ):
        cuerpo = {**nuevo, "nombreUsuario": "n2", campo: valor}
        es_error(sv.jefatura.post("/api/usuarios", json=cuerpo), 400, "DATO_INVALIDO", campo)


def test_rf07_desactivar(sv: Servicio) -> None:
    otro, _ = entrar(nombreUsuario="real_otro", contrasena=CLAVE)
    url = _usuario(sv, "real_otro")
    sv.jefatura.put(url, json={"rol": "jefatura", "activo": False})
    assert otro.get("/api/inventario").status_code == 403
    es_error(entrar(nombreUsuario="real_otro", contrasena=CLAVE)[1], 403, "USUARIO_INACTIVO")

    # Queda una sola jefatura activa: a ella se la protege, a la inactiva no
    unica = _usuario(sv, "real_jefa")
    for cambio in ({"activo": False}, {"rol": "tens"}):
        es_error(sv.jefatura.put(unica, json=cambio), 409, "ULTIMA_JEFATURA")
    assert sv.jefatura.put(url, json={"rol": "tens"}).status_code == 200


# --- RF-08 Inventario -----------------------------------------------------------------


def test_rf08_inventario(sv: Servicio) -> None:
    def _total(filtros: str) -> int:
        return sv.jefatura.get(f"/api/inventario?{filtros}").json()["total"]

    assert _total("") == 2
    assert _total("tipo=reactivo") == _total("q=real-i") == _total("q=L-REAL-INS") == 1
    assert _total("q=zzzz") == 0
    es_error(sv.jefatura.get("/api/inventario?q=a"), 400, "DATO_INVALIDO", "q")
    for simbolos in ("%25%25", "__"):  # se buscan tal cual, no son comodines
        assert _total(f"q={simbolos}") == 0


def test_rf08_lote_que_vence_primero(sv: Servicio) -> None:
    sv.lote_vencido()
    sv.entrada(lote="A-PRONTO", fechaVencimiento=dia(3))
    items = sv.tens.get("/api/inventario?orden=loteProximo").json()["items"]
    assert [p["loteProximo"] for p in items] == ["A-PRONTO", "L-REAL-REA"]
    assert items[0]["proximoVencimiento"] == dia(3)



def test_rf08_no_cuenta_lo_vencido(sv: Servicio) -> None:
    """Decisión documentada en el README: el stock es el de los lotes no vencidos."""
    sv.lote_vencido(stock=10)
    producto = sv.tens.get("/api/inventario?q=REAL-INS").json()["items"][0]
    assert producto["stockDisponible"] == 5
    lotes = sv.tens.get(f"/api/productos/{sv.insumo}/lotes?incluirVencidos=true").json()
    assert sum(x["stock"] for x in lotes["lotes"]) == 15


# --- RF-09 Historial y 3.1.1 --------------------------------------------------------------


def test_rf09_historial(sv: Servicio) -> None:
    sv.entrada()
    sv.ajuste(sv.salida("E1", tipo="baja", motivoBaja="danado"), 2)
    items = sv.jefatura.get(f"/api/movimientos?producto={sv.insumo}").json()["items"]
    assert [(m["tipo"], m["stockLote"], bool(m["motivo"])) for m in items] == [
        ("entrada", 10, False),
        ("baja", 9, True),
        ("ajuste", 8, True),
    ]
    periodo = f"desde={dia(0)}&hasta={dia(-1)}"
    es_error(sv.jefatura.get(f"/api/movimientos?{periodo}"), 400, "PERIODO_INVALIDO")


def test_rf09_ordena_el_historial(sv: Servicio) -> None:
    sv.entrada(lote="B", cantidad=7)
    sv.entrada(lote="A", cantidad=9)
    sv.salida("B", tipo="baja", motivoBaja="danado", cantidad=2)
    sv.salida("A", cantidad=8)

    def _cantidades(orden: str, filtros: str = "") -> list[int]:
        url = f"/api/movimientos?orden={orden}{filtros}"
        return [m["cantidad"] for m in sv.jefatura.get(url).json()["items"]]

    assert _cantidades("fechaHora") == [7, 9, 2, 8]
    assert _cantidades("-fechaHora") == [8, 2, 9, 7]
    assert _cantidades("cantidad") == [2, 7, 8, 9]
    assert _cantidades("lote") == [9, 8, 7, 2]
    assert _cantidades("tipo") == [2, 7, 9, 8]
    assert _cantidades("stockLote") == [8, 2, 7, 9]  # quedan 1, 5, 7 y 9
    assert _cantidades("-stockLote", "&tipo=uso") == [8]
    assert _cantidades("motivo")[0] == _cantidades("-motivo")[0] == 2
    for columna in ("producto", "usuario"):
        assert _cantidades(columna) == [7, 9, 2, 8]
    es_error(sv.jefatura.get("/api/movimientos?orden=otro"), 400, "DATO_INVALIDO", "orden")



def test_horas_en_zona_de_chile(sv: Servicio) -> None:
    sv.lote_vencido()
    sv.entrada()
    zona = ahora().isoformat()[-6:]
    sv.jefatura.put("/api/configuracion", json={"plazoAvisoDias": 30})
    alerta = sv.alertas()["items"][0]
    horas = [
        sv.tens.get("/api/movimientos/recientes").json()["items"][0]["fechaHora"],
        sv.jefatura.get("/api/movimientos").json()["items"][0]["fechaHora"],
        alerta["creadaEn"],
        sv.tens.patch(f"/api/alertas/{alerta['id']}/revisada").json()["revisadaEn"],
        sv.jefatura.get("/api/configuracion").json()["actualizadoEn"],
    ]
    assert [h[-6:] for h in horas] == [zona] * 5


# --- RF-10 Reportes -----------------------------------------------------------------------


def test_rf10_reportes(sv: Servicio) -> None:
    def _reporte(desde: int, hasta: int, formato: str = "json") -> Response:
        filtros = f"desde={dia(desde)}&hasta={dia(hasta)}&formato={formato}"
        return sv.jefatura.get(f"/api/reportes/consumo?{filtros}")

    sv.entrada()
    sv.ajuste(sv.salida("E1", cantidad=1), 3)
    sv.salida("E1", tipo="baja", motivoBaja="otro", cantidad=2)
    fila = _reporte(0, 0).json()["productos"][0]
    assert {k: fila[k] for k in ("entradas", "usos", "bajas", "consumo")} == {
        "entradas": 10,
        "usos": 1,
        "bajas": 2,
        "consumo": 3,
    }
    es_error(_reporte(0, -1), 400, "PERIODO_INVALIDO")
    assert _reporte(-900, -800).json()["productos"] == []
    for formato in ("pdf", "xlsx"):
        nombre = f"Reporte_consumo_{dia(0)}_{dia(0)}.{formato}"
        assert nombre in _reporte(0, 0, formato).headers["content-disposition"]
        assert _reporte(-900, -800, formato).status_code == 200
    vacio = load_workbook(BytesIO(_reporte(-900, -800, "xlsx").content)).active
    assert vacio.cell(vacio.max_row, 1).value == "Sin movimientos en el período"


# --- RF-11 Configuración ---------------------------------------------------------------------


def test_rf11_configuracion(sv: Servicio) -> None:
    def _guardar(**cambios: object) -> Response:
        return sv.jefatura.put("/api/configuracion", json=cambios)

    for plazo in (0, 181, 1.5):
        es_error(_guardar(plazoAvisoDias=plazo), 400, "DATO_INVALIDO", "plazoAvisoDias")
    assert _guardar(plazoAvisoDias=1).status_code == 200
    assert sv.alertas()["total"] == 0
    guardada = _guardar(plazoAvisoDias=180, horaRevision="06:30").json()
    assert guardada["actualizadoPor"] and guardada["horaRevision"] == "06:30"
    assert sv.alertas("tipo=proximo_vencimiento")["total"] == 2  # recalcula al guardar
    url = f"/api/productos/{sv.insumo}/stock-minimo"
    es_error(sv.jefatura.put(url, json={"stockMinimo": -1}), 400, "DATO_INVALIDO", "stockMinimo")


def test_rf11_stock_minimo_indica_el_rango(sv: Servicio) -> None:
    url = f"/api/productos/{sv.insumo}/stock-minimo"
    for valor in (-1, 1_000_001):
        resp = sv.jefatura.put(url, json={"stockMinimo": valor})
        es_error(resp, 400, "DATO_INVALIDO", "stockMinimo")
        assert "entre 0 y 1.000.000" in resp.json()["mensaje"]



# --- RF-12 Ajustes ------------------------------------------------------------------------------


def test_rf12_ajustes(sv: Servicio) -> None:
    entrada = sv.entrada(cantidad=10)
    uso = sv.salida("E1", cantidad=1)
    baja = sv.salida("E1", cantidad=2, tipo="baja", motivoBaja="danado")
    es_error(sv.ajuste(uso, 3, motivo="corto"), 400, "DATO_INVALIDO", "motivo")
    ajuste = sv.ajuste(uso, 3).json()
    assert (ajuste["variacionStock"], ajuste["stockLote"]) == (-2, 5)
    assert sv.ajuste(baja, 0).json()["variacionStock"] == 2

    repetido = sv.ajuste(uso, 1)
    es_error(repetido, 409, "MOVIMIENTO_YA_AJUSTADO")
    assert repetido.json()["detalle"]["ajusteId"] == ajuste["idMovimiento"]
    negativo = sv.ajuste(entrada, 2)
    es_error(negativo, 409, "STOCK_INSUFICIENTE", "cantidadCorregida")
    assert "7" in negativo.json()["mensaje"]  # indica el stock disponible


# --- RNF-01 Integridad -----------------------------------------------------------------------------


def test_rnf01_integridad_del_historial(sv: Servicio) -> None:
    for metodos in app.openapi()["paths"].values():
        assert "delete" not in metodos
    for ruta, metodos in app.openapi()["paths"].items():
        assert not (ruta.startswith("/api/movimientos") and {"put", "patch"} & set(metodos))

    entrada = sv.entrada()
    sv.salida("E1", cantidad=3)
    sv.ajuste(entrada, 8)
    with Session(test_engine) as s:
        lote = s.query(Lote).filter(Lote.codigo_lote == "E1").one()
        suma = s.query(func.sum(Movimiento.variacion_stock)).filter_by(lote_id=lote.id).scalar()
        assert lote.stock == suma == 5


# --- Errores -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("metodo", "ruta", "funcion", "mensaje"),
    [
        (
            "GET",
            "inventario",
            "inventario.inventario_router.get_inventario",
            "No es posible consultar el stock en este momento",
        ),
        (
            "GET",
            "reportes/consumo?desde=2026-01-01&hasta=2026-01-31&formato=pdf",
            "reporte.reporte_router.generar_pdf",
            "No se pudo descargar el reporte",
        ),
        (
            "GET",
            "usuarios",
            "usuario.usuario_router.get_usuarios",
            "No es posible consultar los datos",
        ),
        (
            "PUT",
            "configuracion",
            "configuracion.configuracion_router.actualizar_configuracion",
            "No se pudo guardar",
        ),
    ],
)
def test_error_interno_dice_que_fallo(
    sv: Servicio,
    monkeypatch: pytest.MonkeyPatch,
    metodo: str,
    ruta: str,
    funcion: str,
    mensaje: str,
) -> None:
    def _falla(*_: object, **__: object) -> None:
        raise RuntimeError("falla simulada")

    monkeypatch.setattr(f"app.modules.{funcion}", _falla)
    origen = "http://localhost:5173"
    cuerpo = {} if metodo == "PUT" else None
    resp = sv.jefatura.request(metodo, f"/api/{ruta}", json=cuerpo, headers={"Origin": origen})
    es_error(resp, 500, "ERROR_INTERNO")
    assert resp.json()["mensaje"].startswith(mensaje)
    # Sin esta cabecera el navegador no deja que el frontend lea el mensaje
    assert resp.headers["access-control-allow-origin"] == origen


def test_datos_que_la_base_no_admite(sv: Servicio) -> None:
    nuevo = {"codigoBarras": "N1", "nombre": "a\x00b", "unidadMedida": "kit"}
    es_error(sv.tens.post("/api/productos", json=nuevo), 400, "DATO_INVALIDO", "nombre")
    es_error(sv.salida("L-REAL-INS", comentario="\x00"), 400, "DATO_INVALIDO", "comentario")
    for ruta, campo in (
        ("inventario?q=a%00b", "q"),
        ("productos?codigo=%00", "codigo"),
        ("movimientos?codigoLote=%00", "codigoLote"),
        (f"movimientos?pagina={10**30}", "pagina"),
    ):
        es_error(sv.jefatura.get(f"/api/{ruta}"), 400, "DATO_INVALIDO", campo)

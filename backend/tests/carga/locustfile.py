"""
IND-03: prueba de carga de HemoStock.

Cómo ejecutar:
    pip install -r tests/carga/requirements.txt
    locust -f tests/carga/locustfile.py --host http://127.0.0.1:8000 \
           --users 10 --spawn-rate 2 --run-time 150s --headless \
           --html tests/carga/reporte.html

Criterio de aceptación: P95 ≤ 2 000 ms en todos los endpoints.

Requiere que la base de datos esté levantada y el seed ejecutado:
    docker compose -f ../docker-compose.yml up -d db
    alembic upgrade head
    python -m app.seed
"""

import random
import uuid
from datetime import date, timedelta

from locust import HttpUser, between, task


def _login(client, nombre_usuario: str) -> bool:
    resp = client.post(
        "/api/auth/login",
        json={"nombreUsuario": nombre_usuario, "contrasena": "hemostock123"},
        name="[setup] login",
    )
    return resp.status_code == 200


class UsuarioTENS(HttpUser):
    """Simula un TENS: entradas, salidas e inventario de insumos (40% de la carga)."""

    weight = 4
    wait_time = between(0.5, 2)

    # Estado descubierto en on_start
    codigo_barras: str | None = None
    lote_id: int | None = None
    lote_codigo: str = "LOTE-CARGA-001"
    fecha_venc: str = (date.today() + timedelta(days=365)).isoformat()

    def on_start(self) -> None:
        if not _login(self.client, "tens1"):
            return

        # Buscar un insumo con stock disponible
        inv = self.client.get(
            "/api/inventario?tipo=insumo",
            name="[setup] inventario insumos",
        )
        if inv.status_code != 200:
            return

        disponibles = [
            p for p in inv.json().get("items", []) if p.get("stockDisponible", 0) > 0
        ]
        if not disponibles:
            return

        producto = random.choice(disponibles)
        self.codigo_barras = producto["codigoBarras"]

        # Obtener el primer lote activo con stock
        lotes_resp = self.client.get(
            f"/api/productos/{producto['id']}/lotes",
            name="[setup] lotes del producto",
        )
        if lotes_resp.status_code != 200:
            return

        lotes = [
            l for l in lotes_resp.json().get("lotes", [])
            if l.get("stock", 0) > 0 and l.get("estado") != "vencido"
        ]
        if lotes:
            self.lote_id = lotes[0]["id"]
            self.lote_codigo = lotes[0]["codigoLote"]
            self.fecha_venc = lotes[0]["fechaVencimiento"]

    @task(3)
    def get_inventario(self) -> None:
        self.client.get("/api/inventario", name="GET /inventario")

    @task(2)
    def get_inventario_filtrado(self) -> None:
        self.client.get(
            "/api/inventario?tipo=insumo&estado=disponible",
            name="GET /inventario?tipo&estado",
        )

    @task(1)
    def get_inventario_busqueda(self) -> None:
        self.client.get(
            "/api/inventario?q=Gu",
            name="GET /inventario?q=",
        )

    @task(1)
    def get_inventario_lote_y_vencimiento(self) -> None:
        hasta = (date.today() + timedelta(days=400)).isoformat()
        self.client.get(
            f"/api/inventario?q={self.lote_codigo}&venceHasta={hasta}",
            name="GET /inventario?lote&vencimiento",
        )

    @task(2)
    def post_entrada(self) -> None:
        if not self.codigo_barras:
            return
        self.client.post(
            "/api/movimientos/entradas",
            json={
                "codigoBarras": self.codigo_barras,
                "lote": self.lote_codigo,
                "fechaVencimiento": self.fecha_venc,
                "cantidad": 1,
                "documentoRespaldo": "FAC-CARGA-001",
                "idCliente": str(uuid.uuid4()),
            },
            name="POST /movimientos/entradas",
        )

    @task(2)
    def post_salida(self) -> None:
        # Entran y salen las mismas unidades en promedio, así que el stock no se agota.
        # Un 409 ocasional por stock insuficiente es comportamiento esperado.
        if not self.lote_id:
            return
        with self.client.post(
            "/api/movimientos/salidas",
            json={
                "tipo": "uso",
                "loteId": self.lote_id,
                "cantidad": 1,
                "idCliente": str(uuid.uuid4()),
            },
            name="POST /movimientos/salidas",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 409):
                resp.success()


class UsuarioTM(HttpUser):
    """Simula un TM: inventario de reactivos (30% de la carga)."""

    weight = 3
    wait_time = between(0.5, 2)

    codigo_barras: str | None = None
    lote_id: int | None = None
    lote_codigo: str = "LOTE-CARGA-002"
    fecha_venc: str = (date.today() + timedelta(days=365)).isoformat()

    def on_start(self) -> None:
        if not _login(self.client, "tm1"):
            return

        inv = self.client.get(
            "/api/inventario?tipo=reactivo",
            name="[setup] inventario reactivos",
        )
        if inv.status_code != 200:
            return

        disponibles = [
            p for p in inv.json().get("items", []) if p.get("stockDisponible", 0) > 0
        ]
        if not disponibles:
            return

        producto = random.choice(disponibles)
        self.codigo_barras = producto["codigoBarras"]

        lotes_resp = self.client.get(
            f"/api/productos/{producto['id']}/lotes",
            name="[setup] lotes del producto",
        )
        if lotes_resp.status_code != 200:
            return

        lotes = [
            l for l in lotes_resp.json().get("lotes", [])
            if l.get("stock", 0) > 0 and l.get("estado") != "vencido"
        ]
        if lotes:
            self.lote_id = lotes[0]["id"]
            self.lote_codigo = lotes[0]["codigoLote"]
            self.fecha_venc = lotes[0]["fechaVencimiento"]

    @task(3)
    def get_inventario(self) -> None:
        self.client.get("/api/inventario", name="GET /inventario")

    @task(2)
    def get_inventario_filtrado(self) -> None:
        self.client.get(
            "/api/inventario?tipo=reactivo&estado=disponible",
            name="GET /inventario?tipo&estado",
        )

    @task(1)
    def get_inventario_busqueda(self) -> None:
        self.client.get(
            "/api/inventario?q=Re",
            name="GET /inventario?q=",
        )

    @task(1)
    def get_inventario_lote_y_vencimiento(self) -> None:
        hasta = (date.today() + timedelta(days=400)).isoformat()
        self.client.get(
            f"/api/inventario?q={self.lote_codigo}&venceHasta={hasta}",
            name="GET /inventario?lote&vencimiento",
        )

    @task(2)
    def post_entrada(self) -> None:
        if not self.codigo_barras:
            return
        self.client.post(
            "/api/movimientos/entradas",
            json={
                "codigoBarras": self.codigo_barras,
                "lote": self.lote_codigo,
                "fechaVencimiento": self.fecha_venc,
                "cantidad": 1,
                "documentoRespaldo": "FAC-CARGA-002",
                "idCliente": str(uuid.uuid4()),
            },
            name="POST /movimientos/entradas",
        )

    @task(2)
    def post_salida(self) -> None:
        if not self.lote_id:
            return
        with self.client.post(
            "/api/movimientos/salidas",
            json={
                "tipo": "uso",
                "loteId": self.lote_id,
                "cantidad": 1,
                "idCliente": str(uuid.uuid4()),
            },
            name="POST /movimientos/salidas",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 409):
                resp.success()


class UsuarioJefatura(HttpUser):
    """Simula jefatura: inventario e historial con filtros (30% de la carga)."""

    weight = 3
    wait_time = between(1, 3)

    def on_start(self) -> None:
        _login(self.client, "jefatura1")

    @task(3)
    def get_inventario(self) -> None:
        self.client.get("/api/inventario", name="GET /inventario")

    @task(2)
    def get_inventario_con_filtros(self) -> None:
        self.client.get(
            "/api/inventario?tipo=insumo&estado=disponible&orden=nombre",
            name="GET /inventario?tipo&estado&orden",
        )

    @task(2)
    def get_historial(self) -> None:
        self.client.get(
            "/api/movimientos?pagina=1",
            name="GET /movimientos",
        )

    @task(1)
    def get_historial_con_filtros(self) -> None:
        desde = (date.today() - timedelta(days=30)).isoformat()
        hasta = date.today().isoformat()
        self.client.get(
            f"/api/movimientos?desde={desde}&hasta={hasta}&tipo=entrada&pagina=1",
            name="GET /movimientos?filtros",
        )

"""
IND-02 (RNF-02): inyección de fallos y simulacros de restauración.

Levanta la API real sobre una base de prueba ya migrada y con el seed, y la interrumpe
con el registro a medias. No forma parte de pytest. Uso, desde backend/:

    DATABASE_URL=postgresql://.../hemostock_test_fallos python -m tests.fallos.ind02 [fallos|simulacros]

Los simulacros borran y restauran la base con docker/restaurar.sh.
"""

import os
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from threading import Thread

import httpx
from sqlalchemy import text

from app.db import engine

_PUERTO = 8002
_URL = f"http://127.0.0.1:{_PUERTO}/api"
_BASE = engine.url.database or ""
_RAIZ = Path(__file__).parents[3]
_OPERACIONES = ("entrada", "uso", "baja", "ajuste", "modificación del catálogo")


def consultar(sql: str, **datos: object):
    with engine.begin() as conexion:
        return conexion.execute(text(sql), datos).scalar()


class Api:
    """La API en su propio proceso, para poder matarla."""

    def iniciar(self) -> None:
        self.proceso = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(_PUERTO)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "HABILITAR_SCHEDULER": "false"},
        )
        for _ in range(150):
            try:
                self.cliente = httpx.Client(base_url=_URL, timeout=20)
                r = self.cliente.post(
                    "/auth/login", json={"nombreUsuario": "tens1", "contrasena": "hemostock123"}
                )
                if r.status_code == 200:
                    return
            except httpx.TransportError:
                time.sleep(0.1)
        raise RuntimeError("La API no respondió")

    def matar(self) -> None:
        self.proceso.kill()
        self.proceso.wait()


def solicitud(operacion: str, n: str) -> tuple[str, str, dict]:
    """Método, ruta y cuerpo de una operación nueva."""
    id_cliente = str(uuid.uuid4())
    lote = consultar("SELECT id FROM lote WHERE codigo_lote = 'LINS008-01'")
    if operacion == "entrada":  # con un lote nuevo, que tampoco puede quedar a medias
        return "POST", "/movimientos/entradas", {
            "codigoBarras": "INS-008",
            "lote": f"FALLO-{n}",
            "fechaVencimiento": (date.today() + timedelta(days=300)).isoformat(),
            "cantidad": 3,
            "documentoRespaldo": "FAC-FALLO",
            "idCliente": id_cliente,
        }
    if operacion in ("uso", "baja"):
        cuerpo = {"tipo": operacion, "loteId": lote, "cantidad": 2, "idCliente": id_cliente}
        return "POST", "/movimientos/salidas", cuerpo | (
            {"motivoBaja": "danado"} if operacion == "baja" else {}
        )
    if operacion == "ajuste":
        original = consultar(
            "SELECT id FROM movimiento m WHERE lote_id = :l AND tipo = 'uso' AND NOT EXISTS "
            "(SELECT 1 FROM movimiento a WHERE a.movimiento_original_id = m.id) LIMIT 1",
            l=lote,
        )
        return "POST", f"/movimientos/{original}/ajustes", {
            "cantidadCorregida": 1,
            "motivo": "Prueba de fallos",
            "idCliente": id_cliente,
        }
    producto = consultar("SELECT id FROM producto WHERE codigo_barras = 'INS-009'")
    return "PUT", f"/productos/{producto}", {"nombre": f"Torniquetes {n}"}


def aplicada(operacion: str, cuerpo: dict) -> int:
    """Cuántas veces quedó aplicada la operación."""
    if operacion == "modificación del catálogo":
        return consultar("SELECT count(*) FROM producto WHERE nombre = :n", n=cuerpo["nombre"])
    return consultar(
        "SELECT count(*) FROM movimiento WHERE id_cliente = :i", i=cuerpo["idCliente"]
    )


def problemas() -> list[str]:
    """Datos parciales en toda la base."""
    descuadrados = consultar(
        "SELECT count(*) FROM lote l WHERE stock <> (SELECT coalesce(sum(variacion_stock), 0) "
        "FROM movimiento m WHERE m.lote_id = l.id)"
    )
    vacios = consultar(
        "SELECT count(*) FROM lote l WHERE NOT EXISTS "
        "(SELECT 1 FROM movimiento m WHERE m.lote_id = l.id)"
    )
    return [f"{descuadrados} lotes descuadrados"] * (descuadrados > 0) + [
        f"{vacios} lotes sin movimientos"
    ] * (vacios > 0)


@contextmanager
def a_medias(api: Api, operacion: str, metodo: str, ruta: str, cuerpo: dict) -> Iterator[int]:
    """
    Envía la operación y la detiene cuando ya cambió el stock, o el producto, pero falta
    guardar su registro. Entrega el proceso de PostgreSQL que la ejecuta.
    """
    tabla = "registro_actividad" if operacion == "modificación del catálogo" else "movimiento"
    cliente = httpx.Client(base_url=_URL, cookies=api.cliente.cookies, timeout=20)

    def enviar() -> None:
        try:
            cliente.request(metodo, ruta, json=cuerpo)
        except httpx.HTTPError:
            pass  # es la interrupción buscada

    with engine.connect() as bloqueo:
        bloqueo.execute(text(f"LOCK TABLE {tabla} IN SHARE MODE"))
        hilo = Thread(target=enviar)
        hilo.start()
        for _ in range(100):
            pid = consultar(
                "SELECT pid FROM pg_locks WHERE NOT granted AND relation = CAST(:t AS regclass)",
                t=tabla,
            )
            if pid:
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"{operacion}: no se alcanzó a interrumpir")
        api.en_curso = cliente
        yield pid
        bloqueo.rollback()
    hilo.join()


def esperar_fin(pid: int) -> None:
    """Espera que PostgreSQL termine lo que hacía la conexión interrumpida."""
    for _ in range(100):
        if not consultar(
            "SELECT 1 FROM pg_stat_activity WHERE pid = :p AND state <> 'idle'", p=pid
        ):
            return
        time.sleep(0.05)
    raise RuntimeError("La conexión interrumpida sigue activa")


def caida_servidor(api: Api, operacion: str, *s) -> int:
    with a_medias(api, operacion, *s) as pid:
        api.matar()
    esperar_fin(pid)
    return 0


def caida_base(api: Api, operacion: str, *s) -> int:
    with a_medias(api, operacion, *s) as pid:
        consultar("SELECT pg_terminate_backend(:p)", p=pid)
        esperar_fin(pid)
    return 0


def corte_red(api: Api, operacion: str, *s) -> int:
    """El navegador se cierra o pierde la red: el servidor alcanza a terminar."""
    with a_medias(api, operacion, *s) as pid:
        for conexion in api.en_curso._transport._pool.connections:  # type: ignore[attr-defined]
            conexion._connection._network_stream._sock.close()
    esperar_fin(pid)
    return 1


def doble_envio(api: Api, operacion: str, metodo: str, ruta: str, cuerpo: dict) -> int:
    def enviar(_: int) -> int:
        return httpx.request(
            metodo, _URL + ruta, json=cuerpo, cookies=api.cliente.cookies, timeout=20
        ).status_code

    with ThreadPoolExecutor(2) as hilos:
        codigos = sorted(hilos.map(enviar, range(2)))
    if any(c not in (200, 201) for c in codigos):
        raise RuntimeError(f"Respuestas {codigos}")
    return 1


_FALLOS: dict[str, Callable[..., int]] = {
    "caída del servidor": caida_servidor,
    "caída de la base": caida_base,
    "corte de red o cierre del navegador": corte_red,
    "doble envío": doble_envio,
}


def probar_fallos() -> bool:
    api = Api()
    api.iniciar()
    correctos = casos = 0
    try:
        for nombre, interrumpir in _FALLOS.items():
            for operacion in _OPERACIONES:
                casos += 1
                metodo, ruta, cuerpo = solicitud(operacion, str(casos))
                esperadas = interrumpir(api, operacion, metodo, ruta, cuerpo)
                errores = problemas()
                if (veces := aplicada(operacion, cuerpo)) != esperadas:
                    errores.append(f"aplicada {veces} veces y no {esperadas}")
                if interrumpir is caida_servidor:
                    api.iniciar()
                # El usuario reintenta: debe quedar aplicada una sola vez
                r = api.cliente.request(metodo, ruta, json=cuerpo)
                if r.status_code not in (200, 201) or aplicada(operacion, cuerpo) != 1:
                    errores.append(f"reintento {r.status_code}, {aplicada(operacion, cuerpo)} veces")
                errores += problemas()
                correctos += not errores
                print(f"{'ok   ' if not errores else 'FALLA'} {casos:2} {nombre}: {operacion}", *errores)
    finally:
        api.matar()
    print(f"M1 = {correctos}/{casos} = {100 * correctos / casos:.0f} %")
    return correctos == casos


def _docker(*orden: str) -> None:
    subprocess.run(
        ["docker", "compose", "run", "--rm", "--no-deps", "-T", "-e", f"PGDATABASE={_BASE}",
         "respaldos", "sh", *orden],
        cwd=_RAIZ, check=True, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
    )


def probar_simulacros() -> bool:
    api = Api()
    correcto = True
    archivo = f"/respaldos/simulacro-{_BASE}.dump"
    try:
        for n in range(1, 4):
            api.iniciar()
            corte = time.time()
            _docker("/scripts/respaldar.sh", archivo)
            respaldo = time.time() - corte
            antes = consultar("SELECT count(*) FROM movimiento WHERE fecha_hora < to_timestamp(:c)", c=corte)
            for i in range(5):
                metodo, ruta, cuerpo = solicitud("entrada", f"S{n}{i}")
                api.cliente.request(metodo, ruta, json=cuerpo).raise_for_status()

            caida = time.time()
            api.matar()
            engine.dispose()
            _docker("/scripts/restaurar.sh", archivo)
            api.iniciar()
            api.cliente.get("/inventario").raise_for_status()
            rto = time.time() - caida

            recuperados = consultar("SELECT count(*) FROM movimiento")
            errores = problemas()
            if recuperados < antes:
                errores.append(f"faltan {antes - recuperados} movimientos anteriores al respaldo")
            correcto &= not errores
            print(
                f"{'ok   ' if not errores else 'FALLA'} simulacro {n}: {recuperados} movimientos, "
                f"respaldo en {respaldo:.1f} s, RTO {rto:.1f} s, "
                f"perdido lo registrado en {caida - corte:.1f} s", *errores,
            )
            api.matar()
            engine.dispose()
    finally:
        if api.proceso.poll() is None:
            api.matar()
        _docker("-c", f"rm -f {archivo}")
    return correcto


if __name__ == "__main__":
    if "test" not in _BASE:
        raise SystemExit("Solo contra una base de prueba (con «test» en el nombre).")
    que = sys.argv[1] if len(sys.argv) > 1 else "fallos"
    sys.exit(0 if {"fallos": probar_fallos, "simulacros": probar_simulacros}[que]() else 1)

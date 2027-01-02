import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { abrir, error, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const BASE = {
  producto: { id: 3, nombre: "Gasas", tipo: "insumo" },
  lote: { id: 30, codigoLote: "L-30", fechaVencimiento: "2027-10-29" },
  usuario: { id: 2, nombreCompleto: "Usuario TENS de prueba" },
  documentoRespaldo: null,
  motivo: null,
  comentario: null,
  movimientoOriginalId: null,
  ajusteId: null,
};
const ENTRADA = { ...BASE, id: 1, tipo: "entrada", cantidad: 100, variacionStock: 100, stockLote: 100, fechaHora: "2026-12-18T10:00:00-03:00", documentoRespaldo: "FAC-1", ajusteId: 2 };
const AJUSTE = { ...BASE, id: 2, tipo: "ajuste", cantidad: 10, variacionStock: -90, stockLote: 10, fechaHora: "2026-12-19T10:00:00-03:00", motivo: "Sobraba un cero", movimientoOriginalId: 1 };
const BAJA = { ...BASE, id: 3, tipo: "baja", cantidad: 2, variacionStock: -2, stockLote: 8, fechaHora: "2026-12-20T15:30:00-03:00", motivo: "danado", comentario: "Caja mojada" };
const GASAS = { id: 3, nombre: "Gasas", codigoBarras: "INS-008", tipo: "insumo", activo: true };

const lista = (items: unknown[], total = items.length): Respuesta => [200, { items, total, pagina: 1, porPagina: 20 }];
const url = (q: string) => `GET /api/movimientos?${q}`;
const TODOS = url("orden=fechaHora&pagina=1");
const DE_GASAS = url("producto=3&orden=fechaHora&pagina=1");
/** Respuestas de una búsqueda: activos, desactivados y lotes. */
const busqueda = (q: string, activos: unknown[], inactivos: unknown[] = [], delLote: unknown[] = []) => ({
  [`GET /api/inventario?q=${q}`]: lista(activos),
  [`GET /api/inventario?q=${q}&activo=false`]: lista(inactivos),
  [url(`codigoLote=${q}`)]: lista(delLote),
});

async function abrirTrazabilidad(cambios: Record<string, Respuesta> = {}) {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("jefatura")],
      "GET /api/usuarios?pagina=1": lista([
        { id: 2, nombreCompleto: "Usuario TENS de prueba", activo: true },
        { id: 5, nombreCompleto: "Usuario antiguo", activo: false },
      ]),
      [TODOS]: lista([ENTRADA, AJUSTE, BAJA]),
      [DE_GASAS]: lista([ENTRADA]),
      ...cambios,
    },
    "/trazabilidad",
  );
  await screen.findByRole("table");
  return api;
}
const buscar = async (texto: string) =>
  userEvent.type(screen.getByLabelText("Producto o lote"), `${texto}{Enter}`);

test("muestra cada movimiento con el stock del lote después de él", async () => {
  await abrirTrazabilidad();
  expect(screen.getByText("3 movimientos")).toBeVisible();
  const filas = screen.getAllByRole("row").slice(1).map((f) => f.textContent);
  expect(filas).toEqual([
    "18/12/2026 10:00Entrada (corregido)GasasL-30100100Usuario TENS de prueba—",
    "19/12/2026 10:00AjusteGasasL-3010 (−90)10Usuario TENS de pruebaSobraba un cero",
    "20/12/2026 15:30BajaGasasL-3028Usuario TENS de pruebaDañado",
  ]);
});

test("el detalle muestra el documento, el comentario y las correcciones", async () => {
  await abrirTrazabilidad();
  await userEvent.click(screen.getByRole("button", { name: "18/12/2026 10:00" }));
  expect(screen.getByText("FAC-1")).toBeVisible();
  expect(screen.getByText("Corregido por el ajuste").nextSibling).toHaveTextContent("N° 2");
  await userEvent.click(screen.getByRole("button", { name: "20/12/2026 15:30" }));
  expect(screen.getByText("Caja mojada")).toBeVisible();
});

test("busca un producto y permite volver a ver todos", async () => {
  await abrirTrazabilidad(busqueda("gasas", [GASAS]));
  await buscar("gasas");
  expect(await screen.findByRole("heading", { name: "Gasas (INS-008)" })).toBeVisible();
  expect(await screen.findByText("1 movimiento")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Ver todos los productos" }));
  expect(await screen.findByText("3 movimientos")).toBeVisible();
});

test("si hay varios parecidos, permite elegir; incluye los desactivados", async () => {
  const antiguas = { ...GASAS, id: 9, nombre: "Gasas antiguas", codigoBarras: "INS-099", activo: false };
  await abrirTrazabilidad({
    ...busqueda("gas", [GASAS], [antiguas]),
    [url("producto=9&orden=fechaHora&pagina=1")]: lista([BAJA]),
  });
  await buscar("gas");
  await userEvent.click(await screen.findByRole("button", { name: /Gasas antiguas.*Desactivado/ }));
  expect(await screen.findByRole("heading", { name: "Gasas antiguas (INS-099)" })).toBeVisible();
});

test("busca por código de lote, aunque esté agotado", async () => {
  await abrirTrazabilidad({
    ...busqueda("l-30", [], [], [ENTRADA]),
    [url("codigoLote=l-30&orden=fechaHora&pagina=1")]: lista([ENTRADA, BAJA]),
  });
  await buscar("l-30");
  expect(await screen.findByRole("heading", { name: "Lote L-30" })).toBeVisible();
  expect(await screen.findByText("2 movimientos")).toBeVisible();
});

test("informa si el producto o lote no existe", async () => {
  await abrirTrazabilidad(busqueda("nada", []));
  const campo = screen.getByLabelText("Producto o lote");
  await buscar("nada");
  await waitFor(() => expect(campo).toHaveAccessibleDescription(/No existe un producto ni un lote/));
});

test("filtra por funcionario, tipo y período, y permite quitar los filtros", async () => {
  await abrirTrazabilidad({
    [url("usuario=5&orden=fechaHora&pagina=1")]: lista([BAJA]),
    [url("usuario=5&tipo=baja&orden=fechaHora&pagina=1")]: lista([BAJA]),
    [url("desde=2027-01-01&usuario=5&tipo=baja&orden=fechaHora&pagina=1")]: lista([]),
  });
  await screen.findByRole("option", { name: "Usuario antiguo (desactivado)" });
  await userEvent.selectOptions(screen.getByLabelText("Funcionario"), "5");
  await userEvent.selectOptions(screen.getByLabelText("Tipo de movimiento"), "baja");
  expect(await screen.findByText("1 movimiento")).toBeVisible();
  await userEvent.type(screen.getByLabelText("Hasta"), "31/12/2026");
  await userEvent.clear(screen.getByLabelText("Hasta"));
  await userEvent.type(screen.getByLabelText("Desde"), "01/01/2027{Enter}");
  expect(await screen.findByText("No hay movimientos para los criterios seleccionados.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Quitar filtros" }));
  expect(await screen.findByText("3 movimientos")).toBeVisible();
  expect(screen.getByLabelText("Desde")).toHaveValue("");
});

test("rechaza un período inválido", async () => {
  await abrirTrazabilidad({ [url("desde=2027-01-02&orden=fechaHora&pagina=1")]: lista([BAJA]) });
  await userEvent.type(screen.getByLabelText("Desde"), "02/01/2027");
  await userEvent.type(screen.getByLabelText("Hasta"), "01/01/2027{Enter}");
  expect(screen.getByLabelText("Hasta")).toHaveAccessibleDescription(/igual o posterior/);
});

test("desde un movimiento se ve solo su lote", async () => {
  await abrirTrazabilidad({ [url("lote=30&orden=fechaHora&pagina=1")]: lista([ENTRADA, BAJA]) });
  await userEvent.click(screen.getByRole("button", { name: "18/12/2026 10:00" }));
  await userEvent.click(screen.getByRole("button", { name: "Ver solo este lote" }));
  expect(await screen.findByRole("heading", { name: "Gasas, lote L-30" })).toBeVisible();
  expect(await screen.findByText("2 movimientos")).toBeVisible();
});

test.each([
  ["vencido", BASE.lote, "lote=30", "Gasas, lote L-30"],
  ["stock_bajo", null, "producto=3", "Gasas"],
])("una alerta de tipo %s abre su historial", async (tipo, lote, criterio, titulo) => {
  const alerta = { id: 1, tipo, producto: BASE.producto, lote: lote && { ...lote, stock: 5 }, diasRestantes: lote && -3, stockDisponible: 0, stockMinimo: 5, activa: true, creadaEn: "2027-01-01T07:00:00-03:00", revisadaPor: null, revisadaEn: null, cerradaEn: null };
  const alertas: Respuesta = [200, { items: [alerta], total: 1, pagina: 1, porPagina: 20, resumen: { vencido: 1, proximo_vencimiento: 0, stock_bajo: 0 } }];
  abrir(
    {
      "GET /api/auth/me": [200, sesionDe("jefatura")],
      "GET /api/usuarios?pagina=1": lista([]),
      "GET /api/alertas?orden=tipo": alertas,
      "GET /api/alertas?activa=true&orden=tipo&pagina=1": alertas,
      [url(`${criterio}&orden=fechaHora&pagina=1`)]: lista([ENTRADA]),
    },
    "/alertas",
  );
  await userEvent.click(await screen.findByRole("button", { name: "Gasas" }));
  await userEvent.click(screen.getByRole("button", { name: "Ver trazabilidad" }));
  expect(await screen.findByRole("heading", { name: titulo })).toBeVisible();
  expect(await screen.findByText("1 movimiento")).toBeVisible();
});

test("si falla la consulta, permite reintentar", async () => {
  const { respuestas } = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("jefatura")],
      "GET /api/usuarios?pagina=1": lista([]),
      [TODOS]: error(500, "ERROR_INTERNO", "Ocurrió un problema."),
    },
    "/trazabilidad",
  );
  expect(await screen.findByText("Ocurrió un problema.")).toBeVisible();
  respuestas[TODOS] = lista([BAJA]);
  await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  expect(await screen.findByText("1 movimiento")).toBeVisible();
});

test("el buscador espera algo que buscar", async () => {
  await abrirTrazabilidad();
  await buscar("x");
  expect(screen.getByLabelText("Producto o lote")).toHaveAccessibleDescription(/al menos 2/);
  expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(4);
});

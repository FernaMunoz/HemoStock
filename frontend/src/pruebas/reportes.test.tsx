import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { abrir, error, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const lista = (items: unknown[], total = items.length): Respuesta => [200, { items, total, pagina: 1, porPagina: 20 }];
const fila = (id: number, nombre: string, tipo: string, unidadMedida: string, numeros: number[], stockMinimo: number | null) => {
  const [entradas, usos, bajas, consumo, stockActual] = numeros;
  return { producto: { id, nombre, tipo, unidadMedida }, entradas, usos, bajas, consumo, stockActual, stockMinimo };
};
const REPORTE = {
  periodo: { desde: "2026-12-01", hasta: "2026-12-31" },
  indicadores: { movimientos: 1412, productosBajoMinimo: 3, unidadesDadasDeBaja: 15 },
  productos: [
    fila(12, "Anti-D", "reactivo", "frasco", [40, 28, 2, 27, 30], 5),
    fila(3, "Gasas", "insumo", "caja", [10, 100, 0, 100, 9], null),
  ],
};
const VACIO = { ...REPORTE, indicadores: { movimientos: 0, productosBajoMinimo: 3, unidadesDadasDeBaja: 0 }, productos: [] };

const url = (q = "") => `GET /api/reportes/consumo?desde=2026-12-01&hasta=2026-12-31${q}`;

async function abrirReportes(cambios: Record<string, Respuesta> = {}) {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("jefatura")],
      "GET /api/inventario?pagina=1": lista([{ id: 3, nombre: "Gasas", tipo: "insumo", activo: true }], 2),
      "GET /api/inventario?pagina=2": lista([{ id: 12, nombre: "Anti-D", tipo: "reactivo", activo: true }], 2),
      "GET /api/inventario?activo=false&pagina=1": lista([{ id: 20, nombre: "Lancetas", tipo: "insumo", activo: false }]),
      "GET /api/usuarios?pagina=1": lista([
        { id: 2, nombreCompleto: "Usuario TENS de prueba", rol: "tens", activo: true },
        { id: 3, nombreCompleto: "Usuario TM de prueba", rol: "tm", activo: true },
        { id: 4, nombreCompleto: "Usuario jefatura de prueba", rol: "jefatura", activo: true },
      ]),
      [url()]: [200, REPORTE],
      ...cambios,
    },
    "/reportes",
  );
  await screen.findByRole("button", { name: "Generar" });
  return api;
}
const generar = async (desde = "01/12/2026", hasta = "31/12/2026") => {
  if (desde) await userEvent.type(screen.getByLabelText(/^Desde/), desde);
  if (hasta) await userEvent.type(screen.getByLabelText(/^Hasta/), hasta);
  await userEvent.click(screen.getByRole("button", { name: "Generar" }));
};
const filas = () => screen.getAllByRole("row").slice(1).map((f) => f.textContent);

let descargas: string[];
beforeEach(() => {
  descargas = [];
  URL.createObjectURL = vi.fn(() => "blob:prueba");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    descargas.push(this.download);
  });
});
afterEach(() => vi.restoreAllMocks());

test("muestra los indicadores y el detalle por producto", async () => {
  await abrirReportes();
  await generar();
  expect(await screen.findByRole("heading", { name: "Consumo del 01/12/2026 al 31/12/2026" })).toBeVisible();
  const indicadores = screen.getAllByRole("listitem").map((i) => i.textContent);
  expect(indicadores).toEqual(
    expect.arrayContaining(["1.412Movimientos registrados", "3Productos bajo el mínimo", "15Unidades dadas de baja"]),
  );
  expect(screen.getByText(/con el stock actual, no con el que había/)).toBeVisible();
  expect(filas()).toEqual(["Anti-DReactivo4028227 frascos305", "GasasInsumo101000100 cajas9Sin definir"]);
});

test("ordena por consumo como número", async () => {
  await abrirReportes();
  await generar();
  const consumo = await screen.findByRole("button", { name: "Consumo" });
  await userEvent.click(consumo);
  expect(filas()[0]).toMatch(/^Anti-D/);
  await userEvent.click(consumo);
  expect(filas()[0]).toMatch(/^Gasas/);
});

test.each([
  ["", "", /^Desde/, "Ingrese la fecha."],
  ["01/12/2026", "", /^Hasta/, "Ingrese la fecha."],
  ["31/02/2026", "31/12/2026", /^Desde/, /no es válida/],
  ["31/12/2026", "01/12/2026", /^Hasta/, /igual o posterior/],
])("rechaza el período «%s» a «%s» sin consultar", async (desde, hasta, campo, mensaje) => {
  const { llamadas } = await abrirReportes();
  await generar(desde, hasta);
  expect(screen.getByLabelText(campo)).toHaveAccessibleDescription(mensaje);
  expect(screen.getByLabelText(campo)).toHaveFocus();
  expect(llamadas(url())).toHaveLength(0);
});

test("filtra por tipo, producto y funcionario", async () => {
  const filtrado = url("&tipo=insumo&producto=20&usuario=2");
  const { llamadas } = await abrirReportes({ [filtrado]: [200, VACIO] });
  await screen.findByRole("option", { name: "Lancetas (desactivado)" });
  expect(screen.getByRole("option", { name: "Anti-D" })).toBeInTheDocument(); // segunda página
  await userEvent.selectOptions(screen.getByLabelText("Tipo de producto"), "Insumos");
  expect(screen.queryByRole("option", { name: "Anti-D" })).not.toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Producto"), "Lancetas (desactivado)");
  await userEvent.selectOptions(screen.getByLabelText("Funcionario"), "Usuario TENS de prueba");
  await generar();
  expect(await screen.findByText("Sin movimientos en el período")).toBeVisible();
  expect(screen.getByText("Lancetas · Usuario TENS de prueba")).toBeVisible();
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  expect(llamadas(filtrado)).toHaveLength(1);
});

test("la lista de funcionarios muestra solo a quienes registran el tipo elegido", async () => {
  await abrirReportes();
  await screen.findByRole("option", { name: "Usuario TM de prueba" });
  const funcionario = screen.getByLabelText("Funcionario");
  const opciones = () => within(funcionario).getAllByRole("option").map((o) => o.textContent);
  const tipo = screen.getByLabelText("Tipo de producto");
  expect(opciones()).toHaveLength(4);
  await userEvent.selectOptions(tipo, "Insumos");
  expect(opciones()).toEqual(["Todos", "Usuario TENS de prueba"]);
  await userEvent.selectOptions(funcionario, "Usuario TENS de prueba");
  await userEvent.selectOptions(tipo, "Reactivos");
  expect(opciones()).toEqual(["Todos", "Usuario TM de prueba"]);
  expect(funcionario).toHaveValue("");
});

test("cambiar el tipo quita el producto elegido", async () => {
  await abrirReportes();
  await screen.findByRole("option", { name: "Gasas" });
  await userEvent.selectOptions(screen.getByLabelText("Producto"), "Gasas");
  await userEvent.selectOptions(screen.getByLabelText("Tipo de producto"), "Reactivos");
  expect(screen.getByLabelText("Producto")).toHaveValue("");
});

test.each([
  ["PDF", "pdf"],
  ["Excel", "xlsx"],
])("descarga en %s lo que está en pantalla, aunque cambien los filtros", async (nombre, formato) => {
  const archivo = url(`&formato=${formato}`);
  const { llamadas } = await abrirReportes({ [archivo]: [200, "contenido"] });
  await generar();
  const boton = await screen.findByRole("button", { name: `Descargar ${nombre}` });
  await userEvent.selectOptions(screen.getByLabelText("Tipo de producto"), "Insumos");
  await userEvent.click(boton);
  await waitFor(() => expect(descargas).toEqual([`Reporte_consumo_2026-12-01_2026-12-31.${formato}`]));
  expect(llamadas(archivo)).toHaveLength(1);
  expect(URL.createObjectURL).toHaveBeenCalledWith(expect.objectContaining({ size: 11 }));
});

test("si falla la descarga, lo informa y permite reintentar", async () => {
  const archivo = url("&formato=pdf");
  const { respuestas } = await abrirReportes({
    [archivo]: error(500, "ERROR_INTERNO", "Ocurrió un problema. Intente nuevamente."),
  });
  await generar();
  const boton = await screen.findByRole("button", { name: "Descargar PDF" });
  await userEvent.click(boton);
  expect(await screen.findByText(/No se pudo descargar el archivo/)).toBeVisible();
  expect(descargas).toHaveLength(0);
  expect(within(screen.getByRole("table")).getByText("Gasas")).toBeVisible();
  respuestas[archivo] = [200, "contenido"];
  await userEvent.click(boton);
  await waitFor(() => expect(descargas).toHaveLength(1));
  expect(screen.queryByText(/No se pudo descargar/)).not.toBeInTheDocument();
});

test("si falla el reporte, muestra el mensaje y se puede generar de nuevo", async () => {
  const { respuestas } = await abrirReportes({ [url()]: "sin conexión" });
  await generar();
  expect(await screen.findByText(/No es posible conectarse/)).toBeVisible();
  respuestas[url()] = [200, REPORTE];
  await userEvent.click(screen.getByRole("button", { name: "Generar" }));
  expect(await screen.findByRole("table")).toBeVisible();
});

test("sin las listas de filtros, igual se puede generar", async () => {
  const { respuestas } = await abrirReportes({ "GET /api/usuarios?pagina=1": error(500, "ERROR_INTERNO", "x") });
  expect(await screen.findByText(/No se pudieron cargar los productos/)).toBeVisible();
  await generar();
  expect(await screen.findByRole("table")).toBeVisible();
  respuestas["GET /api/usuarios?pagina=1"] = lista([]);
  await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  expect(await screen.findByRole("option", { name: "Gasas" })).toBeInTheDocument();
});

test.each(["tens", "tm"] as const)("el rol %s no tiene acceso", async (rol) => {
  abrir({ "GET /api/auth/me": [200, sesionDe(rol)] }, "/reportes");
  expect(await screen.findByText("No tiene permiso para realizar esta acción.")).toBeVisible();
});

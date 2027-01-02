import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { Rol } from "../api/tipos";
import { abrir, error, leerConLector, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const GUANTES = {
  id: 7,
  codigoBarras: "INS-001",
  nombre: "Guantes talla M",
  tipo: "insumo",
  unidadMedida: "caja",
  stockMinimo: 20,
  stockDisponible: 12,
  activo: true,
  estados: ["por_vencer", "stock_bajo"],
  proximoVencimiento: "2027-01-22",
  loteProximo: "L-2",
};
const SIN_LOTES = {
  ...GUANTES,
  id: 8,
  codigoBarras: "INS-011",
  nombre: "Parches",
  stockMinimo: null,
  stockDisponible: 0,
  estados: ["disponible"],
  proximoVencimiento: null,
  loteProximo: null,
};
const lista = (items: unknown[], total = items.length, pagina = 1): Respuesta => [
  200,
  { items, total, pagina, porPagina: 20 },
];
const url = (filtros: string) => `GET /api/inventario?${filtros}`;
const INICIAL = url("tipo=insumo&orden=nombre&pagina=1");
const TODOS = url("orden=nombre&pagina=1");

async function abrirInventario(cambios: Record<string, Respuesta> = {}, rol: Rol = "tens") {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe(rol)],
      [INICIAL]: lista([GUANTES, SIN_LOTES]),
      [TODOS]: lista([GUANTES, SIN_LOTES]),
      ...cambios,
    },
    "/inventario",
  );
  await screen.findByRole("table");
  return api;
}
const buscador = () => screen.getByLabelText("Buscar");

test("muestra los datos y todos los estados de cada producto", async () => {
  await abrirInventario();
  expect(screen.getByText("2 productos")).toBeVisible();
  const fila = within(screen.getByRole("row", { name: /Guantes talla M/ }));
  for (const t of ["INS-001", "Insumo", "L-2", "22/01/2027", "12 cajas", "20", "Por vencer", "Stock bajo"])
    expect(fila.getByText(t)).toBeVisible();
  const otra = within(screen.getByRole("row", { name: /Parches/ }));
  expect(otra.getByText("Sin definir")).toBeVisible();
  expect(otra.getAllByText("—")).toHaveLength(2);
});

test.each<[Rol, string, string]>([
  ["tens", INICIAL, "insumo"],
  ["tm", url("tipo=reactivo&orden=nombre&pagina=1"), "reactivo"],
  ["jefatura", TODOS, ""],
])("%s abre con su filtro y puede ver todos los tipos", async (rol, primera, tipo) => {
  const { llamadas } = await abrirInventario({ [primera]: lista([GUANTES]) }, rol);
  expect(llamadas(primera)).toHaveLength(1);
  expect(screen.getByLabelText("Tipo")).toHaveValue(tipo);
  await userEvent.selectOptions(screen.getByLabelText("Tipo"), "");
  await waitFor(() => expect(llamadas(TODOS)).toHaveLength(1));
});

test("busca al escribir y pide al menos 2 caracteres", async () => {
  const consulta = url("q=gu&tipo=insumo&orden=nombre&pagina=1");
  const { llamadas } = await abrirInventario({ [consulta]: lista([GUANTES]) });
  expect(buscador()).toHaveFocus();
  await userEvent.type(buscador(), "g");
  await waitFor(() => expect(buscador()).toHaveAccessibleDescription(/al menos 2/));
  await userEvent.type(buscador(), "u");
  expect(await screen.findByText("1 producto")).toBeVisible();
  expect(llamadas(consulta)).toHaveLength(1);
  expect(buscador()).toBeValid();
});

test("filtra por estado, sin perder los otros filtros, y vuelve a la página 1", async () => {
  const pagina2 = url("tipo=insumo&orden=nombre&pagina=2");
  await abrirInventario({
    [INICIAL]: lista([GUANTES], 21),
    [pagina2]: lista([SIN_LOTES], 21, 2),
    [url("tipo=insumo&estado=vencido&orden=nombre&pagina=1")]: lista([]),
  });
  expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  expect(await screen.findByText("Página 2 de 2")).toBeVisible();
  expect(screen.getByRole("button", { name: "Siguiente" })).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText("Estado"), "vencido");
  expect(await screen.findByText("No se encontraron productos.")).toBeVisible();
  expect(screen.getByLabelText("Estado")).toHaveValue("vencido");
  await userEvent.click(screen.getByRole("button", { name: "Quitar filtros" }));
  expect(await screen.findByText("2 productos")).toBeVisible();
  expect(screen.getByLabelText("Tipo")).toHaveValue("");
});

test("filtra por fecha de vencimiento y valida las fechas", async () => {
  const consulta = url(
    "tipo=insumo&venceDesde=2027-01-01&venceHasta=2027-01-31&orden=nombre&pagina=1",
  );
  await abrirInventario({
    [url("tipo=insumo&venceDesde=2027-01-01&orden=nombre&pagina=1")]: lista([GUANTES]),
    [consulta]: lista([]),
  });
  const hasta = screen.getByLabelText("Vence hasta");
  await userEvent.type(screen.getByLabelText("Vence desde"), "01012027");
  await userEvent.tab();
  expect(screen.getByLabelText("Vence desde")).toHaveValue("01/01/2027");
  await userEvent.type(hasta, "31/02/2027{Enter}");
  expect(hasta).toHaveAccessibleDescription(/no es válida/);
  await userEvent.clear(hasta);
  await userEvent.type(hasta, "31/12/2026{Enter}");
  expect(hasta).toHaveAccessibleDescription(/igual o posterior/);
  await userEvent.clear(hasta);
  await userEvent.type(hasta, "31/01/2027{Enter}");
  expect(await screen.findByText("No se encontraron productos.")).toBeVisible();
});

test("ordena por columna, ascendente y descendente", async () => {
  await abrirInventario({
    [url("tipo=insumo&orden=stockDisponible&pagina=1")]: lista([SIN_LOTES, GUANTES]),
    [url("tipo=insumo&orden=-stockDisponible&pagina=1")]: lista([GUANTES, SIN_LOTES]),
  });
  const columna = () => screen.getByRole("columnheader", { name: "Stock disponible" });
  const primera = () => screen.getAllByRole("row")[1];
  await userEvent.click(within(columna()).getByRole("button"));
  expect(columna()).toHaveAttribute("aria-sort", "ascending");
  await waitFor(() => expect(primera()).toHaveTextContent("Parches"));
  await userEvent.click(within(columna()).getByRole("button"));
  expect(columna()).toHaveAttribute("aria-sort", "descending");
  await waitFor(() => expect(primera()).toHaveTextContent("Guantes"));
});

test("muestra los lotes del producto, incluidos los vencidos", async () => {
  const lote = { stock: 5, sugerido: false };
  await abrirInventario({
    "GET /api/productos/7/lotes?incluirVencidos=true": [
      200,
      {
        lotes: [
          { ...lote, id: 1, codigoLote: "L-1", fechaVencimiento: "2027-01-01", diasRestantes: -1, estado: "vencido" },
          { ...lote, id: 2, codigoLote: "L-2", fechaVencimiento: "2027-01-22", diasRestantes: 20, estado: "por_vencer" },
        ],
      },
    ],
    "GET /api/productos/8/lotes?incluirVencidos=true": [200, { lotes: [] }],
  });
  const abrirFila = screen.getByRole("button", { name: /Guantes talla M/ });
  await userEvent.click(abrirFila);
  const tabla = within(await screen.findByRole("table", { name: "Lotes de Guantes talla M" }));
  expect(tabla.getByRole("row", { name: /L-1.*venció hace 1 día.*5 cajas.*Vencido/ })).toBeVisible();
  expect(tabla.getByRole("row", { name: /L-2.*vence en 20 días/ })).toBeVisible();
  await userEvent.click(abrirFila);
  expect(screen.queryByRole("table", { name: /Lotes/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /Parches/ }));
  expect(await screen.findByText("No quedan lotes con stock.")).toBeVisible();
});

test("un código leído se busca en todo el catálogo, sin los filtros", async () => {
  await abrirInventario({ [url("q=REA-003&orden=nombre&pagina=1")]: lista([GUANTES]) });
  leerConLector("REA-003");
  expect(await screen.findByText("1 producto")).toBeVisible();
  expect(buscador()).toHaveValue("REA-003");
  expect(screen.getByLabelText("Tipo")).toHaveValue("");
});

test.each([
  [404, "PRODUCTO_NO_ENCONTRADO", "No se encontró un producto con ese código de barras."],
  [409, "PRODUCTO_INACTIVO", "El producto está desactivado."],
])("un código leído que no aparece explica el motivo (%s)", async (estado, codigo, mensaje) => {
  await abrirInventario({
    [url("q=INS-999&orden=nombre&pagina=1")]: lista([]),
    "GET /api/productos?codigo=INS-999": error(estado, codigo, mensaje),
  });
  leerConLector("INS-999");
  expect(await screen.findByText(mensaje)).toBeVisible();
});

test("si falla la consulta, lo informa y permite reintentar", async () => {
  const { respuestas } = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("tens")],
      [INICIAL]: error(500, "ERROR_INTERNO", "Ocurrió un problema."),
    },
    "/inventario",
  );
  expect(await screen.findByText(/No es posible consultar el stock/)).toBeVisible();
  respuestas[INICIAL] = lista([GUANTES]);
  await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  expect(await screen.findByText("1 producto")).toBeVisible();
});

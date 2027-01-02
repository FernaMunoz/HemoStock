import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { Rol } from "../api/tipos";
import { abrir, error, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const PARCHES = { id: 8, codigoBarras: "INS-011", nombre: "Parches", tipo: "insumo", unidadMedida: "caja", stockMinimo: 5, stockDisponible: 0, activo: true, estados: ["stock_bajo"], proximoVencimiento: null, loteProximo: null };
const LANCETAS = { ...PARCHES, id: 12, codigoBarras: "INS-012", nombre: "Lancetas", activo: false };
const ANTI_D = { ...PARCHES, id: 20, codigoBarras: "REA-003", nombre: "Anti-D", tipo: "reactivo" };

const lista = (items: unknown[]): Respuesta => [200, { items, total: items.length, pagina: 1, porPagina: 20 }];
const INSUMOS = "GET /api/inventario?tipo=insumo&orden=nombre&pagina=1";
const TODOS = "GET /api/inventario?orden=nombre&pagina=1";
const DESACTIVADOS = "GET /api/inventario?tipo=insumo&activo=false&orden=nombre&pagina=1";
const GUARDAR = "PUT /api/productos/8";
const ALERTAS = "GET /api/alertas?orden=tipo";
const sinLotes = (id: number) => ({ [`GET /api/productos/${id}/lotes?incluirVencidos=true`]: [200, { lotes: [] }] as Respuesta });

async function abrirInventario(cambios: Record<string, Respuesta> = {}, rol: Rol = "tens") {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe(rol)],
      [INSUMOS]: lista([PARCHES]),
      [TODOS]: lista([PARCHES, ANTI_D]),
      [DESACTIVADOS]: lista([LANCETAS]),
      [GUARDAR]: [200, PARCHES],
      ...sinLotes(8),
      ...sinLotes(12),
      ...sinLotes(20),
      ...cambios,
    },
    "/inventario",
  );
  await screen.findByRole("table");
  return api;
}
const pulsar = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));
const dialogo = () => within(screen.getByRole("dialog"));
const editar = async () => {
  await pulsar(/^Parches/);
  await pulsar("Editar producto");
};

test("edita el nombre y envía solo lo que cambió", async () => {
  const { enviado, llamadas } = await abrirInventario();
  await editar();
  const nombre = dialogo().getByLabelText(/^Nombre del producto/);
  expect(nombre).toHaveValue("Parches");
  await userEvent.type(nombre, " adhesivos");
  await pulsar("Guardar");
  expect(await screen.findByText("Cambios guardados: Parches adhesivos.")).toBeVisible();
  expect(enviado(GUARDAR)).toEqual({ nombre: "Parches adhesivos" });
  await waitFor(() => expect(llamadas(INSUMOS)).toHaveLength(2));
});

test("al cambiar la unidad, advierte que las cantidades no se convierten", async () => {
  const { enviado } = await abrirInventario();
  await editar();
  expect(dialogo().queryByText(/no se convierten/)).not.toBeInTheDocument();
  await userEvent.selectOptions(dialogo().getByLabelText(/^Unidad de medida/), "Unidad");
  expect(dialogo().getByText(/no se convierten/)).toBeInTheDocument();
  await pulsar("Guardar");
  await screen.findByText(/Cambios guardados/);
  expect(enviado(GUARDAR)).toEqual({ unidadMedida: "unidad" });
});

test("rechaza un nombre vacío y no envía si no hay cambios", async () => {
  const { llamadas } = await abrirInventario();
  await editar();
  await pulsar("Guardar");
  expect(dialogo().getByText("No hay cambios para guardar.")).toBeInTheDocument();
  const nombre = dialogo().getByLabelText(/^Nombre del producto/);
  await userEvent.clear(nombre);
  await pulsar("Guardar");
  expect(nombre).toHaveAccessibleDescription(/Ingrese el nombre/);
  expect(nombre).toHaveFocus();
  expect(llamadas(GUARDAR)).toHaveLength(0);
});

test("desactiva con confirmación y actualiza las alertas", async () => {
  const { enviado, llamadas, respuestas } = await abrirInventario();
  await pulsar(/^Parches/);
  await pulsar("Desactivar");
  expect(dialogo().getByText(/Sus movimientos se conservan/)).toBeInTheDocument();
  expect(llamadas(GUARDAR)).toHaveLength(0);
  const antes = llamadas(ALERTAS).length;
  respuestas[INSUMOS] = lista([]);
  await userEvent.click(dialogo().getByRole("button", { name: "Desactivar" }));
  expect(await screen.findByText(/Parches quedó desactivado/)).toBeVisible();
  expect(enviado(GUARDAR)).toEqual({ activo: false });
  await waitFor(() => expect(llamadas(ALERTAS).length).toBeGreaterThan(antes));
  expect(screen.getByLabelText("Buscar")).toHaveFocus();
});

test("con stock no se puede desactivar: explica qué hacer", async () => {
  await abrirInventario({ [GUARDAR]: error(409, "PRODUCTO_CON_STOCK", "El producto tiene stock. Registre primero la salida.") });
  await pulsar(/^Parches/);
  await pulsar("Desactivar");
  await userEvent.click(dialogo().getByRole("button", { name: "Desactivar" }));
  expect(await dialogo().findByText(/Registre primero la salida/)).toBeInTheDocument();
});

test("muestra los desactivados y los reactiva", async () => {
  const { enviado } = await abrirInventario({ "PUT /api/productos/12": [200, LANCETAS] });
  await userEvent.selectOptions(screen.getByLabelText("Estado"), "Desactivado");
  await pulsarCuandoAparezca(/^Lancetas/);
  expect(within(screen.getByRole("row", { name: /^Lancetas/ })).getByText("Desactivado")).toBeVisible();
  expect(screen.queryByRole("link", { name: /corregir sus movimientos/ })).not.toBeInTheDocument();
  await pulsar("Reactivar");
  await userEvent.click(dialogo().getByRole("button", { name: "Reactivar" }));
  expect(await screen.findByText(/Lancetas está activo nuevamente/)).toBeVisible();
  expect(enviado("PUT /api/productos/12")).toEqual({ activo: true });
});

const pulsarCuandoAparezca = async (name: RegExp) =>
  userEvent.click(await screen.findByRole("button", { name }));

test("no ofrece editar productos del otro tipo", async () => {
  await abrirInventario();
  await userEvent.selectOptions(screen.getByLabelText("Tipo"), "Todos");
  await pulsarCuandoAparezca(/^Anti-D/);
  await screen.findByText("No quedan lotes con stock.");
  expect(screen.queryByRole("button", { name: "Editar producto" })).not.toBeInTheDocument();
});

test("la jefatura consulta, pero no edita el catálogo", async () => {
  await abrirInventario({}, "jefatura");
  await pulsar(/^Parches/);
  await screen.findByText("No quedan lotes con stock.");
  expect(screen.queryByRole("button", { name: "Editar producto" })).not.toBeInTheDocument();
  expect(screen.queryByRole("option", { name: "Desactivado" })).not.toBeInTheDocument();
});

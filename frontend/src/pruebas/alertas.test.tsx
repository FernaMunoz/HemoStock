import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { Rol } from "../api/tipos";
import { abrir, error, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const BASE = {
  stockDisponible: 100,
  stockMinimo: 30,
  activa: true,
  creadaEn: "2027-01-01T07:00:02-03:00",
  revisadaPor: null,
  revisadaEn: null,
  cerradaEn: null,
};
const VENCIDA = {
  ...BASE,
  id: 1,
  tipo: "vencido",
  producto: { id: 3, nombre: "Agujas 21G", tipo: "insumo" },
  lote: { id: 30, codigoLote: "L-VENCIDO", fechaVencimiento: "2026-12-28", stock: 10 },
  diasRestantes: -5,
};
const STOCK = {
  ...BASE,
  id: 2,
  tipo: "stock_bajo",
  producto: { id: 4, nombre: "Parches", tipo: "insumo" },
  lote: null,
  diasRestantes: null,
  stockDisponible: 3,
  stockMinimo: 5,
};
const REVISADA = {
  ...VENCIDA,
  revisadaPor: { id: 1, nombreCompleto: "Usuario tens de prueba" },
  revisadaEn: "2027-01-02T10:30:00-03:00",
};
const lista = (items: unknown[], total = items.length): Respuesta => [
  200,
  { items, total, pagina: 1, porPagina: 20, resumen: { vencido: 1, proximo_vencimiento: 0, stock_bajo: 1 } },
];
const url = (resto: string) => `GET /api/alertas?${resto}`;
const PANEL = url("orden=tipo");
const ACTIVAS = url("activa=true&orden=tipo&pagina=1");

async function abrirAlertas(cambios: Record<string, Respuesta> = {}, rol: Rol = "tens", ruta = "/alertas") {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe(rol)],
      [PANEL]: lista([VENCIDA, STOCK]),
      [ACTIVAS]: lista([VENCIDA, STOCK]),
      ...cambios,
    },
    ruta,
  );
  await screen.findByRole("table");
  return api;
}
const fila = (nombre: RegExp) => within(screen.getByRole("row", { name: nombre }));
const filtro = (nombre: string) => screen.getByLabelText(nombre);

test("muestra los datos de cada alerta según su tipo", async () => {
  await abrirAlertas();
  expect(screen.getByText("2 alertas activas")).toBeVisible();
  for (const t of ["Vencido", "L-VENCIDO", "(venció hace 5 días)", "10"])
    expect(fila(/Agujas/).getByText(t)).toBeVisible();
  for (const t of ["Stock bajo", "3", "5"]) expect(fila(/Parches/).getByText(t)).toBeVisible();
});

test("filtra por tipo de alerta", async () => {
  await abrirAlertas({ [url("activa=true&orden=tipo&pagina=1&tipo=stock_bajo")]: lista([STOCK]) });
  await userEvent.selectOptions(filtro("Tipo de alerta"), "stock_bajo");
  expect(await screen.findByText("1 alerta activa")).toBeVisible();
});

test("la jefatura filtra por tipo de producto; los demás ven solo el suyo", async () => {
  await abrirAlertas(
    { [url("activa=true&orden=tipo&pagina=1&tipoProducto=reactivo")]: lista([]) },
    "jefatura",
  );
  expect(screen.getByRole("columnheader", { name: "Tipo" })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Agujas 21G" }));
  expect(screen.queryByRole("button", { name: /Dar de baja/ })).not.toBeInTheDocument();
  await userEvent.selectOptions(filtro("Tipo de producto"), "reactivo");
  expect(await screen.findByText("No se encontraron alertas.")).toBeVisible();
});

test("el TENS no tiene filtro por tipo de producto", async () => {
  await abrirAlertas();
  expect(screen.queryByLabelText("Tipo de producto")).not.toBeInTheDocument();
});

test("marca como revisada: la alerta sigue activa y muestra quién y cuándo", async () => {
  const { llamadas } = await abrirAlertas({ "PATCH /api/alertas/1/revisada": [200, REVISADA] });
  await userEvent.click(screen.getByRole("button", { name: /Marcar como revisada: Vencido, Agujas/ }));
  expect(await fila(/Agujas/).findByText("Revisada")).toBeVisible();
  expect(llamadas("PATCH /api/alertas/1/revisada")).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", { name: "Agujas 21G" }));
  expect(screen.getByText("02/01/2027 10:30, por Usuario tens de prueba")).toBeVisible();
});

test("si no se puede marcar, muestra el motivo", async () => {
  await abrirAlertas({
    "PATCH /api/alertas/1/revisada": error(404, "NO_ENCONTRADO", "No existe la alerta indicada."),
  });
  await userEvent.click(screen.getByRole("button", { name: /Marcar.*Agujas/ }));
  expect(await screen.findByText("No existe la alerta indicada.")).toBeVisible();
});

test("muestra el historial de las cerradas", async () => {
  const cerrada = { ...REVISADA, activa: false, cerradaEn: "2027-01-02T11:45:00-03:00" };
  await abrirAlertas({ [url("activa=false&orden=-cerradaEn&pagina=1")]: lista([cerrada]) });
  await userEvent.selectOptions(filtro("Mostrar"), "cerradas");
  expect(await screen.findByText("1 alerta cerrada")).toBeVisible();
  expect(fila(/Agujas/).getByText("02/01/2027 11:45")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Marcar/ })).not.toBeInTheDocument();
});

test("desde un lote vencido se abre su baja, con el motivo listo", async () => {
  const agujas = { id: 3, codigoBarras: "INS-003", nombre: "Agujas 21G", tipo: "insumo", unidadMedida: "caja", stockMinimo: 30, stockDisponible: 100, activo: true };
  const otro = { id: 31, codigoLote: "L-OTRO", fechaVencimiento: "2030-01-01", stock: 100, diasRestantes: 1095, estado: "disponible", sugerido: true };
  const vencido = { ...VENCIDA.lote, diasRestantes: -5, estado: "vencido", sugerido: false };
  await abrirAlertas({
    "GET /api/productos/3/lotes?incluirVencidos=true": [200, { producto: agujas, lotes: [vencido, otro] }],
  });
  await userEvent.click(screen.getByRole("button", { name: "Agujas 21G" }));
  await userEvent.click(screen.getByRole("button", { name: "Dar de baja el lote" }));
  expect(await screen.findByRole("radio", { name: /L-VENCIDO/ })).toBeChecked();
  expect(screen.getByRole("radio", { name: /^Baja/ })).toBeChecked();
  expect(screen.getByLabelText(/Motivo/)).toHaveValue("vencido");
  expect(screen.getByLabelText(/Código de barras/, { selector: "input" })).toHaveValue("INS-003");
  await waitFor(() => expect(screen.getByLabelText(/^Cantidad/)).toHaveFocus());
});

test("Inicio resume lo más urgente y enlaza cada tipo", async () => {
  abrir({
    "GET /api/auth/me": [200, sesionDe("tens")],
    [PANEL]: lista([{ ...VENCIDA, id: 9, diasRestantes: -1 }, VENCIDA, STOCK]),
    [url("activa=true&orden=tipo&pagina=1&tipo=vencido")]: lista([VENCIDA]),
  });
  expect(await screen.findByText("Agujas 21G: lote L-VENCIDO, venció hace 5 días")).toBeVisible();
  expect(screen.getByText("Parches: quedan 3 (mínimo 5)")).toBeVisible();
  const urgentes = within(screen.getByRole("region", { name: "Lo más urgente" })).getAllByRole("listitem");
  expect(urgentes.map((u) => /hace (\d+)/.exec(u.textContent!)?.[1])).toEqual(["5", "1", undefined]);
  await userEvent.click(screen.getByRole("link", { name: /Lotes vencidos/ }));
  expect(await screen.findByText("1 alerta activa")).toBeVisible();
  expect(filtro("Tipo de alerta")).toHaveValue("vencido");
});

test("sin alertas, lo dice; si falla, permite reintentar", async () => {
  const { respuestas } = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("tens")],
      [PANEL]: lista([]),
      [ACTIVAS]: error(500, "ERROR_INTERNO", "Ocurrió un problema."),
    },
    "/alertas",
  );
  expect(await screen.findByText("Ocurrió un problema.")).toBeVisible();
  respuestas[ACTIVAS] = lista([]);
  await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  expect(await screen.findByText("No hay alertas pendientes.")).toBeVisible();
});

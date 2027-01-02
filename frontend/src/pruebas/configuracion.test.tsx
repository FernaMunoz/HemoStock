import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { leerHora } from "../formato";
import { abrir, error, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const GASAS = { id: 3, codigoBarras: "INS-008", nombre: "Gasas", tipo: "insumo", unidadMedida: "caja", stockMinimo: 50, stockDisponible: 210, activo: true };
const BOLSAS = { id: 10, codigoBarras: "INS-010", nombre: "Bolsas", tipo: "insumo", unidadMedida: "unidad", stockMinimo: null, stockDisponible: 25, activo: true };
const VALORES = {
  plazoAvisoDias: 30,
  horaRevision: "07:00",
  actualizadoPor: { id: 1, nombreCompleto: "Usuario jefatura de prueba" },
  actualizadoEn: "2026-12-15T12:00:00-03:00",
  productosPendientes: [{ id: 10, codigoBarras: "INS-010", nombre: "Bolsas", tipo: "insumo" }],
};
const CONFIG = "GET /api/configuracion";
const GUARDAR = "PUT /api/configuracion";
const LISTA = "GET /api/inventario?orden=nombre&pagina=1";
const ALERTAS = "GET /api/alertas?orden=tipo";
const minimo = (id: number) => `PUT /api/productos/${id}/stock-minimo`;
const lista = (items: unknown[], total = items.length): Respuesta => [200, { items, total, pagina: 1, porPagina: 20 }];

async function abrirConfiguracion(cambios: Record<string, Respuesta> = {}) {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("jefatura")],
      [CONFIG]: [200, VALORES],
      [GUARDAR]: [200, { ...VALORES, plazoAvisoDias: 45 }],
      [LISTA]: lista([BOLSAS, GASAS]),
      "GET /api/productos?codigo=INS-008": [200, GASAS],
      "GET /api/productos?codigo=INS-010": [200, BOLSAS],
      [minimo(3)]: [200, GASAS],
      [minimo(10)]: [200, BOLSAS],
      ...cambios,
    },
    "/configuracion",
  );
  await screen.findByRole("table");
  return api;
}
const plazo = () => screen.getByLabelText(/^Plazo de aviso/, { selector: "input" });
const hora = () => screen.getByLabelText(/^Hora de la revisión/, { selector: "input" });
const escribir = async (campo: HTMLElement, valor: string) => {
  await userEvent.clear(campo);
  if (valor) await userEvent.type(campo, valor);
};
const pulsar = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));
const abrirStock = async (nombre: string | RegExp) => {
  await pulsar(nombre);
  return within(await screen.findByRole("dialog", { name: "Stock mínimo" }));
};
const CAMBIAR_GASAS = "Cambiar el stock mínimo de Gasas";

test("muestra los valores actuales, quién los cambió y los productos pendientes", async () => {
  await abrirConfiguracion();
  expect(plazo()).toHaveValue("30");
  expect(hora()).toHaveValue("07:00");
  expect(screen.getByText("Último cambio: 15/12/2026 12:00, Usuario jefatura de prueba")).toBeVisible();
  expect(screen.getByText(/Hay 1 producto sin stock mínimo/)).toBeVisible();
  expect(screen.getByRole("button", { name: /Bolsas.*Definir stock mínimo/ })).toBeVisible();
});

test("cambia el plazo, con confirmación, y actualiza las alertas", async () => {
  const { enviado, llamadas } = await abrirConfiguracion();
  await escribir(plazo(), "45");
  await pulsar("Guardar");
  expect(within(screen.getByRole("dialog")).getByText("De 30 días a 45 días")).toBeInTheDocument();
  expect(llamadas(GUARDAR)).toHaveLength(0);
  // Dentro de otro formulario, el navegador recarga la página al confirmar
  expect(document.querySelector("form form")).toBeNull();
  const antes = llamadas(ALERTAS).length;
  await pulsar("Confirmar");
  expect(await screen.findByText(/Cambios guardados/)).toBeVisible();
  expect(enviado(GUARDAR)).toEqual({ plazoAvisoDias: 45 }); // sin la hora, que no cambió
  await waitFor(() => expect(llamadas(ALERTAS).length).toBeGreaterThan(antes));
});

test("cambia la hora, y acepta que se escriba sin el cero", async () => {
  const { enviado } = await abrirConfiguracion({ [GUARDAR]: [200, { ...VALORES, horaRevision: "06:30" }] });
  await escribir(hora(), "6:30");
  await pulsar("Guardar");
  await pulsar("Confirmar");
  await screen.findByText(/Cambios guardados/);
  expect(enviado(GUARDAR)).toEqual({ horaRevision: "06:30" });
  expect(hora()).toHaveValue("06:30");
});

test.each(["0", "181", "", "-5", "2,5"])("rechaza el plazo «%s» e indica el rango", async (valor) => {
  await abrirConfiguracion();
  await escribir(plazo(), valor);
  await pulsar("Guardar");
  expect(plazo()).toHaveAccessibleDescription(/entre 1 y 180/);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("lee la hora en formato de 24 horas", () => {
  expect(["7:05", "0730", "23:59", "00:00"].map(leerHora)).toEqual(["07:05", "07:30", "23:59", "00:00"]);
  expect(["24:00", "12:60", "7", "", "7 am"].map(leerHora)).toEqual([null, null, null, null, null]);
});

test("rechaza una hora inválida", async () => {
  await abrirConfiguracion();
  await escribir(hora(), "24:00");
  await pulsar("Guardar");
  expect(hora()).toHaveAccessibleDescription(/entre 00:00 y 23:59/);
  expect(hora()).toHaveFocus();
});

test("sin cambios, no envía nada", async () => {
  const { llamadas } = await abrirConfiguracion();
  await pulsar("Guardar");
  expect(screen.getByText("No hay cambios para guardar.")).toBeVisible();
  expect(llamadas(GUARDAR)).toHaveLength(0);
});

test("si no se pudo guardar, lo informa y conserva lo escrito", async () => {
  await abrirConfiguracion({ [GUARDAR]: "sin conexión" });
  await escribir(plazo(), "45");
  await pulsar("Guardar");
  await pulsar("Confirmar");
  expect(await screen.findByText(/no se completó/)).toBeVisible();
  expect(plazo()).toHaveValue("45");
});

test("cambia el stock mínimo y avisa si quedará con alerta", async () => {
  const { enviado, llamadas } = await abrirConfiguracion();
  const dialogo = await abrirStock(CAMBIAR_GASAS);
  const campo = dialogo.getByLabelText(/Nuevo stock mínimo \(caja\)/);
  expect(campo).toHaveValue("50");
  await escribir(campo, "210");
  expect(dialogo.getByText(/quedará con alerta de stock bajo/)).toBeInTheDocument();
  await userEvent.click(dialogo.getByRole("button", { name: "Guardar" }));
  expect(await screen.findByText("Stock mínimo de Gasas: 210 cajas.")).toBeVisible();
  expect(enviado(minimo(3))).toEqual({ stockMinimo: 210 });
  await waitFor(() => expect(llamadas(LISTA)).toHaveLength(2));
});

test("se puede cerrar sin guardar", async () => {
  await abrirConfiguracion();
  const dialogo = await abrirStock(CAMBIAR_GASAS);
  await userEvent.click(dialogo.getByRole("button", { name: "Cancelar" }));
  expect(screen.getByRole("button", { name: CAMBIAR_GASAS })).toBeEnabled();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("define el de un producto pendiente, que sale de la lista", async () => {
  const { respuestas, enviado } = await abrirConfiguracion();
  const dialogo = await abrirStock(/Definir stock mínimo/);
  const campo = dialogo.getByLabelText(/Nuevo stock mínimo/);
  expect(campo).toHaveValue("");
  respuestas[CONFIG] = [200, { ...VALORES, productosPendientes: [] }];
  await userEvent.type(campo, "0{Enter}"); // cero es válido
  await waitFor(() => expect(screen.queryByText(/sin stock mínimo/)).not.toBeInTheDocument());
  expect(enviado(minimo(10))).toEqual({ stockMinimo: 0 });
  expect(screen.getByLabelText("Buscar producto")).toHaveFocus();
});

test.each(["", "-1", "1,5", "1000001"])("rechaza el stock mínimo «%s»", async (valor) => {
  const { llamadas } = await abrirConfiguracion();
  const dialogo = await abrirStock(CAMBIAR_GASAS);
  const campo = dialogo.getByLabelText(/Nuevo stock mínimo/);
  await escribir(campo, valor);
  await userEvent.click(dialogo.getByRole("button", { name: "Guardar" }));
  expect(campo).toHaveAccessibleDescription(/entre 0 y 1\.000\.000/);
  expect(llamadas(minimo(3))).toHaveLength(0);
});

test("busca un producto y vuelve a la lista completa", async () => {
  await abrirConfiguracion({ "GET /api/inventario?q=gas&orden=nombre&pagina=1": lista([GASAS]) });
  await userEvent.type(screen.getByLabelText("Buscar producto"), "gas{Enter}");
  expect(await screen.findByText("1 producto")).toBeVisible();
  await pulsar("Ver todos");
  expect(await screen.findByText("2 productos")).toBeVisible();
});

test("si no carga, permite reintentar", async () => {
  const { respuestas } = abrir(
    { "GET /api/auth/me": [200, sesionDe("jefatura")], [CONFIG]: error(500, "ERROR_INTERNO", "Ocurrió un problema."), [LISTA]: lista([GASAS]) },
    "/configuracion",
  );
  expect(await screen.findByText("Ocurrió un problema.")).toBeVisible();
  respuestas[CONFIG] = [200, VALORES];
  await pulsar("Reintentar");
  expect(await screen.findByRole("table")).toBeVisible();
});

test.each(["tens", "tm"] as const)("el rol %s no tiene acceso", async (rol) => {
  abrir({ "GET /api/auth/me": [200, sesionDe(rol)] }, "/configuracion");
  expect(await screen.findByText("No tiene permiso para realizar esta acción.")).toBeVisible();
});

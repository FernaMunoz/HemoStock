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
  stockMinimo: 5,
  stockDisponible: 65,
  activo: true,
};
const PRONTO = { id: 1, codigoLote: "L-PRONTO", fechaVencimiento: "2027-01-22", stock: 15, diasRestantes: 20, estado: "por_vencer", sugerido: true };
const LEJANO = { id: 2, codigoLote: "L-LEJANO", fechaVencimiento: "2030-06-30", stock: 50, diasRestantes: 1275, estado: "disponible", sugerido: false };
const VENCIDO = { id: 3, codigoLote: "L-VENCIDO", fechaVencimiento: "2026-12-28", stock: 10, diasRestantes: -5, estado: "vencido", sugerido: false };

const BUSCAR = "GET /api/productos?codigo=INS-001";
const LOTES = "GET /api/productos/7/lotes?incluirVencidos=true";
const GUARDAR = "POST /api/movimientos/salidas";
const conLotes = (...lotes: unknown[]): Respuesta => [200, { producto: GUANTES, lotes }];

async function abrirSalida(cambios: Record<string, Respuesta> = {}, rol: Rol = "tens") {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe(rol)],
      [BUSCAR]: [200, GUANTES],
      [LOTES]: conLotes(PRONTO, LEJANO),
      [GUARDAR]: [201, { producto: GUANTES.nombre, lote: "L-PRONTO", stockLote: 14, advertencias: [] }],
      ...cambios,
    },
    "/salida",
  );
  await waitFor(() => expect(codigo()).toHaveFocus());
  return api;
}
const codigo = () => screen.getByLabelText(/Código de barras/, { selector: "input" });
const cantidad = () => screen.getByLabelText(/^Cantidad/);
const lote = (nombre: RegExp) => screen.getByRole("radio", { name: nombre });
const elegirBaja = () => userEvent.click(screen.getByRole("radio", { name: /^Baja/ }));
const leerProducto = async () => {
  leerConLector("INS-001");
  await screen.findByRole("heading", { name: GUANTES.nombre });
};
const confirmar = (que = "salida") =>
  userEvent.click(screen.getByRole("button", { name: `Confirmar ${que}` }));
const aceptar = () =>
  userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Confirmar" }));

test("registra un uso: lote sugerido y cantidad 1 por defecto", async () => {
  const { enviado, llamadas } = await abrirSalida();
  await leerProducto();
  expect(lote(/L-PRONTO.*Sugerido/)).toBeChecked();
  expect(lote(/L-PRONTO/)).toHaveFocus();
  expect(cantidad()).toHaveValue("1");
  await userEvent.keyboard("{Enter}");
  const dialogo = within(screen.getByRole("dialog", { name: "Confirmar salida" }));
  for (const t of ["Uso", "Guantes talla M", "L-PRONTO", "22/01/2027", "1 caja", "14 cajas"])
    expect(dialogo.getByText(t)).toBeInTheDocument();
  expect(llamadas(GUARDAR)).toHaveLength(0);
  await aceptar();
  expect(await screen.findByText(/Salida registrada.*lote L-PRONTO: 14 cajas/)).toBeVisible();
  expect(enviado(GUARDAR)).toEqual({
    tipo: "uso",
    loteId: 1,
    cantidad: 1,
    motivoBaja: null,
    comentario: null,
    idCliente: expect.stringMatching(/^[0-9a-f-]{36}$/),
  });
  await waitFor(() => expect(codigo()).toHaveFocus());
  expect(codigo()).toHaveValue("");
});

test("permite otro lote, con una advertencia", async () => {
  await abrirSalida();
  await leerProducto();
  await userEvent.click(lote(/L-LEJANO/));
  expect(screen.getByText(/El lote L-PRONTO vence antes/)).toBeVisible();
  await confirmar();
  expect(within(screen.getByRole("dialog")).getByText(/vence antes/)).toBeInTheDocument();
});

test.each([
  ["0", /mayor que cero/],
  ["1,5", /mayor que cero/],
  ["16", /supera el stock del lote \(15 cajas\)/],
])("rechaza la cantidad «%s»", async (valor, motivo) => {
  await abrirSalida();
  await leerProducto();
  await userEvent.clear(cantidad());
  await userEvent.type(cantidad(), valor);
  await userEvent.tab();
  expect(cantidad()).toHaveAccessibleDescription(motivo);
  await confirmar();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("un lote vencido no se puede usar y ofrece darlo de baja", async () => {
  const { enviado } = await abrirSalida({ [LOTES]: conLotes(VENCIDO, PRONTO) });
  await leerProducto();
  expect(screen.queryByRole("radio", { name: /L-VENCIDO/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Dar de baja L-VENCIDO" }));
  expect(screen.getByRole("radio", { name: /^Baja/ })).toBeChecked();
  expect(lote(/L-VENCIDO/)).toBeChecked();
  expect(screen.getByLabelText(/Motivo/)).toHaveValue("vencido");
  await confirmar("baja");
  await aceptar();
  expect(await screen.findByText(/Baja registrada/)).toBeVisible();
  expect(enviado(GUARDAR)).toMatchObject({ tipo: "baja", loteId: 3, motivoBaja: "vencido" });
});

test("una baja exige elegir el lote y el motivo, y admite un comentario", async () => {
  const { enviado } = await abrirSalida({ [LOTES]: conLotes(VENCIDO, PRONTO) });
  await elegirBaja();
  leerConLector("INS-001"); // el foco quedó en «Baja», no en el código
  await screen.findByRole("heading", { name: GUANTES.nombre });
  await confirmar("baja");
  expect(screen.getByText("Seleccione el lote.")).toBeVisible();
  expect(screen.getByLabelText(/Motivo/)).toBeInvalid();
  await userEvent.click(lote(/L-PRONTO/));
  await userEvent.selectOptions(screen.getByLabelText(/Motivo/), "danado");
  await userEvent.type(screen.getByLabelText(/Comentario/), "Caja mojada");
  await confirmar("baja");
  await aceptar();
  await screen.findByText(/Baja registrada/);
  expect(enviado(GUARDAR)).toMatchObject({
    tipo: "baja",
    loteId: 1,
    motivoBaja: "danado",
    comentario: "Caja mojada",
  });
});

test("sin stock: bloquea la salida y avisa de una posible diferencia", async () => {
  await abrirSalida({ [LOTES]: conLotes() });
  await leerProducto();
  expect(screen.getByText(/Puede haber una diferencia con el stock físico/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Confirmar salida" })).toBeDisabled();
});

test("leer otra vez el código pregunta si es una segunda unidad", async () => {
  await abrirSalida();
  await leerProducto();
  await userEvent.click(cantidad());
  leerConLector("INS-001");
  await userEvent.click(
    within(screen.getByRole("dialog", { name: /dos veces/ })).getByRole("button", { name: "Sí, sumar 1" }),
  );
  expect(cantidad()).toHaveValue("2"); // el código no queda escrito en la cantidad
});

test("leer el lote lo selecciona; un código ajeno se informa", async () => {
  await abrirSalida();
  await leerProducto();
  leerConLector("L-LEJANO");
  expect(lote(/L-LEJANO/)).toBeChecked();
  await waitFor(() => expect(cantidad()).toHaveFocus());
  leerConLector("INS-999");
  expect(screen.getByText(/INS-999 no corresponde a este producto/)).toBeVisible();
  expect(cantidad()).toHaveValue("1");
});

test.each<[Rol, string, RegExp]>([
  ["tens", "reactivo", /reactivo: solo puede registrar su salida un tecnólogo médico/],
  ["tm", "insumo", /insumo: solo puede registrar su salida un TENS/],
])("%s no puede registrar la salida de un %s", async (rol, tipo, motivo) => {
  const { llamadas } = await abrirSalida({ [BUSCAR]: [200, { ...GUANTES, tipo }] }, rol);
  leerConLector("INS-001");
  await waitFor(() => expect(codigo()).toHaveAccessibleDescription(motivo));
  expect(llamadas(LOTES)).toHaveLength(0); // ni siquiera se muestran sus lotes
});

test("un código que no existe se informa, sin ofrecer registrarlo", async () => {
  const mensaje = "No se encontró un producto con ese código de barras.";
  await abrirSalida({ [BUSCAR]: error(404, "PRODUCTO_NO_ENCONTRADO", mensaje) });
  leerConLector("INS-001");
  await waitFor(() => expect(codigo()).toHaveAccessibleDescription(mensaje));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("si el stock cambió, marca la cantidad y actualiza los lotes", async () => {
  const mensaje = "La cantidad supera el stock del lote (2 disponibles).";
  const { respuestas } = await abrirSalida({
    [GUARDAR]: [409, { error: "STOCK_INSUFICIENTE", mensaje, campo: "cantidad" }],
  });
  await leerProducto();
  await userEvent.clear(cantidad());
  await userEvent.type(cantidad(), "5");
  respuestas[LOTES] = conLotes({ ...PRONTO, stock: 2 });
  await confirmar();
  await aceptar();
  await waitFor(() => expect(cantidad()).toHaveAccessibleDescription(mensaje));
  expect(await screen.findByRole("radio", { name: /L-PRONTO.*2 cajas/ })).toBeVisible();
});

test("sin conexión: conserva lo escrito y al reintentar repite el identificador", async () => {
  const { respuestas, enviado, llamadas } = await abrirSalida({ [GUARDAR]: "sin conexión" });
  await leerProducto();
  await confirmar();
  await aceptar();
  expect(await screen.findByText(/El registro no se completó/)).toBeVisible();
  expect(llamadas(GUARDAR)).toHaveLength(1);
  const primero = enviado(GUARDAR).idCliente;
  respuestas[GUARDAR] = [200, { producto: "Guantes", lote: "L-PRONTO", stockLote: 14 }];
  await confirmar();
  await aceptar();
  await screen.findByText(/Salida registrada/);
  expect(enviado(GUARDAR).idCliente).toBe(primero);
});

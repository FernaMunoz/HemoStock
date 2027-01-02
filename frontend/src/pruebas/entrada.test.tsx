import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { mostrarFecha } from "../formato";
import { abrir, error, leerConLector, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const GUANTES = {
  id: 7,
  codigoBarras: "7801234567890",
  nombre: "Guantes talla M",
  tipo: "insumo",
  unidadMedida: "caja",
  stockMinimo: 5,
  stockDisponible: 10,
  activo: true,
};
const LOTE = { id: 1, codigoLote: "L-1", fechaVencimiento: "2030-01-31", stock: 10 };
const BUSCAR = `GET /api/productos?codigo=${GUANTES.codigoBarras}`;
const GUARDAR = "POST /api/movimientos/entradas";
const GUARDADO = { producto: GUANTES.nombre, lote: "L-1", stockLote: 30, advertencias: [] };

const NO_EXISTE = error(404, "PRODUCTO_NO_ENCONTRADO", "No se encontró un producto.");

const enDias = (dias: number) =>
  mostrarFecha(new Date(Date.now() + dias * 86_400_000).toISOString().slice(0, 10));

async function abrirEntrada(cambios: Record<string, Respuesta> = {}) {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("tens")],
      [BUSCAR]: [200, GUANTES],
      "GET /api/productos/7/lotes?incluirVencidos=true": [200, { producto: GUANTES, lotes: [LOTE] }],
      [GUARDAR]: [201, GUARDADO],
      ...cambios,
    },
    "/entrada",
  );
  await waitFor(() => expect(campo(/Código de barras/)).toHaveFocus());
  return api;
}

const campo = (etiqueta: RegExp) => screen.getByLabelText(etiqueta, { selector: "input" });
const leerCodigo = async () => leerConLector(GUANTES.codigoBarras);

async function completar(vencimiento = enDias(400)) {
  await leerCodigo();
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  await userEvent.type(campo(/^Lote/), "L-1");
  await userEvent.type(campo(/Fecha de vencimiento/), vencimiento);
  await userEvent.type(campo(/^Cantidad/), "20");
  await userEvent.type(campo(/factura/), "FAC-55821");
}
const confirmar = () => userEvent.click(screen.getByRole("button", { name: "Confirmar entrada" }));
const enDialogo = (nombre: string) =>
  userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: nombre }));

test("registra una entrada y queda lista para la siguiente", async () => {
  const { enviado, llamadas } = await abrirEntrada();
  await completar("30062031");
  await confirmar();
  const dialogo = screen.getByRole("dialog", { name: "Confirmar entrada" });
  for (const texto of ["Guantes talla M", "L-1", "30/06/2031", "20 cajas", "30 cajas"]) {
    expect(within(dialogo).getByText(texto)).toBeInTheDocument();
  }
  expect(llamadas(GUARDAR)).toHaveLength(0); // nada se guarda antes de confirmar
  await enDialogo("Confirmar");
  expect(await screen.findByText(/Stock actual del lote L-1: 30 cajas/)).toBeVisible();
  expect(enviado(GUARDAR)).toEqual({
    codigoBarras: GUANTES.codigoBarras,
    lote: "L-1",
    fechaVencimiento: "2031-06-30",
    cantidad: 20,
    documentoRespaldo: "FAC-55821",
    idCliente: expect.stringMatching(/^[0-9a-f-]{36}$/),
  });
  await waitFor(() => expect(campo(/Código de barras/)).toHaveFocus());
  expect(campo(/Código de barras/)).toHaveValue("");
  expect(campo(/^Lote/)).toBeDisabled();
});

test("marca cada dato inválido y no abre el resumen", async () => {
  await abrirEntrada();
  await leerCodigo();
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  await confirmar();
  for (const c of [/^Lote/, /Fecha de vencimiento/, /^Cantidad/, /factura/])
    expect(campo(c)).toBeInvalid();
  expect(campo(/^Lote/)).toHaveFocus();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test.each([
  [/^Lote/, "###", /solo letras/],
  [/Fecha de vencimiento/, "31/02/2030", /no es válida/],
  [/Fecha de vencimiento/, enDias(-2), /producto vencido/],
  [/^Cantidad/, "0", /mayor que cero/],
  [/^Cantidad/, "-3", /mayor que cero/],
  [/^Cantidad/, "1,5", /mayor que cero/],
])("valida al salir del campo: %s «%s»", async (etiqueta, valor, motivo) => {
  await abrirEntrada();
  await leerCodigo();
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  await userEvent.type(campo(etiqueta), valor);
  await userEvent.tab();
  expect(campo(etiqueta)).toHaveAccessibleDescription(motivo);
});

test("advierte el vencimiento cercano antes de confirmar", async () => {
  await abrirEntrada();
  await completar(enDias(10));
  expect(screen.getByText(/dentro del plazo de aviso \(30 días\)/)).toBeVisible();
  await confirmar();
  const dialogo = within(screen.getByRole("dialog"));
  expect(dialogo.getByText(/dentro del plazo de aviso/)).toBeInTheDocument();
});

test("sin lector: busca por nombre, solo entre los productos de su tipo", async () => {
  await abrirEntrada({
    "GET /api/productos?codigo=guan": NO_EXISTE,
    "GET /api/inventario?q=guan&tipo=insumo": [200, { items: [GUANTES], total: 1, pagina: 1, porPagina: 20 }],
  });
  await userEvent.type(campo(/Código de barras/), "guan");
  await userEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByRole("button", { name: /registrar el código «guan»/ })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: /Guantes talla M/ }));
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  expect(campo(/Código de barras/)).toHaveValue(GUANTES.codigoBarras);
});

test("una lectura con el resumen abierto no confirma el registro", async () => {
  const { llamadas } = await abrirEntrada();
  await completar();
  await confirmar();
  leerConLector(GUANTES.codigoBarras);
  expect(screen.getByRole("dialog")).toBeVisible();
  expect(llamadas(GUARDAR)).toHaveLength(0);
});

test("producto de otro tipo: informa qué rol puede ingresarlo", async () => {
  await abrirEntrada({ [BUSCAR]: [200, { ...GUANTES, tipo: "reactivo" }] });
  await leerCodigo();
  await waitFor(() =>
    expect(campo(/Código de barras/)).toHaveAccessibleDescription(/tecnólogo médico/),
  );
  expect(campo(/^Lote/)).toBeDisabled();
});

test("código nuevo: registra el producto y continúa con la entrada", async () => {
  const { enviado } = await abrirEntrada({
    [BUSCAR]: NO_EXISTE,
    "POST /api/productos": [201, { ...GUANTES, stockDisponible: 0, stockMinimo: null }],
  });
  await leerCodigo();
  await screen.findByRole("dialog", { name: "Registrar producto nuevo" });
  await enDialogo("Registrar producto");
  expect(campo(/Nombre del producto/)).toBeInvalid();
  await userEvent.type(campo(/Nombre del producto/), "Guantes talla M");
  await userEvent.selectOptions(screen.getByLabelText(/Unidad de medida/), "caja");
  await enDialogo("Registrar producto");
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  expect(enviado("POST /api/productos")).toEqual({
    codigoBarras: GUANTES.codigoBarras,
    nombre: "Guantes talla M",
    unidadMedida: "caja",
  });
});

test.each([
  ["tens", "insumo", /debe ingresarlo un tecnólogo médico/],
  ["tm", "reactivo", /debe ingresarlo un TENS/],
] as const)("al crear un producto, %s ve que será %s", async (rol, tipo, aviso) => {
  await abrirEntrada({ "GET /api/auth/me": [200, sesionDe(rol)], [BUSCAR]: NO_EXISTE });
  await leerCodigo();
  const dialogo = within(await screen.findByRole("dialog"));
  expect(dialogo.getByText(tipo)).toBeInTheDocument();
  expect(dialogo.getByText(aviso)).toBeInTheDocument();
});

test("el tecnólogo médico no puede ingresar un insumo", async () => {
  await abrirEntrada({ "GET /api/auth/me": [200, sesionDe("tm")] });
  await leerCodigo();
  await waitFor(() => expect(campo(/Código de barras/)).toHaveAccessibleDescription(/un TENS/));
  expect(campo(/^Lote/)).toBeDisabled();
});

test("cancelar el producto nuevo cancela también la entrada", async () => {
  const { llamadas } = await abrirEntrada({ [BUSCAR]: NO_EXISTE });
  await leerCodigo();
  await screen.findByRole("dialog");
  await enDialogo("Cancelar");
  await waitFor(() => expect(campo(/Código de barras/)).toHaveFocus());
  expect(campo(/Código de barras/)).toHaveValue("");
  expect(llamadas("POST /api/productos")).toHaveLength(0);
});

test("leer otra vez el mismo código pregunta si es una unidad adicional", async () => {
  await abrirEntrada();
  await leerCodigo();
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  leerConLector(GUANTES.codigoBarras);
  expect(screen.getByRole("dialog", { name: "Leyó el mismo código dos veces" })).toBeVisible();
  await enDialogo("Sí, sumar 1");
  expect(campo(/^Cantidad/)).toHaveValue("2");
  expect(campo(/^Lote/)).toHaveValue(""); // el código no queda escrito en el lote
});

test("leer el lote con el lector pasa al campo siguiente", async () => {
  await abrirEntrada();
  await leerCodigo();
  await waitFor(() => expect(campo(/^Lote/)).toHaveFocus());
  leerConLector("L2026-0417");
  expect(campo(/^Lote/)).toHaveValue("L2026-0417");
  expect(campo(/Fecha de vencimiento/)).toHaveFocus();
});

test("repetir producto y lote pregunta si es un ingreso adicional", async () => {
  await abrirEntrada();
  await completar();
  await confirmar();
  await enDialogo("Confirmar");
  await screen.findByText(/Entrada registrada/);
  await waitFor(() => expect(campo(/Código de barras/)).toHaveFocus());
  await completar();
  await confirmar();
  expect(screen.getByRole("dialog", { name: "¿Es un ingreso adicional?" })).toBeVisible();
});

test("sin conexión: conserva lo escrito y al reintentar repite el identificador", async () => {
  const { respuestas, enviado, llamadas } = await abrirEntrada({ [GUARDAR]: "sin conexión" });
  await completar();
  await confirmar();
  await enDialogo("Confirmar");
  expect(await screen.findByText(/El registro no se completó/)).toBeVisible();
  expect(campo(/^Lote/)).toHaveValue("L-1");
  const primero = enviado(GUARDAR).idCliente;
  expect(llamadas(GUARDAR)).toHaveLength(1); // no se reintenta solo

  respuestas[GUARDAR] = [200, GUARDADO];
  await confirmar();
  await enDialogo("Confirmar");
  await screen.findByText(/Entrada registrada/);
  expect(enviado(GUARDAR).idCliente).toBe(primero);
});

test("si cambia un dato después de fallar, es otro registro", async () => {
  const { enviado } = await abrirEntrada({ [GUARDAR]: "sin conexión" });
  await completar();
  await confirmar();
  await enDialogo("Confirmar");
  await screen.findByText(/El registro no se completó/);
  const primero = enviado(GUARDAR).idCliente;
  await userEvent.type(campo(/^Cantidad/), "0");
  await confirmar();
  await enDialogo("Confirmar");
  await waitFor(() => expect(enviado(GUARDAR).cantidad).toBe(200));
  expect(enviado(GUARDAR).idCliente).not.toBe(primero);
});

test("un rechazo del servidor marca el campo", async () => {
  const mensaje = "El lote L-1 ya existe con fecha de vencimiento 31/01/2030.";
  await abrirEntrada({
    [GUARDAR]: [409, { error: "VENCIMIENTO_DISTINTO", mensaje, campo: "fechaVencimiento" }],
  });
  await completar();
  await confirmar();
  await enDialogo("Confirmar");
  await waitFor(() => expect(campo(/Fecha de vencimiento/)).toHaveFocus());
  expect(campo(/Fecha de vencimiento/)).toHaveAccessibleDescription(mensaje);
});

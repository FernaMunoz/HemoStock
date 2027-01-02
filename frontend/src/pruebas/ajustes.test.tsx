import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { Rol } from "../api/tipos";
import { abrir, error, leerConLector, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const GASAS = { id: 3, codigoBarras: "INS-008", nombre: "Gasas", tipo: "insumo", unidadMedida: "caja", stockMinimo: 5, stockDisponible: 30, activo: true };
const BASE = {
  producto: { id: 3, nombre: "Gasas", tipo: "insumo" },
  lote: { id: 30, codigoLote: "L-30", fechaVencimiento: "2030-10-29" },
  usuario: { id: 2, nombreCompleto: "Usuario TENS de prueba" },
  documentoRespaldo: null, motivo: null, comentario: null, movimientoOriginalId: null, ajusteId: null,
};
const ENTRADA = { ...BASE, id: 1, tipo: "entrada", cantidad: 20, variacionStock: 20, stockLote: 20, fechaHora: "2026-12-18T10:00:00-03:00" };
const USO = { ...BASE, id: 2, tipo: "uso", cantidad: 5, variacionStock: -5, stockLote: 15, fechaHora: "2026-12-19T10:00:00-03:00" };
const AJUSTE = { ...BASE, id: 3, tipo: "ajuste", cantidad: 2, variacionStock: 3, stockLote: 18, fechaHora: "2026-12-20T10:00:00-03:00", motivo: "Se usaron solo dos", movimientoOriginalId: 2 };

const RECIENTES = "GET /api/movimientos/recientes";
const LOTES = "GET /api/productos/3/lotes?incluirVencidos=true";
const HISTORIAL = "GET /api/productos/3/movimientos?pagina=1";
const GUARDAR = "POST /api/movimientos/1/ajustes";

async function abrirAjustes(cambios: Record<string, Respuesta> = {}, rol: Rol = "tens") {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe(rol)],
      [RECIENTES]: [200, { items: [USO, ENTRADA] }],
      [LOTES]: [200, { producto: GASAS, lotes: [{ ...BASE.lote, stock: 15 }] }],
      [HISTORIAL]: [200, { items: [USO, ENTRADA], total: 2, pagina: 1, porPagina: 20 }],
      "GET /api/productos?codigo=INS-008": [200, GASAS],
      [GUARDAR]: [201, { stockLote: 13 }],
      ...cambios,
    },
    "/ajustes",
  );
  await screen.findByRole("table");
  return api;
}
const abrirAjuste = async (nombre = /Registrar ajuste: Entrada de 20/) => {
  await userEvent.click(screen.getByRole("button", { name: nombre }));
  return within(await screen.findByRole("dialog"));
};
const cantidad = () => screen.getByLabelText(/Cantidad corregida/);
const motivo = () => screen.getByLabelText(/^Motivo/);
const completar = async (valor: string, texto = "Llegaron solo 18 cajas") => {
  await userEvent.type(cantidad(), valor);
  await userEvent.type(motivo(), texto);
  await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
};
const confirmar = () => userEvent.click(screen.getByRole("button", { name: "Confirmar" }));

test("corrige una entrada, con resumen y stock resultante", async () => {
  const { enviado, llamadas } = await abrirAjustes();
  await abrirAjuste();
  await completar("18");
  const resumen = within(screen.getByRole("dialog", { name: "Confirmar ajuste" }));
  for (const t of ["Entrada del 18/12/2026 10:00", "20 cajas", "18 cajas", "15 cajas", "13 cajas"])
    expect(resumen.getByText(t)).toBeInTheDocument();
  expect(llamadas(GUARDAR)).toHaveLength(0);
  await confirmar();
  expect(await screen.findByText(/Ajuste registrado: Gasas.*lote L-30: 13 cajas/)).toBeVisible();
  expect(enviado(GUARDAR)).toEqual({
    cantidadCorregida: 18,
    motivo: "Llegaron solo 18 cajas",
    idCliente: expect.stringMatching(/^[0-9a-f-]{36}$/),
  });
  await waitFor(() => expect(llamadas(RECIENTES)).toHaveLength(2)); // la lista se actualiza
});

test("en un uso, usar menos devuelve stock", async () => {
  await abrirAjustes();
  const dialogo = await abrirAjuste(/Registrar ajuste: Uso de 5/);
  await userEvent.type(cantidad(), "0");
  expect(dialogo.getByText("20 cajas")).toBeInTheDocument();
});

test.each([
  ["-1", /igual o mayor que cero/],
  ["2,5", /igual o mayor que cero/],
  ["20", /misma cantidad/],
  ["4", /en negativo \(stock actual: 15 cajas\)/],
])("rechaza la cantidad corregida «%s»", async (valor, mensaje) => {
  await abrirAjustes();
  await abrirAjuste();
  await completar(valor);
  expect(cantidad()).toHaveAccessibleDescription(mensaje);
  expect(screen.queryByRole("dialog", { name: "Confirmar ajuste" })).not.toBeInTheDocument();
});

test("exige un motivo de al menos 10 caracteres", async () => {
  await abrirAjustes();
  await abrirAjuste();
  await completar("18", "error    ");
  expect(motivo()).toHaveAccessibleDescription(/al menos 10/);
});

test("un movimiento corregido muestra su ajuste y no se puede volver a corregir", async () => {
  await abrirAjustes({ [RECIENTES]: [200, { items: [AJUSTE, { ...USO, ajusteId: 3 }] }] });
  expect(screen.getByText(/Corregido a 2/)).toHaveTextContent("(ajuste N° 3)");
  expect(screen.getByText("Corrige el N° 2")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Registrar ajuste/ })).not.toBeInTheDocument();
});

test("si otra persona lo corrigió antes, lo informa y actualiza la lista", async () => {
  const { respuestas } = await abrirAjustes({
    [GUARDAR]: error(409, "MOVIMIENTO_YA_AJUSTADO", "Este movimiento ya fue corregido."),
  });
  await abrirAjuste();
  await completar("18");
  respuestas[RECIENTES] = [200, { items: [{ ...ENTRADA, ajusteId: 9 }] }];
  await confirmar();
  expect(await screen.findByText("Este movimiento ya fue corregido.")).toBeVisible();
  expect(await screen.findByText(/ajuste N° 9/)).toBeVisible();
});

test("sin conexión: conserva lo escrito y repite el identificador", async () => {
  const { respuestas, enviado } = await abrirAjustes({ [GUARDAR]: "sin conexión" });
  await abrirAjuste();
  await completar("18");
  await confirmar();
  expect(await screen.findByText(/El registro no se completó/)).toBeInTheDocument();
  expect(cantidad()).toHaveValue("18");
  const primero = enviado(GUARDAR).idCliente;
  respuestas[GUARDAR] = [200, { stockLote: 13 }];
  await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
  await confirmar();
  await screen.findByText(/Ajuste registrado/);
  expect(enviado(GUARDAR).idCliente).toBe(primero);
});

test("busca un producto y muestra su historial, de cualquier funcionario", async () => {
  const { llamadas } = await abrirAjustes();
  await waitFor(() => expect(screen.getByLabelText(/Código de barras/, { selector: "input" })).toHaveFocus());
  leerConLector("INS-008");
  expect(await screen.findByRole("heading", { name: "Movimientos de Gasas" })).toBeVisible();
  await waitFor(() => expect(llamadas(HISTORIAL)).toHaveLength(1));
  await userEvent.click(screen.getByRole("button", { name: "Ver mis últimos registros" }));
  expect(screen.getByRole("heading", { name: "Sus últimos registros" })).toBeVisible();
});

test("el tecnólogo médico no puede corregir insumos", async () => {
  await abrirAjustes({}, "tm");
  const codigo = screen.getByLabelText(/Código de barras/, { selector: "input" });
  await waitFor(() => expect(codigo).toHaveFocus());
  leerConLector("INS-008");
  await waitFor(() => expect(codigo).toHaveAccessibleDescription(/solo puede corregir sus movimientos un TENS/));
});

test("se llega desde Registrar entrada, y la jefatura no tiene acceso", async () => {
  abrir({ "GET /api/auth/me": [200, sesionDe("tens")], [RECIENTES]: [200, { items: [] }] }, "/entrada");
  await userEvent.click(await screen.findByRole("link", { name: "Corregir movimientos" }));
  expect(screen.getByRole("heading", { name: "Corregir movimientos de insumos" })).toBeVisible();
  expect(await screen.findByText("No hay movimientos registrados.")).toBeVisible();
});

test("la jefatura no puede corregir", async () => {
  abrir({ "GET /api/auth/me": [200, sesionDe("jefatura")] }, "/ajustes");
  expect(await screen.findByText("No tiene permiso para realizar esta acción.")).toBeVisible();
});

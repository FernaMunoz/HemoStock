import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test, vi } from "vitest";

import type { Rol } from "../api/tipos";
import { App } from "../App";
import { formatearFechaHora } from "../componentes/Marco";
import { ProveedorSesion } from "../sesion/Sesion";

type Respuesta = [estado: number, cuerpo?: unknown] | "sin conexión";

const sesionDe = (rol: Rol) => ({
  usuario: { id: 1, nombreCompleto: `Usuario ${rol} de prueba`, nombreUsuario: `${rol}1`, rol },
  configuracion: { plazoAvisoDias: 30 },
});
const ALERTAS = {
  items: [],
  total: 4,
  resumen: { stock_bajo: 1, proximo_vencimiento: 2, vencido: 1 },
};
const error = (estado: number, codigo: string, mensaje: string): Respuesta => [
  estado,
  { error: codigo, mensaje },
];
const SIN_SESION = error(401, "NO_AUTENTICADO", "No hay sesión activa.");

/** Abre la aplicación con una API simulada. Las respuestas se pueden cambiar en la prueba. */
function abrir(cambios: Record<string, Respuesta> = {}, ruta = "/") {
  const respuestas: Record<string, Respuesta> = {
    "GET /api/auth/me": SIN_SESION,
    "POST /api/auth/login": [200, sesionDe("tens")],
    "POST /api/auth/logout": [204],
    "GET /api/alertas": [200, ALERTAS],
    ...cambios,
  };
  const fetchSimulado = vi.fn(async (url: string, opciones: RequestInit) => {
    const respuesta = respuestas[`${opciones.method} ${url}`];
    if (respuesta === "sin conexión") throw new TypeError("Failed to fetch");
    const [estado, cuerpo] = respuesta;
    return new Response(cuerpo === undefined ? null : JSON.stringify(cuerpo), { status: estado });
  });
  vi.stubGlobal("fetch", fetchSimulado);
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <ProveedorSesion>
        <App />
      </ProveedorSesion>
    </MemoryRouter>,
  );
  const llamadas = (clave: string) =>
    fetchSimulado.mock.calls.filter(([url, o]) => `${o.method} ${url}` === clave);
  const enviado = () => {
    const todas = llamadas("POST /api/auth/login");
    return todas.length ? JSON.parse(todas[todas.length - 1][1].body as string) : null;
  };
  return { respuestas, llamadas, enviado };
}

const opciones = () =>
  within(screen.getByRole("navigation"))
    .getAllByRole("link")
    .map((enlace) => enlace.title);

test("ingresa con usuario y contraseña y llega al inicio", async () => {
  const { enviado } = abrir({}, "/inventario");
  expect(await screen.findByLabelText("Usuario")).toHaveFocus();
  await userEvent.type(screen.getByLabelText("Usuario"), " tens1 ");
  await userEvent.type(screen.getByLabelText("Contraseña"), "hemostock123{Enter}");
  expect(await screen.findByRole("heading", { name: "Inicio" })).toBeVisible();
  expect(enviado()).toEqual({ nombreUsuario: "tens1", contrasena: "hemostock123" });
  expect(await screen.findByRole("link", { name: /Alertas, 4 activas/ })).toBeVisible();
});

test("marca los campos vacíos sin llamar a la API", async () => {
  const { enviado } = abrir();
  await userEvent.click(await screen.findByRole("button", { name: "Ingresar" }));
  expect(screen.getByLabelText("Usuario")).toHaveAccessibleDescription(
    "Ingrese su nombre de usuario.",
  );
  expect(screen.getByLabelText("Contraseña")).toBeInvalid();
  expect(screen.getByLabelText("Usuario")).toHaveFocus();
  expect(enviado()).toBeNull();
});

test.each<[number, string, string]>([
  [401, "CREDENCIALES_INVALIDAS", "Usuario o contraseña incorrectos."],
  [403, "USUARIO_INACTIVO", "Usuario inactivo, contacte a la jefatura del servicio."],
  [423, "CUENTA_BLOQUEADA", "La cuenta está bloqueada. Intente en 12 minuto(s)."],
])("error %i: muestra tal cual el mensaje del servidor", async (estado, codigo, mensaje) => {
  abrir({ "POST /api/auth/login": error(estado, codigo, mensaje) });
  await userEvent.type(await screen.findByLabelText("Usuario"), "tens1");
  await userEvent.type(screen.getByLabelText("Contraseña"), "mala{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent(mensaje);
  expect(screen.getByLabelText("Usuario")).toHaveValue("tens1");
  expect(screen.getByLabelText("Contraseña")).toHaveValue("");
  expect(screen.getByLabelText("Contraseña")).toHaveFocus();
});

test("la lectura de una tarjeta ingresa sin tocar nada", async () => {
  const { enviado } = abrir();
  await screen.findByLabelText("Usuario");
  await userEvent.keyboard("TARJ-0001{Enter}");
  expect(await screen.findByRole("heading", { name: "Inicio" })).toBeVisible();
  expect(enviado()).toEqual({ idTarjeta: "TARJ-0001" });
});

test("escribir el usuario a mano y Enter pasa a la contraseña", async () => {
  const { enviado } = abrir();
  await userEvent.type(await screen.findByLabelText("Usuario"), "tens1{Enter}", { delay: 70 });
  expect(screen.getByLabelText("Contraseña")).toHaveFocus();
  expect(enviado()).toBeNull();
});

test("tarjeta no reconocida: permite reintentar o usar la contraseña", async () => {
  abrir({ "POST /api/auth/login": error(401, "TARJETA_NO_RECONOCIDA", "Tarjeta no reconocida.") });
  await userEvent.click(await screen.findByRole("button", { name: "Usar tarjeta institucional" }));
  const campo = screen.getByLabelText("Tarjeta institucional");
  expect(campo).toHaveFocus();
  expect(campo).toHaveAttribute("type", "password"); // el código no queda a la vista
  await userEvent.keyboard("OTRA{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Tarjeta no reconocida.");
  expect(campo).toHaveValue("");
  await userEvent.click(screen.getByRole("button", { name: "Usar usuario y contraseña" }));
  expect(screen.getByLabelText("Usuario")).toHaveFocus();
});

test("sin conexión: avisa, conserva el usuario y no reintenta solo", async () => {
  const { llamadas } = abrir({ "POST /api/auth/login": "sin conexión" });
  await userEvent.type(await screen.findByLabelText("Usuario"), "tens1");
  await userEvent.type(screen.getByLabelText("Contraseña"), "clave{Enter}");
  expect(await screen.findByText(/No es posible conectarse con el servidor/)).toBeVisible();
  expect(screen.getByText(/Sin conexión con el servidor/)).toBeVisible();
  expect(screen.getByLabelText("Usuario")).toHaveValue("tens1");
  expect(llamadas("POST /api/auth/login")).toHaveLength(1);
});

test("las consultas se reintentan una vez", async () => {
  const { llamadas } = abrir({ "GET /api/auth/me": "sin conexión" });
  expect(await screen.findByText(/Sin conexión con el servidor/)).toBeVisible();
  expect(llamadas("GET /api/auth/me")).toHaveLength(2);
});

test.each<[Rol, string[]]>([
  ["tens", ["Inicio", "Registrar entrada", "Registrar salida", "Inventario", "Alertas"]],
  ["tm", ["Inicio", "Registrar entrada", "Registrar salida", "Inventario", "Alertas"]],
  [
    "jefatura",
    ["Inicio", "Inventario", "Alertas", "Trazabilidad", "Reportes", "Configuración", "Usuarios"],
  ],
])("menú del rol %s", async (rol, esperado) => {
  abrir({ "GET /api/auth/me": [200, sesionDe(rol)] });
  await screen.findByRole("navigation");
  expect(opciones()).toEqual(esperado);
});

test("una dirección de otro rol muestra que no tiene permiso", async () => {
  abrir({ "GET /api/auth/me": [200, sesionDe("tens")] }, "/usuarios");
  expect(await screen.findByText("No tiene permiso para realizar esta acción.")).toBeVisible();
});

test("cerrar sesión vuelve al ingreso, sin avisos", async () => {
  abrir({ "GET /api/auth/me": [200, sesionDe("tm")] });
  await userEvent.click(await screen.findByRole("button", { name: "Cerrar sesión" }));
  expect(await screen.findByLabelText("Usuario")).toBeVisible();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

test("si no se pudo cerrar la sesión, lo informa", async () => {
  abrir({ "GET /api/auth/me": [200, sesionDe("tm")], "POST /api/auth/logout": "sin conexión" });
  await userEvent.click(await screen.findByRole("button", { name: "Cerrar sesión" }));
  expect(await screen.findByText(/No es posible conectarse con el servidor/)).toBeVisible();
  expect(screen.getByRole("navigation")).toBeVisible();
});

test("la consulta de cada 60 segundos no renueva la sesión y detecta que expiró", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { respuestas, llamadas } = abrir({ "GET /api/auth/me": [200, sesionDe("tens")] });
  await screen.findByRole("link", { name: /4 activas/ });
  const automatica = (i: number) =>
    (llamadas("GET /api/alertas")[i][1].headers as Record<string, string>)["X-Consulta-Automatica"];
  expect(automatica(0)).toBeUndefined();

  respuestas["GET /api/alertas"] = error(401, "SESION_EXPIRADA", "Su sesión expiró.");
  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(automatica(1)).toBe("true");
  expect(await screen.findByText("Su sesión expiró. Ingrese nuevamente.")).toBeVisible();
  await waitFor(() => expect(screen.getByLabelText("Usuario")).toHaveFocus());
});

test("la fecha y hora van en hora de Chile y formato de 24 horas", () => {
  expect(formatearFechaHora(new Date("2027-01-03T02:05:00Z"))).toBe("02/01/2027 23:05");
  expect(formatearFechaHora(new Date("2027-01-02T03:05:00Z"))).toBe("02/01/2027 00:05");
});

import { createEvent, fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import type { Rol } from "../api/tipos";
import { App } from "../App";
import { ProveedorSesion } from "../sesion/Sesion";

export type Respuesta = [estado: number, cuerpo?: unknown] | "sin conexión";

export const sesionDe = (rol: Rol) => ({
  usuario: { id: 1, nombreCompleto: `Usuario ${rol} de prueba`, nombreUsuario: `${rol}1`, rol },
  configuracion: { plazoAvisoDias: 30 },
});
const ALERTAS = {
  items: [],
  total: 4,
  resumen: { stock_bajo: 1, proximo_vencimiento: 2, vencido: 1 },
};
export const error = (estado: number, codigo: string, mensaje: string): Respuesta => [
  estado,
  { error: codigo, mensaje },
];
const SIN_SESION = error(401, "NO_AUTENTICADO", "No hay sesión activa.");

/**
 * Lector de código de barras: escribe en el campo enfocado y termina con Enter. La hora de
 * cada tecla es fija, para que la prueba no dependa de la velocidad del equipo.
 */
export function leerConLector(codigo: string) {
  const inicio = performance.now();
  [...codigo, "Enter"].forEach((key, i) => {
    const campo = document.activeElement as HTMLInputElement;
    const tecla = createEvent.keyDown(campo, { key });
    Object.defineProperty(tecla, "timeStamp", { value: inicio + i * 5 });
    if (fireEvent(campo, tecla) && key !== "Enter")
      fireEvent.change(campo, { target: { value: campo.value + key } });
  });
}

/** Abre la aplicación con una API simulada. Las respuestas se pueden cambiar en la prueba. */
export function abrir(cambios: Record<string, Respuesta> = {}, ruta = "/") {
  const respuestas: Record<string, Respuesta> = {
    "GET /api/auth/me": SIN_SESION,
    "POST /api/auth/login": [200, sesionDe("tens")],
    "POST /api/auth/logout": [204],
    "GET /api/alertas?orden=tipo": [200, ALERTAS],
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
  /** Cuerpo de la última solicitud a esa ruta. */
  const enviado = (clave = "POST /api/auth/login") => {
    const todas = llamadas(clave);
    return todas.length ? JSON.parse(todas[todas.length - 1][1].body as string) : null;
  };
  return { respuestas, llamadas, enviado };
}

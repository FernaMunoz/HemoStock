import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { abrir, error, leerConLector, sesionDe } from "./abrir";
import type { Respuesta } from "./abrir";

const JEFATURA = { id: 1, nombreCompleto: "Usuario jefatura de prueba", nombreUsuario: "jefatura1", rol: "jefatura", tieneTarjeta: true, activo: true };
const TENS = { id: 2, nombreCompleto: "Usuario TENS de prueba", nombreUsuario: "tens1", rol: "tens", tieneTarjeta: true, activo: true };
const TM = { id: 3, nombreCompleto: "Usuario TM de prueba", nombreUsuario: "tm1", rol: "tm", tieneTarjeta: false, activo: false };
const NUEVO = { ...TENS, id: 9, nombreCompleto: "Usuario nuevo", nombreUsuario: "tens2" };

const lista = (items: unknown[]): Respuesta => [200, { items, total: items.length, pagina: 1, porPagina: 20 }];
const LISTA = "GET /api/usuarios?pagina=1";
const CREAR = "POST /api/usuarios";
const EDITAR = "PUT /api/usuarios/2";
const conCampo = (estado: number, codigo: string, mensaje: string, campo: string): Respuesta => [estado, { error: codigo, mensaje, campo }];

async function abrirUsuarios(cambios: Record<string, Respuesta> = {}) {
  const api = abrir(
    {
      "GET /api/auth/me": [200, sesionDe("jefatura")],
      [LISTA]: lista([JEFATURA, TENS, TM]),
      [CREAR]: [201, NUEVO],
      [EDITAR]: [200, TENS],
      ...cambios,
    },
    "/usuarios",
  );
  await screen.findByRole("table");
  return api;
}
const pulsar = (name: string) => userEvent.click(screen.getByRole("button", { name }));
const dialogo = () => within(screen.getByRole("dialog"));
const campo = (nombre: RegExp) => dialogo().getByLabelText(nombre);
const llenar = async () => {
  await pulsar("Nuevo usuario");
  await userEvent.type(campo(/^Nombre completo/), "Usuario nuevo");
  await userEvent.type(campo(/^Nombre de usuario/), "tens2");
  await userEvent.selectOptions(campo(/^Rol/), "TENS");
  await userEvent.type(campo(/^Contraseña inicial/), "clave-inicial");
};

test("muestra cada usuario con su rol, tarjeta y estado", async () => {
  await abrirUsuarios();
  const filas = screen.getAllByRole("row").slice(1).map((f) => f.textContent);
  expect(filas).toEqual([
    "Usuario jefatura de prueba (usted)jefatura1JefaturaAsignadaActivoEditarDesactivar",
    "Usuario TENS de pruebatens1TENSAsignadaActivoEditarDesactivar",
    "Usuario TM de pruebatm1Tecnólogo médicoSin tarjetaDesactivadoEditarReactivar",
  ]);
});

test("filtra por rol y estado", async () => {
  await abrirUsuarios({
    "GET /api/usuarios?rol=tm&pagina=1": lista([TM]),
    "GET /api/usuarios?rol=tm&activo=true&pagina=1": lista([]),
  });
  await userEvent.selectOptions(screen.getByLabelText("Rol"), "Tecnólogo médico");
  expect(await screen.findByText("1 usuario")).toBeVisible();
  await userEvent.selectOptions(screen.getByLabelText("Estado"), "Activos");
  expect(await screen.findByText("No hay usuarios con esos filtros.")).toBeVisible();
});

test("crea un usuario; la lectura de la tarjeta no envía el formulario", async () => {
  const { enviado, llamadas } = await abrirUsuarios();
  await llenar();
  await userEvent.click(campo(/^Tarjeta institucional/));
  leerConLector("TARJ-0004");
  expect(campo(/^Tarjeta institucional/)).toHaveValue("TARJ-0004");
  expect(llamadas(CREAR)).toHaveLength(0);
  await pulsar("Crear usuario");
  expect(await screen.findByText(/Usuario creado: Usuario nuevo.*tens2/)).toBeVisible();
  expect(enviado(CREAR)).toEqual({
    nombreCompleto: "Usuario nuevo",
    nombreUsuario: "tens2",
    rol: "tens",
    contrasena: "clave-inicial",
    idTarjeta: "TARJ-0004",
  });
  await waitFor(() => expect(llamadas(LISTA)).toHaveLength(2));
});

test("la tarjeta es opcional", async () => {
  const { enviado } = await abrirUsuarios();
  await llenar();
  await pulsar("Crear usuario");
  await screen.findByText(/Usuario creado/);
  expect(enviado(CREAR)).not.toHaveProperty("idTarjeta");
});

test("exige los datos obligatorios", async () => {
  const { llamadas } = await abrirUsuarios();
  await pulsar("Nuevo usuario");
  await userEvent.type(campo(/^Contraseña inicial/), "corta12");
  await pulsar("Crear usuario");
  expect(campo(/^Nombre completo/)).toHaveAccessibleDescription(/Ingrese el nombre/);
  expect(campo(/^Nombre completo/)).toHaveFocus();
  expect(campo(/^Nombre de usuario/)).toHaveAccessibleDescription(/Ingrese el nombre de usuario/);
  expect(campo(/^Rol/)).toHaveAccessibleDescription(/Seleccione el rol/);
  expect(campo(/^Contraseña inicial/)).toHaveAccessibleDescription(/al menos 8/);
  expect(llamadas(CREAR)).toHaveLength(0);
});

test.each([
  ["NOMBRE_USUARIO_DUPLICADO", "nombreUsuario", /^Nombre de usuario/],
  ["TARJETA_DUPLICADA", "idTarjeta", /^Tarjeta institucional/],
])("%s: marca el campo y dice a quién pertenece", async (codigo, nombre, etiqueta) => {
  await abrirUsuarios({ [CREAR]: conCampo(409, codigo, "Ya pertenece a Usuario TENS de prueba.", nombre) });
  await llenar();
  await pulsar("Crear usuario");
  await waitFor(() => expect(campo(etiqueta)).toHaveAccessibleDescription(/pertenece a Usuario TENS/));
  await waitFor(() => expect(campo(etiqueta)).toHaveFocus());
  expect(campo(/^Nombre completo/)).toHaveValue("Usuario nuevo");
});

test("al editar, envía solo lo que cambió", async () => {
  const { enviado } = await abrirUsuarios();
  await pulsar("Editar a Usuario TENS de prueba");
  expect(dialogo().queryByLabelText(/^Nombre de usuario/)).not.toBeInTheDocument(); // no se puede cambiar
  await userEvent.selectOptions(campo(/^Rol/), "Tecnólogo médico");
  await pulsar("Guardar");
  expect(await screen.findByText(/Cambios guardados/)).toBeVisible();
  expect(enviado(EDITAR)).toEqual({ rol: "tm" });
});

test("quita la tarjeta", async () => {
  const { enviado } = await abrirUsuarios();
  await pulsar("Editar a Usuario TENS de prueba");
  await userEvent.click(campo(/Quitar la tarjeta/));
  expect(dialogo().queryByLabelText(/^Tarjeta nueva/)).not.toBeInTheDocument();
  await pulsar("Guardar");
  await screen.findByText(/Cambios guardados/);
  expect(enviado(EDITAR)).toEqual({ idTarjeta: null });
});

test("sin cambios no envía nada, y una contraseña nueva corta se rechaza", async () => {
  const { llamadas } = await abrirUsuarios();
  await pulsar("Editar a Usuario TENS de prueba");
  await pulsar("Guardar");
  expect(dialogo().getByText("No hay cambios para guardar.")).toBeInTheDocument();
  await userEvent.type(campo(/^Nueva contraseña/), "corta");
  await pulsar("Guardar");
  expect(campo(/^Nueva contraseña/)).toHaveAccessibleDescription(/al menos 8/);
  expect(llamadas(EDITAR)).toHaveLength(0);
});

test("desactiva con confirmación", async () => {
  const { enviado, llamadas } = await abrirUsuarios();
  await pulsar("Desactivar a Usuario TENS de prueba");
  expect(dialogo().getByText(/Sus movimientos se conservan/)).toBeInTheDocument();
  expect(llamadas(EDITAR)).toHaveLength(0);
  await userEvent.click(dialogo().getByRole("button", { name: "Desactivar" }));
  expect(await screen.findByText(/ya no puede ingresar/)).toBeVisible();
  expect(enviado(EDITAR)).toEqual({ activo: false });
});

test("reactiva una cuenta", async () => {
  const { enviado } = await abrirUsuarios({ "PUT /api/usuarios/3": [200, { ...TM, activo: true }] });
  await pulsar("Reactivar a Usuario TM de prueba");
  await userEvent.click(dialogo().getByRole("button", { name: "Reactivar" }));
  expect(await screen.findByText(/puede ingresar nuevamente/)).toBeVisible();
  expect(enviado("PUT /api/usuarios/3")).toEqual({ activo: true });
});

test("no permite desactivar a la única jefatura", async () => {
  await abrirUsuarios({ "PUT /api/usuarios/1": error(409, "ULTIMA_JEFATURA", "No se puede desactivar al único usuario jefatura.") });
  await pulsar("Desactivar a Usuario jefatura de prueba");
  expect(dialogo().getByText(/se cerrará su sesión/)).toBeInTheDocument();
  await userEvent.click(dialogo().getByRole("button", { name: "Desactivar" }));
  expect(await screen.findByText(/No se puede desactivar al único/)).toBeVisible();
});

test("si cambia su propia cuenta, se actualizan el menú y los permisos", async () => {
  const { respuestas } = await abrirUsuarios({ "PUT /api/usuarios/1": [200, { ...JEFATURA, rol: "tens" }] });
  await pulsar("Editar a Usuario jefatura de prueba");
  await userEvent.selectOptions(campo(/^Rol/), "TENS");
  respuestas["GET /api/auth/me"] = [200, sesionDe("tens")];
  await pulsar("Guardar");
  expect(await screen.findByText("No tiene permiso para realizar esta acción.")).toBeVisible();
  expect(screen.getByRole("link", { name: "Registrar entrada" })).toBeInTheDocument();
});

test("sin conexión, conserva lo escrito", async () => {
  await abrirUsuarios({ [CREAR]: "sin conexión" });
  await llenar();
  await pulsar("Crear usuario");
  expect(await screen.findByText(/no se completó/)).toBeInTheDocument();
  expect(campo(/^Nombre de usuario/)).toHaveValue("tens2");
});

test.each(["tens", "tm"] as const)("el rol %s no tiene acceso", async (rol) => {
  abrir({ "GET /api/auth/me": [200, sesionDe(rol)] }, "/usuarios");
  expect(await screen.findByText("No tiene permiso para realizar esta acción.")).toBeVisible();
});

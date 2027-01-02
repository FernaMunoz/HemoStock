/*
 * IND-03: tiempo en pantalla de las cuatro operaciones, medido en Microsoft Edge.
 * Se ejecuta mientras corre locustfile.py. Requiere el paquete playwright-core:
 *
 *     URL=http://localhost:5173 node navegador.mjs
 */
import { chromium } from "playwright-core";

const VECES = 25; // IND-03 pide al menos 20
const navegador = await chromium.launch({ channel: "msedge" });
const p = await navegador.newPage({ viewport: { width: 1366, height: 768 } });
p.setDefaultTimeout(15000);
const tiempos = {};

async function medir(nombre, operacion) {
  const desde = performance.now();
  await operacion();
  (tiempos[nombre] ??= []).push(performance.now() - desde);
}
const ver = (texto) => p.getByText(texto).first().waitFor();
const titulo = (nombre) => p.getByRole("heading", { level: 1, name: nombre }).waitFor();
const ir = async (nombre) => {
  await p.getByRole("link", { name: nombre }).click();
  await titulo(nombre);
};
const codigo = (i) => `CAR-${String(2 * i + 2).padStart(4, "0")}`; // los pares son insumos

await p.goto(process.env.URL ?? "http://localhost:5173");
await p.getByLabel("Usuario").fill("tens1");
await p.getByLabel("Contraseña").fill("hemostock123");
await p.keyboard.press("Enter");

const inicio = Date.now(); // así cada medición crea lotes distintos
const lote = (i) => `NAV-${inicio}-${i}`;
const enDias = (n) =>
  new Date(Date.now() + n * 864e5).toISOString().slice(0, 10).split("-").reverse().join("/");
const vence = enDias(400);
const pronto = enDias(40);
for (let i = 0; i < VECES; i++) {
  // Salida: desde la lectura del código hasta el mensaje de éxito
  await ir("Registrar salida");
  const lector = p.getByRole("textbox", { name: /Código/ });
  await lector.fill(codigo(i));
  await medir("Registro de salida", async () => {
    await lector.press("Enter");
    await p.getByRole("button", { name: "Confirmar salida" }).click();
    await p.getByRole("dialog").getByRole("button", { name: "Confirmar" }).click();
    await ver(/Salida registrada/);
  });

  // Entrada: desde la confirmación hasta el mensaje de éxito
  await ir("Registrar entrada");
  await p.getByRole("textbox", { name: /Código/ }).fill(codigo(i));
  await p.keyboard.press("Enter");
  await p.getByRole("heading", { name: `Producto de carga ${codigo(i).slice(4)}` }).waitFor();
  await p.getByRole("textbox", { name: /^Lote/ }).fill(lote(i));
  await p.getByRole("textbox", { name: /vencimiento/i }).fill(vence);
  await p.getByRole("textbox", { name: /^Cantidad/ }).fill("5");
  await p.getByRole("textbox", { name: /factura/ }).fill("FAC-NAV");
  await p.keyboard.press("Enter");
  const confirmar = p.getByRole("dialog").getByRole("button", { name: "Confirmar" });
  await confirmar.waitFor();
  await medir("Registro de entrada", async () => {
    await confirmar.click();
    await ver(/Entrada registrada/);
  });

  // Consulta: desde que se abre el inventario hasta que se ve la tabla
  await medir("Consulta de inventario", async () => {
    await ir("Inventario");
    await p.getByRole("table").waitFor();
  });

  // Filtros: por nombre, lote, tipo y vencimiento, por turnos. Cada uno espera un
  // resultado que no estaba en pantalla antes de filtrar.
  const buscar = p.getByLabel("Buscar");
  const filtrar = [
    async () => { await buscar.fill(`carga ${codigo(i).slice(4)}`); await ver(/^1 producto$/); },
    async () => { await buscar.fill(lote(i)); await ver(/^1 producto$/); },
    async () => { await p.getByLabel("Tipo").selectOption({ label: "Reactivos" }); await ver("CAR-0001"); },
    async () => {
      await p.getByRole("textbox", { name: "Vence hasta" }).fill(pronto);
      await p.keyboard.press("Enter");
      await ver(/^1?\d productos$/); // sin filtrar son más de 100
    },
  ][i % 4];
  await medir("Consulta con filtros", filtrar);
}
await navegador.close();

for (const [nombre, t] of Object.entries(tiempos)) {
  t.sort((a, b) => a - b);
  const p95 = t[Math.ceil(t.length * 0.95) - 1];
  console.log(`${nombre}: ${t.length} veces, mediana ${Math.round(t[t.length >> 1])} ms, P95 ${Math.round(p95)} ms, máximo ${Math.round(t.at(-1))} ms`);
}

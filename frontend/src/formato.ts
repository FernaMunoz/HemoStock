import type { Movimiento, TipoMovimiento, TipoProducto, UnidadMedida } from "./api/tipos";

const FECHA_CHILE = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Santiago" });

/** Fecha de hoy en Chile, como `aaaa-mm-dd`. */
export const hoy = () => FECHA_CHILE.format(new Date());

/** `2027-06-30` → `30/06/2027` */
export const mostrarFecha = (iso: string) => iso.split("-").reverse().join("/");

/** Acepta `30/06/2027`, `30-6-2027` y `30062027`. Devuelve `aaaa-mm-dd`, o `null` si no existe. */
export function leerFecha(texto: string): string | null {
  const partes =
    /^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$/.exec(texto.trim()) ??
    /^(\d{2})(\d{2})(\d{4})$/.exec(texto.trim());
  if (!partes) return null;
  const iso = `${partes[3]}-${partes[2].padStart(2, "0")}-${partes[1].padStart(2, "0")}`;
  const fecha = new Date(`${iso}T00:00:00Z`);
  // JavaScript convierte el 31/02 en marzo: se compara para rechazarlo
  return !Number.isNaN(fecha.getTime()) && fecha.toISOString().startsWith(iso) ? iso : null;
}

/** Primera fecha de vencimiento que todavía se puede ingresar. */
export const manana = () =>
  new Date(Date.parse(hoy()) + 86_400_000).toISOString().slice(0, 10);

export const diasHasta = (iso: string) => (Date.parse(iso) - Date.parse(hoy())) / 86_400_000;

const PLURAL: Record<UnidadMedida, string> = {
  unidad: "unidades",
  caja: "cajas",
  frasco: "frascos",
  kit: "kits",
  bolsa: "bolsas",
  par: "pares",
  rollo: "rollos",
};

export const mostrarCantidad = (cantidad: number, unidad: UnidadMedida) =>
  `${cantidad.toLocaleString("es-CL")} ${cantidad === 1 ? unidad : PLURAL[unidad]}`;

export const NOMBRE_TIPO: Record<TipoProducto, string> = { insumo: "Insumo", reactivo: "Reactivo" };

/** `20` → «vence en 20 días»; `-1` → «venció hace 1 día» */
export function mostrarPlazo(dias: number) {
  if (dias === 0) return "venció hoy";
  const cuantos = `${Math.abs(dias)} ${Math.abs(dias) === 1 ? "día" : "días"}`;
  return dias < 0 ? `venció hace ${cuantos}` : `vence en ${cuantos}`;
}

/** Motivos de una baja (RF-02). */
export const NOMBRE_MOTIVO: Record<string, string> = {
  vencido: "Vencido",
  danado: "Dañado",
  otro: "Otro",
};

export const NOMBRE_MOVIMIENTO: Record<TipoMovimiento, string> = {
  entrada: "Entrada",
  uso: "Uso",
  baja: "Baja",
  ajuste: "Ajuste",
};

/** `-90` → «−90», `5` → «+5» */
export const conSigno = (n: number) =>
  `${n > 0 ? "+" : "−"}${Math.abs(n).toLocaleString("es-CL")}`;

/** El motivo de una baja es un código; el de un ajuste, un texto. */
export const mostrarMotivo = ({ tipo, motivo }: Movimiento) =>
  motivo === null ? "—" : tipo === "baja" ? (NOMBRE_MOTIVO[motivo] ?? motivo) : motivo;

/** Acepta `7:30`, `07:30` y `0730`. Devuelve `hh:mm`, o `null` si no existe. */
export function leerHora(texto: string): string | null {
  const partes = /^(\d{1,2}):(\d{2})$/.exec(texto.trim()) ?? /^(\d{2})(\d{2})$/.exec(texto.trim());
  if (!partes || Number(partes[1]) > 23 || Number(partes[2]) > 59) return null;
  return `${partes[1].padStart(2, "0")}:${partes[2]}`;
}

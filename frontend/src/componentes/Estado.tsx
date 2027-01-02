import { CalendarClock, CircleCheck, CircleX, PackageMinus } from "lucide-react";

import type { EstadoProducto, TipoAlerta } from "../api/tipos";

export const ESTADOS = {
  vencido: { nombre: "Vencido", icono: CircleX },
  por_vencer: { nombre: "Por vencer", icono: CalendarClock },
  stock_bajo: { nombre: "Stock bajo", icono: PackageMinus },
  disponible: { nombre: "Disponible", icono: CircleCheck },
} satisfies Record<EstadoProducto, unknown>;

/** Tipos de alerta, del más urgente al menos urgente. */
export const TIPOS_ALERTA: TipoAlerta[] = ["vencido", "proximo_vencimiento", "stock_bajo"];
export const ESTADO_DE_ALERTA: Record<TipoAlerta, { nombre: string; estado: EstadoProducto }> = {
  vencido: { nombre: "Vencido", estado: "vencido" },
  proximo_vencimiento: { nombre: "Próximo a vencer", estado: "por_vencer" },
  stock_bajo: { nombre: "Stock bajo", estado: "stock_bajo" },
};

/** Etiqueta de estado: color, ícono y texto. */
export function Estado({ estado }: { estado: EstadoProducto }) {
  const { nombre, icono: Icono } = ESTADOS[estado];
  return (
    <span className={`estado estado-${estado}`}>
      <Icono size={16} aria-hidden />
      <span>{nombre}</span>
    </span>
  );
}

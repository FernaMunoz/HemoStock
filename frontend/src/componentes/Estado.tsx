import { CalendarClock, CircleCheck, CircleX, PackageMinus } from "lucide-react";

import type { EstadoProducto } from "../api/tipos";

export const ESTADOS = {
  vencido: { nombre: "Vencido", icono: CircleX },
  por_vencer: { nombre: "Por vencer", icono: CalendarClock },
  stock_bajo: { nombre: "Stock bajo", icono: PackageMinus },
  disponible: { nombre: "Disponible", icono: CircleCheck },
} satisfies Record<EstadoProducto, unknown>;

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

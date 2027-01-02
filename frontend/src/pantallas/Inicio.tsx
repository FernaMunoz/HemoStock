import { CalendarClock, CircleX, PackageMinus } from "lucide-react";
import { useOutletContext } from "react-router";

import type { ListaAlertas } from "../api/tipos";

const TARJETAS = [
  { tipo: "vencido", texto: "Lotes vencidos", icono: CircleX },
  { tipo: "proximo_vencimiento", texto: "Próximos a vencer", icono: CalendarClock },
  { tipo: "stock_bajo", texto: "Con stock bajo", icono: PackageMinus },
] as const;

/** Resumen de las alertas del rol. El detalle irá en la pantalla Alertas (RF-03). */
export function Inicio() {
  const alertas = useOutletContext<ListaAlertas | null>();
  return (
    <section aria-labelledby="titulo-resumen">
      <h2 id="titulo-resumen">Alertas activas</h2>
      {alertas === null ? (
        <p role="status">Cargando alertas…</p>
      ) : (
        <ul className="resumen">
          {TARJETAS.map(({ tipo, texto, icono: Icono }) => (
            <li key={tipo} className={`tarjeta resumen-${tipo}`}>
              <Icono size={28} aria-hidden />
              <strong>{alertas.resumen[tipo]}</strong>
              <span>{texto}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

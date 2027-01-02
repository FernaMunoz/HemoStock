import { Link, useOutletContext } from "react-router";

import type { Alerta } from "../api/tipos";
import { ESTADO_DE_ALERTA, Estado, ESTADOS, TIPOS_ALERTA } from "../componentes/Estado";
import type { ContextoMarco } from "../componentes/Marco";
import { mostrarPlazo } from "../formato";
import { deSuTipo } from "../menu";
import { useSesion } from "../sesion/Sesion";

const TEXTOS = {
  vencido: "Lotes vencidos",
  proximo_vencimiento: "Próximos a vencer",
  stock_bajo: "Con stock bajo",
};
const MAS_URGENTES = 5;

/** Por tipo y, dentro de cada uno, primero lo que vence antes. */
const porUrgencia = (a: Alerta, b: Alerta) =>
  TIPOS_ALERTA.indexOf(a.tipo) - TIPOS_ALERTA.indexOf(b.tipo) ||
  (a.diasRestantes ?? 0) - (b.diasRestantes ?? 0);

const resumir = (a: Alerta) =>
  a.lote
    ? `${a.producto.nombre}: lote ${a.lote.codigoLote}, ${mostrarPlazo(a.diasRestantes!)}`
    : `${a.producto.nombre}: quedan ${a.stockDisponible} (mínimo ${a.stockMinimo})`;

/** Panel de alertas que se ve al iniciar sesión (RF-03). */
export function Inicio() {
  const { sesion } = useSesion();
  const { alertas } = useOutletContext<ContextoMarco>();
  return (
    <>
      <section aria-labelledby="titulo-resumen">
        <h2 id="titulo-resumen">Alertas activas{deSuTipo(sesion!.usuario.rol)}</h2>
        {alertas === null ? (
          <p role="status">Cargando alertas…</p>
        ) : (
          <ul className="resumen">
            {TIPOS_ALERTA.map((tipo) => {
              const Icono = ESTADOS[ESTADO_DE_ALERTA[tipo].estado].icono;
              return (
                <li key={tipo}>
                  <Link to={`/alertas?tipo=${tipo}`} className={`tarjeta resumen-${tipo}`}>
                    <Icono size={28} aria-hidden />
                    <strong>{alertas.resumen[tipo]}</strong>
                    <span>{TEXTOS[tipo]}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {alertas !== null && (
        <section className="tarjeta urgentes" aria-labelledby="titulo-urgentes">
          <h2 id="titulo-urgentes">Lo más urgente</h2>
          {alertas.total === 0 ? (
            <p>No hay alertas pendientes.</p>
          ) : (
            <>
              <ul>
                {[...alertas.items].sort(porUrgencia).slice(0, MAS_URGENTES).map((a) => (
                  <li key={a.id}>
                    <Estado estado={ESTADO_DE_ALERTA[a.tipo].estado} />
                    <span>{resumir(a)}</span>
                  </li>
                ))}
              </ul>
              <Link to="/alertas">Ver todas las alertas</Link>
            </>
          )}
        </section>
      )}
    </>
  );
}

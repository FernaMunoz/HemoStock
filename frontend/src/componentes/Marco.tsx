import { Power } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";

import { api, mensajeDe } from "../api/cliente";
import type { DatosSesion, ListaAlertas } from "../api/tipos";
import { deSuTipo, MENU, NOMBRE_ROL } from "../menu";
import { useSesion } from "../sesion/Sesion";
import { Mensaje } from "./Mensaje";

const CADA_60_SEGUNDOS = 60_000;

export interface ContextoMarco {
  alertas: ListaAlertas | null;
  /** Actualiza el contador después de registrar un movimiento. */
  recargarAlertas: () => void;
}

/** Alertas activas del rol: al cargar cada pantalla y cada 60 segundos. */
function useAlertas(ruta: string): ContextoMarco {
  const [alertas, setAlertas] = useState<ListaAlertas | null>(null);
  const [vez, setVez] = useState(0);
  useEffect(() => {
    let vigente = true;
    const consultar = (automatica: boolean) =>
      api
        .get<ListaAlertas>("/alertas?orden=tipo", { automatica })
        .then((datos) => vigente && setAlertas(datos))
        .catch(() => {}); // sin conexión o sin sesión: ya se avisa en otra parte
    consultar(false);
    const reloj = setInterval(() => consultar(true), CADA_60_SEGUNDOS);
    return () => {
      vigente = false;
      clearInterval(reloj);
    };
  }, [ruta, vez]);
  const recargarAlertas = useCallback(() => setVez((n) => n + 1), []);
  return { alertas, recargarAlertas };
}

const FORMATO_HORA = new Intl.DateTimeFormat("es-CL", {
  timeZone: "America/Santiago",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export function formatearFechaHora(fecha: Date) {
  const p = Object.fromEntries(FORMATO_HORA.formatToParts(fecha).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}`;
}

function Reloj() {
  const [ahora, setAhora] = useState(() => new Date());
  useEffect(() => {
    const reloj = setInterval(() => setAhora(new Date()), 1000);
    return () => clearInterval(reloj);
  }, []);
  return <time dateTime={ahora.toISOString()}>{formatearFechaHora(ahora)}</time>;
}

/** Menú lateral y encabezado, comunes a todas las pantallas. */
export function Marco({ sesion }: { sesion: DatosSesion }) {
  const { salir } = useSesion();
  const { pathname } = useLocation();
  const contexto = useAlertas(pathname);
  const { alertas } = contexto;
  const [errorSalir, setErrorSalir] = useState<string | null>(null);
  const { usuario } = sesion;
  const conContador = (ruta: string, opcion: string) =>
    ruta === "/alertas" && alertas !== null ? `${opcion}, ${alertas.total} activas` : opcion;
  const opcion = MENU.find((o) => o.ruta === pathname);
  const titulo = opcion
    ? opcion.titulo + (opcion.porTipo ? deSuTipo(usuario.rol) : "")
    : "HemoStock";

  useEffect(() => {
    document.title = titulo === "HemoStock" ? titulo : `${titulo} · HemoStock`;
  }, [titulo]);

  return (
    <div className="marco">
      <aside className="menu">
        <Link to="/" className="menu-logo" aria-label="HemoStock, volver al inicio">
          <img className="logo-completo" src="/logo-hemostock.png" alt="" />
          <img className="logo-icono" src="/icono.png" alt="" />
        </Link>
        <nav aria-label="Menú principal">
          {MENU.filter((o) => !o.oculta && o.roles.includes(usuario.rol)).map(({ ruta, titulo, icono: Icono }) => (
            <NavLink key={ruta} to={ruta} end className="menu-opcion" title={titulo} aria-label={conContador(ruta, titulo)}>
              <Icono size={20} aria-hidden />
              <span className="menu-texto">{titulo}</span>
              {ruta === "/alertas" && alertas !== null && alertas.total > 0 && (
                <span className="contador">{alertas.total}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="menu-usuario">
          <div className="menu-texto">
            <strong>{usuario.nombreCompleto}</strong>
            <span>{NOMBRE_ROL[usuario.rol]}</span>
          </div>
          <button
            type="button"
            className="menu-opcion"
            title="Cerrar sesión"
            onClick={() => salir().catch((error) => setErrorSalir(mensajeDe(error)))}
          >
            <Power size={20} aria-hidden />
            <span className="menu-texto">Cerrar sesión</span>
          </button>
        </div>
      </aside>
      <div className="trabajo">
        <header className="encabezado">
          <h1>{titulo}</h1>
          <Reloj />
        </header>
        <main>
          {errorSalir && <Mensaje tipo="error">{errorSalir}</Mensaje>}
          <Outlet context={contexto} />
        </main>
      </div>
    </div>
  );
}

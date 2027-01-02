import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";

import { api, mensajeDe } from "../api/cliente";
import type { EstadoProducto, Lista, Lote, ProductoInventario, TipoProducto } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Estado, ESTADOS } from "../componentes/Estado";
import { Mensaje } from "../componentes/Mensaje";
import { leerFecha, mostrarCantidad, mostrarFecha, NOMBRE_TIPO } from "../formato";
import { TIPO_DEL_ROL } from "../menu";
import { useSesion } from "../sesion/Sesion";
import { useLectura } from "../sesion/useLectura";

const ESPERA_AL_ESCRIBIR_MS = 300;
const ERROR_CONSULTA = "No es posible consultar el stock en este momento.";

const COLUMNAS = [
  ["nombre", "Producto"],
  ["tipo", "Tipo"],
  ["loteProximo", "Lote que vence primero"],
  ["proximoVencimiento", "Vencimiento"],
  ["stockDisponible", "Stock disponible"],
  ["stockMinimo", "Stock mínimo"],
  ["estado", "Estado"],
] as const;

interface Filtros {
  q: string;
  tipo: TipoProducto | "";
  estado: EstadoProducto | "";
  venceDesde: string;
  venceHasta: string;
  orden: string;
  pagina: number;
}
const SIN_FILTROS = { tipo: "", estado: "", venceDesde: "", venceHasta: "" } as const;
const SIN_FECHAS = { venceDesde: "", venceHasta: "" };

function rutaDe(filtros: Filtros) {
  const parametros = new URLSearchParams();
  for (const [nombre, valor] of Object.entries(filtros))
    if (valor !== "") parametros.set(nombre, String(valor));
  return `/inventario?${parametros}`;
}

/** RF-08: consulta del stock. Todos los roles ven ambos tipos; solo cambia el filtro inicial. */
export function Inventario() {
  const { sesion } = useSesion();
  const [filtros, setFiltros] = useState<Filtros>({
    q: "",
    ...SIN_FILTROS,
    tipo: TIPO_DEL_ROL[sesion!.usuario.rol] ?? "",
    orden: "nombre",
    pagina: 1,
  });
  const [texto, setTexto] = useState("");
  const [errorTexto, setErrorTexto] = useState<string>();
  const [fechas, setFechas] = useState(SIN_FECHAS);
  const [erroresFecha, setErroresFecha] = useState<Partial<typeof SIN_FECHAS>>({});
  const [lista, setLista] = useState<Lista<ProductoInventario> | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(false);
  const [vez, setVez] = useState(0);
  const [abierto, setAbierto] = useState<number | null>(null);
  /** Código recién leído: si no aparece, se informa el motivo. */
  const [leido, setLeido] = useState<string | null>(null);
  const [motivo, setMotivo] = useState<string | null>(null);
  const campoTexto = useRef<HTMLInputElement>(null);
  const espera = useRef<ReturnType<typeof setTimeout>>();
  const leer = useLectura();

  useEffect(() => {
    campoTexto.current?.focus();
    return () => clearTimeout(espera.current);
  }, []);

  const ruta = rutaDe(filtros);
  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setMotivo(null);
    (async () => {
      try {
        const datos = await api.get<Lista<ProductoInventario>>(ruta);
        // El código puede no existir o ser de un producto desactivado: lo explica la API
        const porque =
          leido && datos.total === 0
            ? await api
                .get(`/productos?codigo=${encodeURIComponent(leido)}`)
                .then(() => null, mensajeDe)
            : null;
        if (!vigente) return;
        setLista(datos);
        setMotivo(porque);
        setError(false);
      } catch {
        if (vigente) setError(true);
      } finally {
        if (vigente) setCargando(false);
      }
    })();
    return () => {
      vigente = false;
    };
  }, [ruta, leido, vez]);

  function filtrar(cambios: Partial<Filtros>) {
    setFiltros((f) => ({ ...f, pagina: 1, ...cambios }));
  }

  function buscar(valor: string) {
    clearTimeout(espera.current);
    const q = valor.trim();
    setErrorTexto(q.length === 1 ? "Escriba al menos 2 caracteres." : undefined);
    setLeido(null);
    filtrar({ q: q.length === 1 ? "" : q });
  }

  function escribir(valor: string) {
    setTexto(valor);
    clearTimeout(espera.current);
    espera.current = setTimeout(() => buscar(valor), ESPERA_AL_ESCRIBIR_MS);
  }

  function alPresionar(evento: KeyboardEvent) {
    const codigo = leer(evento);
    if (evento.key !== "Enter") return;
    evento.preventDefault();
    if (codigo === null) return buscar(texto);
    // Un código leído se busca en todo el catálogo, aunque haya filtros aplicados
    clearTimeout(espera.current);
    setTexto(codigo);
    setErrorTexto(undefined);
    setLeido(codigo);
    quitarFiltros({ q: codigo });
    // Queda seleccionado: la próxima lectura lo reemplaza
    requestAnimationFrame(() => campoTexto.current?.select());
  }

  function quitarFiltros(cambios: Partial<Filtros> = {}) {
    setFechas(SIN_FECHAS);
    setErroresFecha({});
    filtrar({ ...SIN_FILTROS, ...cambios });
  }

  function aplicarFechas() {
    const errores: typeof erroresFecha = {};
    const leidas = { ...SIN_FECHAS };
    const escritas = { ...fechas };
    for (const campo of ["venceDesde", "venceHasta"] as const) {
      if (!fechas[campo].trim()) continue;
      const iso = leerFecha(fechas[campo]);
      if (iso) {
        leidas[campo] = iso;
        escritas[campo] = mostrarFecha(iso);
      } else errores[campo] = "La fecha no es válida. Use el formato dd/mm/aaaa.";
    }
    if (leidas.venceDesde && leidas.venceHasta && leidas.venceDesde > leidas.venceHasta)
      errores.venceHasta = "Debe ser igual o posterior a la fecha «desde».";
    setFechas(escritas);
    setErroresFecha(errores);
    if (Object.keys(errores).length > 0) return;
    if (leidas.venceDesde !== filtros.venceDesde || leidas.venceHasta !== filtros.venceHasta)
      filtrar(leidas);
  }

  const columna = filtros.orden.replace("-", "");
  const descendente = filtros.orden.startsWith("-");
  const conFiltros = Boolean(
    filtros.tipo || filtros.estado || filtros.venceDesde || filtros.venceHasta,
  );
  const paginas = lista ? Math.max(1, Math.ceil(lista.total / lista.porPagina)) : 1;

  const campoFecha = (campo: keyof typeof SIN_FECHAS, etiqueta: string) => (
    <Campo
      etiqueta={etiqueta}
      placeholder="dd/mm/aaaa"
      autoComplete="off"
      value={fechas[campo]}
      error={erroresFecha[campo]}
      onChange={(e) => setFechas({ ...fechas, [campo]: e.target.value })}
      onBlur={aplicarFechas}
      onKeyDown={(e) => e.key === "Enter" && aplicarFechas()}
    />
  );

  return (
    <>
      <section className="tarjeta filtros" aria-label="Búsqueda y filtros">
        <Campo
          ref={campoTexto}
          etiqueta="Buscar"
          placeholder="Nombre, código de barras o lote"
          autoComplete="off"
          value={texto}
          error={errorTexto}
          onChange={(e) => escribir(e.target.value)}
          onKeyDown={alPresionar}
        />
        <Seleccion
          etiqueta="Tipo"
          valor={filtros.tipo}
          alCambiar={(tipo) => filtrar({ tipo: tipo as Filtros["tipo"] })}
        >
          <option value="">Todos</option>
          <option value="insumo">Insumos</option>
          <option value="reactivo">Reactivos</option>
        </Seleccion>
        <Seleccion
          etiqueta="Estado"
          valor={filtros.estado}
          alCambiar={(estado) => filtrar({ estado: estado as Filtros["estado"] })}
        >
          <option value="">Todos</option>
          {Object.entries(ESTADOS).map(([valor, { nombre }]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </Seleccion>
        {campoFecha("venceDesde", "Vence desde")}
        {campoFecha("venceHasta", "Vence hasta")}
      </section>

      {error ? (
        <>
          <Mensaje tipo="error">{ERROR_CONSULTA}</Mensaje>
          <div>
            <button
              type="button"
              className="boton boton-secundario"
              disabled={cargando}
              onClick={() => setVez(vez + 1)}
            >
              Reintentar
            </button>
          </div>
        </>
      ) : (
        <section className="tarjeta" aria-label="Productos" aria-busy={cargando}>
          <div className="tabla-pie">
            <p role="status">
              {lista === null
                ? "Cargando productos…"
                : lista.total === 0
                  ? (motivo ?? "No se encontraron productos.")
                  : lista.total === 1
                    ? "1 producto"
                    : `${lista.total} productos`}
            </p>
            {conFiltros && (
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => quitarFiltros()}
              >
                Quitar filtros
              </button>
            )}
          </div>
          {lista !== null && lista.total > 0 && (
            <div className="tabla-marco">
              <table className="tabla">
                <thead>
                  <tr>
                    {COLUMNAS.map(([clave, nombre]) => {
                      const activa = columna === clave;
                      const Icono = !activa ? ArrowUpDown : descendente ? ArrowDown : ArrowUp;
                      return (
                        <th
                          key={clave}
                          scope="col"
                          className={clave.startsWith("stock") ? "numero" : undefined}
                          aria-sort={
                            activa ? (descendente ? "descending" : "ascending") : undefined
                          }
                        >
                          <button
                            type="button"
                            onClick={() =>
                              filtrar({ orden: activa && !descendente ? `-${clave}` : clave })
                            }
                          >
                            {nombre}
                            <Icono size={14} aria-hidden />
                          </button>
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  {lista.items.map((p) => (
                    <Fragment key={p.id}>
                      <tr>
                        <td>
                          <button
                            type="button"
                            className="tabla-abrir"
                            aria-expanded={abierto === p.id}
                            onClick={() => setAbierto(abierto === p.id ? null : p.id)}
                          >
                            {abierto === p.id ? (
                              <ChevronDown size={18} aria-hidden />
                            ) : (
                              <ChevronRight size={18} aria-hidden />
                            )}
                            <span>
                              <strong>{p.nombre}</strong>
                              <small>{p.codigoBarras}</small>
                            </span>
                          </button>
                        </td>
                        <td>{NOMBRE_TIPO[p.tipo]}</td>
                        <td>{p.loteProximo ?? "—"}</td>
                        <td>{p.proximoVencimiento ? mostrarFecha(p.proximoVencimiento) : "—"}</td>
                        <td className="numero">
                          {mostrarCantidad(p.stockDisponible, p.unidadMedida)}
                        </td>
                        <td className="numero">
                          {p.stockMinimo === null ? "Sin definir" : p.stockMinimo.toLocaleString("es-CL")}
                        </td>
                        <td>
                          <span className="estados">
                            {p.estados.map((e) => (
                              <Estado key={e} estado={e} />
                            ))}
                          </span>
                        </td>
                      </tr>
                      {abierto === p.id && (
                        <tr className="tabla-detalle">
                          <td colSpan={COLUMNAS.length}>
                            <Lotes producto={p} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {lista !== null && paginas > 1 && (
            <nav className="tabla-pie" aria-label="Páginas">
              <button
                type="button"
                className="boton boton-secundario"
                disabled={filtros.pagina <= 1}
                onClick={() => filtrar({ pagina: filtros.pagina - 1 })}
              >
                Anterior
              </button>
              <span>
                Página {lista.pagina} de {paginas}
              </span>
              <button
                type="button"
                className="boton boton-secundario"
                disabled={filtros.pagina >= paginas}
                onClick={() => filtrar({ pagina: filtros.pagina + 1 })}
              >
                Siguiente
              </button>
            </nav>
          )}
        </section>
      )}
    </>
  );
}

interface PropsSeleccion {
  etiqueta: string;
  valor: string;
  alCambiar: (valor: string) => void;
  children: ReactNode;
}

function Seleccion({ etiqueta, valor, alCambiar, children }: PropsSeleccion) {
  const id = useId();
  return (
    <div className="campo">
      <label htmlFor={id}>{etiqueta}</label>
      <select id={id} value={valor} onChange={(e) => alCambiar(e.target.value)}>
        {children}
      </select>
    </div>
  );
}

function plazo(dias: number) {
  if (dias === 0) return "venció hoy";
  const cuantos = `${Math.abs(dias)} ${Math.abs(dias) === 1 ? "día" : "días"}`;
  return dias < 0 ? `venció hace ${cuantos}` : `vence en ${cuantos}`;
}

/** Lotes con stock del producto, incluidos los vencidos. */
function Lotes({ producto }: { producto: ProductoInventario }) {
  const [lotes, setLotes] = useState<Lote[] | null>(null);
  const [error, setError] = useState(false);
  const [vez, setVez] = useState(0);
  useEffect(() => {
    let vigente = true;
    setError(false);
    api
      .get<{ lotes: Lote[] }>(`/productos/${producto.id}/lotes?incluirVencidos=true`)
      .then(
        (datos) => vigente && setLotes(datos.lotes),
        () => vigente && setError(true),
      );
    return () => {
      vigente = false;
    };
  }, [producto, vez]);

  if (error)
    return (
      <div className="tabla-pie">
        <Mensaje tipo="error">{ERROR_CONSULTA}</Mensaje>
        <button type="button" className="boton boton-secundario" onClick={() => setVez(vez + 1)}>
          Reintentar
        </button>
      </div>
    );
  if (lotes === null) return <p role="status">Cargando lotes…</p>;
  if (lotes.length === 0) return <p role="status">No quedan lotes con stock.</p>;
  return (
    <table className="tabla" aria-label={`Lotes de ${producto.nombre}`}>
      <thead>
        <tr>
          <th scope="col">Lote</th>
          <th scope="col">Vencimiento</th>
          <th scope="col" className="numero">
            Stock del lote
          </th>
          <th scope="col">Estado</th>
        </tr>
      </thead>
      <tbody>
        {lotes.map((l) => (
          <tr key={l.id}>
            <td>{l.codigoLote}</td>
            <td>
              {mostrarFecha(l.fechaVencimiento)} <small>({plazo(l.diasRestantes)})</small>
            </td>
            <td className="numero">{mostrarCantidad(l.stock, producto.unidadMedida)}</td>
            <td>
              <Estado estado={l.estado} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

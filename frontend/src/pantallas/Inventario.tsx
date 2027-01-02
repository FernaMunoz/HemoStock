import { Fragment, useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Link, useOutletContext } from "react-router";

import { api, mensajeDe } from "../api/cliente";
import type { EstadoProducto, Lista, Lote, ProductoInventario, TipoProducto } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Estado, ESTADOS } from "../componentes/Estado";
import type { ContextoMarco } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { Periodo } from "../componentes/Periodo";
import { AbrirFila, Encabezado, Paginas, Seleccion, type Columna } from "../componentes/Tabla";
import { mostrarCantidad, mostrarFecha, mostrarPlazo, NOMBRE_TIPO } from "../formato";
import { TIPO_DEL_ROL } from "../menu";
import { seleccionar, useEnfocarDespues, useMensaje } from "../registro";
import { useSesion } from "../sesion/Sesion";
import { useLectura } from "../sesion/useLectura";
import { CambiarEstadoProducto, EditarProducto } from "./Catalogo";

const ESPERA_AL_ESCRIBIR_MS = 300;
const ERROR_CONSULTA = "No es posible consultar el stock en este momento.";

const COLUMNAS: Columna[] = [
  { clave: "nombre", nombre: "Producto" },
  { clave: "tipo", nombre: "Tipo" },
  { clave: "loteProximo", nombre: "Lote que vence primero" },
  { clave: "proximoVencimiento", nombre: "Vencimiento" },
  { clave: "stockDisponible", nombre: "Stock disponible", numero: true },
  { clave: "stockMinimo", nombre: "Stock mínimo", numero: true },
  { clave: "estado", nombre: "Estado" },
];

interface Filtros {
  q: string;
  tipo: TipoProducto | "";
  /** «desactivado» no es un estado del stock: muestra los productos fuera de uso (RF-06). */
  estado: EstadoProducto | "desactivado" | "";
  venceDesde: string;
  venceHasta: string;
  orden: string;
  pagina: number;
}
const SIN_FILTROS = { tipo: "", estado: "", venceDesde: "", venceHasta: "" } as const;

function rutaDe(filtros: Filtros) {
  const parametros = new URLSearchParams();
  for (const [nombre, valor] of Object.entries(filtros)) {
    if (valor === "desactivado") parametros.set("activo", "false");
    else if (valor !== "") parametros.set(nombre, String(valor));
  }
  return `/inventario?${parametros}`;
}

/** RF-08: consulta del stock. Todos los roles ven ambos tipos; solo cambia el filtro inicial. */
export function Inventario() {
  const { sesion } = useSesion();
  const { recargarAlertas } = useOutletContext<ContextoMarco>();
  const tipoPropio = TIPO_DEL_ROL[sesion!.usuario.rol]; // la jefatura no edita el catálogo
  const [filtros, setFiltros] = useState<Filtros>({
    q: "",
    ...SIN_FILTROS,
    tipo: tipoPropio ?? "",
    orden: "nombre",
    pagina: 1,
  });
  const [texto, setTexto] = useState("");
  const [errorTexto, setErrorTexto] = useState<string>();
  const [vecesLimpio, setVecesLimpio] = useState(0);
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
  const [mensaje, setMensaje] = useMensaje();
  const [cambio, setCambio] = useState<{
    producto: ProductoInventario;
    accion: "editar" | "estado";
  } | null>(null);
  const enfocarDespues = useEnfocarDespues(cambio !== null);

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
    requestAnimationFrame(() => seleccionar(campoTexto.current));
  }

  function quitarFiltros(cambios: Partial<Filtros> = {}) {
    setVecesLimpio((n) => n + 1);
    filtrar({ ...SIN_FILTROS, ...cambios });
  }

  function abrirCambio(producto: ProductoInventario, accion: "editar" | "estado") {
    setMensaje(null);
    setCambio({ producto, accion });
  }

  function alGuardar(texto: string) {
    setMensaje({ tipo: "exito", texto });
    setVez(vez + 1);
    if (cambio!.accion === "estado") {
      setAbierto(null);
      recargarAlertas();
      // El producto sale de esta lista, y su botón ya no puede recibir el foco
      enfocarDespues(() => campoTexto.current?.focus());
    }
    setCambio(null);
  }

  const conFiltros = Boolean(
    filtros.tipo || filtros.estado || filtros.venceDesde || filtros.venceHasta,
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
          {tipoPropio && <option value="desactivado">Desactivado</option>}
        </Seleccion>
        <Periodo
          key={vecesLimpio}
          etiquetas={{ desde: "Vence desde", hasta: "Vence hasta" }}
          alAplicar={({ desde, hasta }) => filtrar({ venceDesde: desde, venceHasta: hasta })}
        />
      </section>

      {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}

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
                <Encabezado
                  columnas={COLUMNAS}
                  orden={filtros.orden}
                  alOrdenar={(orden) => filtrar({ orden })}
                />
                <tbody>
                  {lista.items.map((p) => (
                    <Fragment key={p.id}>
                      <tr>
                        <td>
                          <AbrirFila
                            abierto={abierto === p.id}
                            alCambiar={() => setAbierto(abierto === p.id ? null : p.id)}
                          >
                            <strong>{p.nombre}</strong>
                            <small>{p.codigoBarras}</small>
                          </AbrirFila>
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
                            {p.activo
                              ? p.estados.map((e) => <Estado key={e} estado={e} />)
                              : "Desactivado"}
                          </span>
                        </td>
                      </tr>
                      {abierto === p.id && (
                        <tr className="tabla-detalle">
                          <td colSpan={COLUMNAS.length}>
                            <Lotes producto={p} />
                            {p.tipo === tipoPropio && (
                              <div className="acciones-detalle">
                                <button
                                  type="button"
                                  className="boton boton-secundario"
                                  onClick={() => abrirCambio(p, "editar")}
                                >
                                  Editar producto
                                </button>
                                <button
                                  type="button"
                                  className="boton boton-secundario"
                                  onClick={() => abrirCambio(p, "estado")}
                                >
                                  {p.activo ? "Desactivar" : "Reactivar"}
                                </button>
                                {p.activo && (
                                  <Link to="/ajustes" state={{ productoId: p.id }}>
                                    Ver o corregir sus movimientos
                                  </Link>
                                )}
                              </div>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {lista !== null && (
            <Paginas
              pagina={filtros.pagina}
              total={lista.total}
              porPagina={lista.porPagina}
              alCambiar={(pagina) => filtrar({ pagina })}
            />
          )}
        </section>
      )}

      {cambio?.accion === "editar" && (
        <EditarProducto
          producto={cambio.producto}
          alCancelar={() => setCambio(null)}
          alGuardar={alGuardar}
        />
      )}
      {cambio?.accion === "estado" && (
        <CambiarEstadoProducto
          producto={cambio.producto}
          alCancelar={() => setCambio(null)}
          alGuardar={alGuardar}
        />
      )}
    </>
  );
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
              {mostrarFecha(l.fechaVencimiento)} <small>({mostrarPlazo(l.diasRestantes)})</small>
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

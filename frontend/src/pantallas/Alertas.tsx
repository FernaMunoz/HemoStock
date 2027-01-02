import { Check } from "lucide-react";
import { Fragment, useEffect, useState } from "react";
import { useNavigate, useOutletContext, useSearchParams } from "react-router";

import { api, mensajeDe } from "../api/cliente";
import type { Alerta, ListaAlertas, TipoAlerta, TipoProducto } from "../api/tipos";
import { ESTADO_DE_ALERTA, Estado, TIPOS_ALERTA } from "../componentes/Estado";
import { formatearFechaHora, type ContextoMarco } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { AbrirFila, Encabezado, Paginas, Seleccion, type Columna } from "../componentes/Tabla";
import { mostrarFecha, mostrarPlazo, NOMBRE_TIPO } from "../formato";
import { useSesion } from "../sesion/Sesion";
import type { Criterio } from "./Trazabilidad";

const COLUMNAS: Columna[] = [
  { clave: "tipo", nombre: "Alerta" },
  { clave: "producto", nombre: "Producto" },
  { clave: "lote", nombre: "Lote" },
  { clave: "diasRestantes", nombre: "Vencimiento" },
  { clave: "stockLote", nombre: "Stock del lote", numero: true },
  { clave: "stockDisponible", nombre: "Stock disponible", numero: true },
  { clave: "stockMinimo", nombre: "Stock mínimo", numero: true },
];
const REVISION: Columna = { clave: "revisadaEn", nombre: "Revisión" };
const CIERRE: Columna = { clave: "cerradaEn", nombre: "Cierre" };
const TIPO_PRODUCTO: Columna = { clave: "tipoProducto", nombre: "Tipo" };

const cuando = (fecha: string) => formatearFechaHora(new Date(fecha));

/** Historial que abre la alerta: el del lote o, si es de stock bajo, el del producto. */
const criterioDe = ({ producto, lote }: Alerta): Criterio =>
  lote
    ? { parametro: "lote", valor: String(lote.id), nombre: `${producto.nombre}, lote ${lote.codigoLote}` }
    : { parametro: "producto", valor: String(producto.id), nombre: producto.nombre };

/** RF-03: alertas activas del rol e historial de las cerradas. */
export function Alertas() {
  const { sesion } = useSesion();
  const esJefatura = sesion!.usuario.rol === "jefatura";
  const { recargarAlertas } = useOutletContext<ContextoMarco>();
  const navegar = useNavigate();
  // El filtro va en la dirección: así el resumen de Inicio puede enlazar cada tipo
  const [parametros, setParametros] = useSearchParams();
  const pedido = parametros.get("tipo") as TipoAlerta;
  const tipo = TIPOS_ALERTA.includes(pedido) ? pedido : "";

  const [tipoProducto, setTipoProducto] = useState<TipoProducto | "">("");
  const [activas, setActivas] = useState(true);
  const [orden, setOrden] = useState("tipo");
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<ListaAlertas | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [errorMarcar, setErrorMarcar] = useState<string | null>(null);
  const [marcando, setMarcando] = useState<number | null>(null);
  const [abierta, setAbierta] = useState<number | null>(null);
  const [vez, setVez] = useState(0);

  const consulta = new URLSearchParams({ activa: String(activas), orden, pagina: String(pagina) });
  if (tipo) consulta.set("tipo", tipo);
  if (tipoProducto) consulta.set("tipoProducto", tipoProducto);
  const ruta = `/alertas?${consulta}`;

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    api
      .get<ListaAlertas>(ruta)
      .then(
        (datos) => {
          if (!vigente) return;
          setLista(datos);
          setError(null);
        },
        (e) => vigente && setError(mensajeDe(e)),
      )
      .finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
  }, [ruta, vez]);

  function filtrarTipo(nuevo: string) {
    setPagina(1);
    setParametros(nuevo ? { tipo: nuevo } : {}, { replace: true });
  }

  async function marcar(alerta: Alerta) {
    setErrorMarcar(null);
    setMarcando(alerta.id);
    try {
      const actualizada = await api.patch<Alerta>(`/alertas/${alerta.id}/revisada`);
      setLista((l) =>
        l && { ...l, items: l.items.map((a) => (a.id === actualizada.id ? actualizada : a)) },
      );
      recargarAlertas();
    } catch (e) {
      setErrorMarcar(mensajeDe(e));
    } finally {
      setMarcando(null);
    }
  }

  const columnas = [
    ...COLUMNAS.slice(0, 2),
    ...(esJefatura ? [TIPO_PRODUCTO] : []),
    ...COLUMNAS.slice(2),
    activas ? REVISION : CIERRE,
  ];
  const sinAlertas = activas && !tipo && !tipoProducto;
  const total = lista?.total ?? 0;
  const genero = activas ? "activa" : "cerrada";

  return (
    <>
      <section className="tarjeta filtros" aria-label="Filtros">
        <Seleccion etiqueta="Tipo de alerta" valor={tipo} alCambiar={filtrarTipo}>
          <option value="">Todas</option>
          {TIPOS_ALERTA.map((t) => (
            <option key={t} value={t}>
              {ESTADO_DE_ALERTA[t].nombre}
              {activas && lista ? ` (${lista.resumen[t]})` : ""}
            </option>
          ))}
        </Seleccion>
        {esJefatura && (
          <Seleccion
            etiqueta="Tipo de producto"
            valor={tipoProducto}
            alCambiar={(valor) => {
              setPagina(1);
              setTipoProducto(valor as TipoProducto | "");
            }}
          >
            <option value="">Todos</option>
            <option value="insumo">Insumos</option>
            <option value="reactivo">Reactivos</option>
          </Seleccion>
        )}
        <Seleccion
          etiqueta="Mostrar"
          valor={activas ? "activas" : "cerradas"}
          alCambiar={(valor) => {
            setPagina(1);
            setAbierta(null);
            setActivas(valor === "activas");
            setOrden(valor === "activas" ? "tipo" : "-cerradaEn");
          }}
        >
          <option value="activas">Activas</option>
          <option value="cerradas">Cerradas (historial)</option>
        </Seleccion>
      </section>

      {errorMarcar && <Mensaje tipo="error">{errorMarcar}</Mensaje>}
      {error ? (
        <>
          <Mensaje tipo="error">{error}</Mensaje>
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
        <section className="tarjeta" aria-label="Lista de alertas" aria-busy={cargando}>
          <p role="status">
            {lista === null
              ? "Cargando alertas…"
              : total > 0
                ? `${total} ${total === 1 ? `alerta ${genero}` : `alertas ${genero}s`}`
                : sinAlertas
                  ? "No hay alertas pendientes."
                  : "No se encontraron alertas."}
          </p>
          {lista !== null && total > 0 && (
            <div className="tabla-marco">
              <table className="tabla">
                <Encabezado
                  columnas={columnas}
                  orden={orden}
                  alOrdenar={(nuevo) => {
                    setPagina(1);
                    setOrden(nuevo);
                  }}
                />
                <tbody>
                  {lista.items.map((a) => (
                    <Fragment key={a.id}>
                      <tr>
                        <td>
                          <Estado estado={ESTADO_DE_ALERTA[a.tipo].estado} />
                        </td>
                        <td>
                          <AbrirFila
                            abierto={abierta === a.id}
                            alCambiar={() => setAbierta(abierta === a.id ? null : a.id)}
                          >
                            <strong>{a.producto.nombre}</strong>
                          </AbrirFila>
                        </td>
                        {esJefatura && <td>{NOMBRE_TIPO[a.producto.tipo]}</td>}
                        <td className="sin-cortar">{a.lote?.codigoLote ?? "—"}</td>
                        <td className="sin-cortar">
                          {a.lote ? (
                            <>
                              {mostrarFecha(a.lote.fechaVencimiento)}
                              <br />
                              <small>({mostrarPlazo(a.diasRestantes!)})</small>
                            </>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="numero">{a.lote?.stock.toLocaleString("es-CL") ?? "—"}</td>
                        <td className="numero">{a.stockDisponible.toLocaleString("es-CL")}</td>
                        <td className="numero">
                          {a.stockMinimo?.toLocaleString("es-CL") ?? "Sin definir"}
                        </td>
                        <td>
                          {!activas ? (
                            cuando(a.cerradaEn!)
                          ) : a.revisadaEn ? (
                            <span className="revisada">
                              <Check size={16} aria-hidden />
                              Revisada
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="boton boton-secundario boton-corto"
                              disabled={marcando !== null}
                              aria-label={`Marcar como revisada: ${ESTADO_DE_ALERTA[a.tipo].nombre}, ${a.producto.nombre}`}
                              onClick={() => marcar(a)}
                            >
                              Marcar como revisada
                            </button>
                          )}
                        </td>
                      </tr>
                      {abierta === a.id && (
                        <tr className="tabla-detalle">
                          <td colSpan={columnas.length}>
                            <dl className="detalle">
                              <dt>Creada</dt>
                              <dd>{cuando(a.creadaEn)}</dd>
                              <dt>Revisada</dt>
                              <dd>
                                {a.revisadaEn
                                  ? `${cuando(a.revisadaEn)}, por ${a.revisadaPor?.nombreCompleto}`
                                  : "Sin revisar"}
                              </dd>
                              {a.cerradaEn && (
                                <>
                                  <dt>Cerrada</dt>
                                  <dd>{cuando(a.cerradaEn)}</dd>
                                </>
                              )}
                              {a.activa && (
                                <>
                                  <dt>Cómo se resuelve</dt>
                                  <dd>
                                    {a.tipo === "stock_bajo"
                                      ? "Se cierra sola al ingresar stock por sobre el mínimo."
                                      : a.tipo === "vencido"
                                        ? "Se cierra sola al dar de baja todo el lote."
                                        : "Use este lote primero. Se cierra sola cuando se agota."}
                                  </dd>
                                </>
                              )}
                            </dl>
                            {a.activa && a.tipo === "vencido" && !esJefatura && (
                              <button
                                type="button"
                                className="boton boton-principal"
                                onClick={() =>
                                  navegar("/salida", {
                                    state: { baja: { productoId: a.producto.id, loteId: a.lote!.id } },
                                  })
                                }
                              >
                                Dar de baja el lote
                              </button>
                            )}
                            {esJefatura && (
                              <button
                                type="button"
                                className="boton boton-principal"
                                onClick={() => navegar("/trazabilidad", { state: { criterio: criterioDe(a) } })}
                              >
                                Ver trazabilidad
                              </button>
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
              pagina={pagina}
              total={lista.total}
              porPagina={lista.porPagina}
              alCambiar={setPagina}
            />
          )}
        </section>
      )}
    </>
  );
}

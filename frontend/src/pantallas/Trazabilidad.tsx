import { Search, X } from "lucide-react";
import { Fragment, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useLocation } from "react-router";

import { api, mensajeDe } from "../api/cliente";
import type {
  Lista,
  Movimiento,
  Producto,
  TipoMovimiento,
  UsuarioRegistrado,
} from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { formatearFechaHora } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { Periodo } from "../componentes/Periodo";
import { AbrirFila, Encabezado, Paginas, Seleccion, type Columna } from "../componentes/Tabla";
import { mostrarFecha, NOMBRE_MOTIVO, NOMBRE_TIPO } from "../formato";
import { seleccionar } from "../registro";

const COLUMNAS: Columna[] = [
  { clave: "fechaHora", nombre: "Fecha y hora" },
  { clave: "tipo", nombre: "Movimiento" },
  { clave: "producto", nombre: "Producto" },
  { clave: "lote", nombre: "Lote" },
  { clave: "cantidad", nombre: "Cantidad", numero: true },
  { clave: "stockLote", nombre: "Stock del lote", numero: true },
  { clave: "usuario", nombre: "Funcionario" },
  { clave: "motivo", nombre: "Motivo" },
];

const MOVIMIENTOS: Record<TipoMovimiento, string> = {
  entrada: "Entrada",
  uso: "Uso",
  baja: "Baja",
  ajuste: "Ajuste",
};

/** Producto o lote del que se consulta el historial. Una alerta puede abrir la pantalla con uno. */
export interface Criterio {
  parametro: "producto" | "lote" | "codigoLote";
  valor: string;
  nombre: string;
}

const SIN_FILTROS = { desde: "", hasta: "", usuario: "", tipo: "" };

const conSigno = (n: number) => `${n > 0 ? "+" : "−"}${Math.abs(n).toLocaleString("es-CL")}`;
const mostrarMotivo = (m: Movimiento) =>
  m.motivo === null ? "—" : m.tipo === "baja" ? (NOMBRE_MOTIVO[m.motivo] ?? m.motivo) : m.motivo;

/** Trae todas las páginas: la lista de funcionarios es corta. */
async function traerUsuarios() {
  const todos: UsuarioRegistrado[] = [];
  for (let pagina = 1; ; pagina++) {
    const { items, total } = await api.get<Lista<UsuarioRegistrado>>(`/usuarios?pagina=${pagina}`);
    todos.push(...items);
    if (items.length === 0 || todos.length >= total) return todos;
  }
}

/** RF-09: historial de movimientos, con el stock del lote después de cada uno. */
export function Trazabilidad() {
  const [criterio, setCriterio] = useState<Criterio | null>(useLocation().state?.criterio ?? null);
  const [texto, setTexto] = useState("");
  const [errorTexto, setErrorTexto] = useState<string>();
  const [buscando, setBuscando] = useState(false);
  const [parecidos, setParecidos] = useState<Producto[] | null>(null);
  const [usuarios, setUsuarios] = useState<UsuarioRegistrado[]>([]);
  const [filtros, setFiltros] = useState(SIN_FILTROS);
  const [vecesLimpio, setVecesLimpio] = useState(0);
  const [orden, setOrden] = useState("fechaHora");
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<Lista<Movimiento> | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [abierto, setAbierto] = useState<number | null>(null);
  const [vez, setVez] = useState(0);
  const campo = useRef<HTMLInputElement>(null);
  const busqueda = useRef(0);

  useEffect(() => campo.current?.focus(), []);

  useEffect(() => {
    // Sin la lista de funcionarios, la consulta sigue funcionando con los demás filtros
    traerUsuarios().then(setUsuarios, () => {});
  }, [vez]);

  const consulta = new URLSearchParams();
  if (criterio) consulta.set(criterio.parametro, criterio.valor);
  for (const [nombre, valor] of Object.entries(filtros)) if (valor) consulta.set(nombre, valor);
  consulta.set("orden", orden);
  consulta.set("pagina", String(pagina));
  const ruta = `/movimientos?${consulta}`;

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    api
      .get<Lista<Movimiento>>(ruta)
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

  function filtrar(cambios: Partial<typeof SIN_FILTROS>) {
    setPagina(1);
    setFiltros((f) => ({ ...f, ...cambios }));
  }

  function elegir(nuevo: Criterio | null) {
    busqueda.current++;
    setBuscando(false);
    setCriterio(nuevo);
    setPagina(1);
    setAbierto(null);
    setTexto("");
    setErrorTexto(undefined);
    setParecidos(null);
  }

  const elegirProducto = (p: Producto) =>
    elegir({
      parametro: "producto",
      valor: String(p.id),
      nombre: `${p.nombre} (${p.codigoBarras})`,
    });

  async function buscar(evento: FormEvent) {
    evento.preventDefault();
    const q = texto.trim();
    setParecidos(null);
    if (q.length < 2) {
      setErrorTexto("Escriba al menos 2 caracteres.");
      return;
    }
    const numero = ++busqueda.current;
    setErrorTexto(undefined);
    setBuscando(true);
    try {
      const conQ = new URLSearchParams({ q });
      // También los productos desactivados y los lotes agotados tienen historial
      const [activos, inactivos, delLote] = await Promise.all([
        api.get<Lista<Producto>>(`/inventario?${conQ}`),
        api.get<Lista<Producto>>(`/inventario?${conQ}&activo=false`),
        api.get<Lista<Movimiento>>(`/movimientos?${new URLSearchParams({ codigoLote: q })}`),
      ]);
      if (numero !== busqueda.current) return;
      const productos = [...activos.items, ...inactivos.items];
      const exacto = productos.find((p) => p.codigoBarras === q);
      if (exacto) elegirProducto(exacto);
      else if (delLote.total > 0)
        elegir({
          parametro: "codigoLote",
          valor: q,
          nombre: `Lote ${delLote.items[0].lote.codigoLote}`,
        });
      else if (productos.length === 1) elegirProducto(productos[0]);
      else if (productos.length > 1) setParecidos(productos);
      else {
        setErrorTexto("No existe un producto ni un lote con ese dato.");
        seleccionar(campo.current);
      }
    } catch (e) {
      if (numero === busqueda.current) setErrorTexto(mensajeDe(e));
    } finally {
      if (numero === busqueda.current) setBuscando(false);
    }
  }

  const conFiltros = Object.values(filtros).some(Boolean);

  return (
    <>
      <section className="tarjeta criterios" aria-label="Búsqueda y filtros">
        <form className="busqueda" onSubmit={buscar} noValidate>
          <Campo
            ref={campo}
            etiqueta="Producto o lote"
            placeholder="Nombre, código de barras o lote"
            autoComplete="off"
            maxLength={100}
            value={texto}
            error={errorTexto}
            onChange={(e) => {
              busqueda.current++; // descarta una búsqueda en curso
              setBuscando(false);
              setTexto(e.target.value);
              setErrorTexto(undefined);
              setParecidos(null);
            }}
          />
          <button type="submit" className="boton boton-secundario" disabled={buscando}>
            <Search size={18} aria-hidden />
            {buscando ? "Buscando…" : "Buscar"}
          </button>
        </form>
        {parecidos && (
          <section className="parecidos" aria-label="Productos encontrados">
            <p role="status">Hay varios productos parecidos. Seleccione uno.</p>
            <ul>
              {parecidos.map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => elegirProducto(p)}>
                    <span>
                      <strong>{p.nombre}</strong>
                      <small>{p.codigoBarras}</small>
                    </span>
                    <span>
                      {NOMBRE_TIPO[p.tipo]}
                      {!p.activo && " · Desactivado"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
        <div className="filtros-iguales">
          <Periodo
            key={vecesLimpio}
            etiquetas={{ desde: "Desde", hasta: "Hasta" }}
            alAplicar={filtrar}
          />
          <Seleccion
            etiqueta="Funcionario"
            valor={filtros.usuario}
            alCambiar={(usuario) => filtrar({ usuario })}
          >
            <option value="">Todos</option>
            {usuarios.map((u) => (
              <option key={u.id} value={u.id}>
                {u.nombreCompleto}
                {u.activo ? "" : " (desactivado)"}
              </option>
            ))}
          </Seleccion>
          <Seleccion
            etiqueta="Tipo de movimiento"
            valor={filtros.tipo}
            alCambiar={(tipo) => filtrar({ tipo })}
          >
            <option value="">Todos</option>
            {Object.entries(MOVIMIENTOS).map(([valor, nombre]) => (
              <option key={valor} value={valor}>
                {nombre}
              </option>
            ))}
          </Seleccion>
        </div>
      </section>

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
        <section className="tarjeta" aria-labelledby="titulo-historial" aria-busy={cargando}>
          <div className="tabla-pie">
            <div>
              <h2 id="titulo-historial">{criterio?.nombre ?? "Todos los productos"}</h2>
              <p role="status">
                {lista === null
                  ? "Cargando movimientos…"
                  : lista.total === 0
                    ? "No hay movimientos para los criterios seleccionados."
                    : `${lista.total} ${lista.total === 1 ? "movimiento" : "movimientos"}`}
              </p>
            </div>
            <div className="acciones">
              {criterio && (
                <button
                  type="button"
                  className="boton boton-secundario"
                  onClick={() => elegir(null)}
                >
                  <X size={18} aria-hidden />
                  Ver todos los productos
                </button>
              )}
              {conFiltros && (
                <button
                  type="button"
                  className="boton boton-secundario"
                  onClick={() => {
                    filtrar(SIN_FILTROS);
                    setVecesLimpio(vecesLimpio + 1);
                  }}
                >
                  Quitar filtros
                </button>
              )}
            </div>
          </div>
          {lista !== null && lista.total > 0 && (
            <div className="tabla-marco">
              <table className="tabla">
                <Encabezado
                  columnas={COLUMNAS}
                  orden={orden}
                  alOrdenar={(nuevo) => {
                    setPagina(1);
                    setOrden(nuevo);
                  }}
                />
                <tbody>
                  {lista.items.map((m) => (
                    <Fragment key={m.id}>
                      <tr>
                        <td className="sin-cortar">
                          <AbrirFila
                            abierto={abierto === m.id}
                            alCambiar={() => setAbierto(abierto === m.id ? null : m.id)}
                          >
                            {formatearFechaHora(new Date(m.fechaHora))}
                          </AbrirFila>
                        </td>
                        <td>
                          {MOVIMIENTOS[m.tipo]}
                          {m.ajusteId !== null && <small> (corregido)</small>}
                        </td>
                        <td>{m.producto.nombre}</td>
                        <td className="sin-cortar">{m.lote.codigoLote}</td>
                        <td className="numero sin-cortar">
                          {/* En un ajuste, la cantidad es la corregida: se agrega su efecto */}
                          {m.cantidad.toLocaleString("es-CL")}
                          {m.tipo === "ajuste" && m.variacionStock !== 0 && (
                            <small> ({conSigno(m.variacionStock)})</small>
                          )}
                        </td>
                        <td className="numero">{m.stockLote.toLocaleString("es-CL")}</td>
                        <td>{m.usuario.nombreCompleto}</td>
                        <td>{mostrarMotivo(m)}</td>
                      </tr>
                      {abierto === m.id && (
                        <tr className="tabla-detalle">
                          <td colSpan={COLUMNAS.length}>
                            <dl className="detalle">
                              <dt>N° de movimiento</dt>
                              <dd>{m.id}</dd>
                              <dt>Efecto en el stock</dt>
                              <dd>{m.variacionStock === 0 ? "Sin cambio" : conSigno(m.variacionStock)}</dd>
                              <dt>Vencimiento del lote</dt>
                              <dd>{mostrarFecha(m.lote.fechaVencimiento)}</dd>
                              {m.documentoRespaldo && (
                                <>
                                  <dt>N° de factura o guía</dt>
                                  <dd>{m.documentoRespaldo}</dd>
                                </>
                              )}
                              {m.comentario && (
                                <>
                                  <dt>Comentario</dt>
                                  <dd>{m.comentario}</dd>
                                </>
                              )}
                              {m.movimientoOriginalId !== null && (
                                <>
                                  <dt>Corrige el movimiento</dt>
                                  <dd>N° {m.movimientoOriginalId}</dd>
                                </>
                              )}
                              {m.ajusteId !== null && (
                                <>
                                  <dt>Corregido por el ajuste</dt>
                                  <dd>N° {m.ajusteId}</dd>
                                </>
                              )}
                            </dl>
                            {criterio?.parametro !== "lote" && (
                              <button
                                type="button"
                                className="boton boton-secundario"
                                onClick={() =>
                                  elegir({
                                    parametro: "lote",
                                    valor: String(m.lote.id),
                                    nombre: `${m.producto.nombre}, lote ${m.lote.codigoLote}`,
                                  })
                                }
                              >
                                Ver solo este lote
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

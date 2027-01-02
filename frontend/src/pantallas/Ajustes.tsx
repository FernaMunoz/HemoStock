import { Check } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useLocation, useOutletContext } from "react-router";

import { api, ErrorApi, mensajeDe } from "../api/cliente";
import type { Lista, Lote, Movimiento, Producto } from "../api/tipos";
import { BuscarProducto, type ControlBuscador } from "../componentes/BuscarProducto";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import { formatearFechaHora, type ContextoMarco } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { Paginas } from "../componentes/Tabla";
import { conSigno, mostrarCantidad, mostrarMotivo, NOMBRE_MOVIMIENTO } from "../formato";
import { TIPO_DEL_ROL } from "../menu";
import { mensajeAlGuardar, useEnfocarDespues, useIdCliente, useMensaje } from "../registro";
import { useSesion } from "../sesion/Sesion";

const MOTIVO_MINIMO = 10;
const CANTIDAD_MAXIMA = 1_000_000;
const COLUMNAS = ["Fecha y hora", "Movimiento", "Producto", "Lote", "Cantidad", "Funcionario", "Motivo", "Corrección"];

interface Ajustado {
  movimiento: Movimiento;
  unidad: Producto["unidadMedida"];
  /** Stock del lote ahora, no el que tenía después del movimiento. */
  stockActual: number;
}

/** RF-12: corrige una entrada, un uso o una baja con un ajuste, sin modificar el original. */
export function Ajustes() {
  const { sesion } = useSesion();
  const { recargarAlertas } = useOutletContext<ContextoMarco>();
  const tipoPropio = TIPO_DEL_ROL[sesion!.usuario.rol]!; // la jefatura no llega a esta pantalla
  const pedido = useLocation().state?.productoId as number | undefined;

  const [producto, setProducto] = useState<Producto | null>(null);
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<Movimiento[] | null>(null);
  const [paginado, setPaginado] = useState({ total: 0, porPagina: 20 });
  const [error, setError] = useState<string | null>(null);
  const [vez, setVez] = useState(0);
  const [mensaje, setMensaje] = useMensaje();
  const abriendo = useRef(false);
  const [ajustado, setAjustado] = useState<Ajustado | null>(null);
  const buscador = useRef<ControlBuscador>(null);
  const enfocarDespues = useEnfocarDespues(ajustado !== null);

  useEffect(() => {
    if (pedido) buscador.current?.cargar(pedido);
    else buscador.current?.enfocar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ruta = producto
    ? `/productos/${producto.id}/movimientos?pagina=${pagina}`
    : "/movimientos/recientes";
  useEffect(() => {
    let vigente = true;
    api.get<Lista<Movimiento>>(ruta).then(
      (datos) => {
        if (!vigente) return;
        setLista(datos.items);
        // Los recientes no van paginados: son siempre los últimos 20
        setPaginado({ total: datos.total ?? datos.items.length, porPagina: datos.porPagina ?? 20 });
        setError(null);
      },
      (e) => vigente && setError(mensajeDe(e)),
    );
    return () => {
      vigente = false;
    };
  }, [ruta, vez]);

  function verProducto(nuevo: Producto | null) {
    setProducto(nuevo);
    setPagina(1);
  }

  async function abrir(movimiento: Movimiento) {
    // No se desactiva el botón: perdería el foco, que vuelve a él al cerrar el diálogo
    if (abriendo.current) return;
    abriendo.current = true;
    setMensaje(null);
    try {
      const { producto: actual, lotes } = await api.get<{ producto: Producto; lotes: Lote[] }>(
        `/productos/${movimiento.producto.id}/lotes?incluirVencidos=true`,
      );
      setAjustado({
        movimiento,
        unidad: actual.unidadMedida,
        // La API solo lista los lotes con stock
        stockActual: lotes.find((l) => l.id === movimiento.lote.id)?.stock ?? 0,
      });
    } catch (e) {
      setMensaje({ tipo: "error", texto: mensajeDe(e) });
    } finally {
      abriendo.current = false;
    }
  }

  return (
    <>
      <section className="tarjeta criterios" aria-label="Búsqueda">
        {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}
        <BuscarProducto
          ref={buscador}
          tipoPropio={tipoPropio}
          accion="puede corregir sus movimientos"
          alEncontrar={verProducto}
          alCambiar={() => {
            if (producto) verProducto(null);
            setMensaje(null);
          }}
        />
      </section>

      {error ? (
        <>
          <Mensaje tipo="error">{error}</Mensaje>
          <div>
            <button type="button" className="boton boton-secundario" onClick={() => setVez(vez + 1)}>
              Reintentar
            </button>
          </div>
        </>
      ) : (
        <section className="tarjeta" aria-labelledby="titulo-movimientos">
          <div className="tabla-pie">
            <div>
              <h2 id="titulo-movimientos">
                {producto ? `Movimientos de ${producto.nombre}` : "Sus últimos registros"}
              </h2>
              <p role="status">
                {lista === null
                  ? "Cargando movimientos…"
                  : lista.length === 0
                    ? "No hay movimientos registrados."
                    : producto
                      ? "Del más reciente al más antiguo, de todos los funcionarios."
                      : "Para ver otros, busque el producto."}
              </p>
            </div>
            {producto && (
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => {
                  buscador.current?.limpiar();
                  verProducto(null);
                }}
              >
                Ver mis últimos registros
              </button>
            )}
          </div>
          {lista !== null && lista.length > 0 && (
            <div className="tabla-marco">
              <table className="tabla">
                <thead>
                  <tr>
                    {COLUMNAS.map((c) => (
                      <th key={c} scope="col" className={c === "Cantidad" ? "numero" : undefined}>
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {lista.map((m) => (
                    <tr key={m.id}>
                      <td className="sin-cortar">{formatearFechaHora(new Date(m.fechaHora))}</td>
                      <td>{NOMBRE_MOVIMIENTO[m.tipo]}</td>
                      <td>{m.producto.nombre}</td>
                      <td className="sin-cortar">{m.lote.codigoLote}</td>
                      <td className="numero sin-cortar">
                        {m.cantidad.toLocaleString("es-CL")}
                        {m.tipo === "ajuste" && m.variacionStock !== 0 && (
                          <small> ({conSigno(m.variacionStock)})</small>
                        )}
                      </td>
                      <td>{m.usuario.nombreCompleto}</td>
                      <td>{mostrarMotivo(m)}</td>
                      <td>
                        {m.tipo === "ajuste" ? (
                          <small>Corrige el N° {m.movimientoOriginalId}</small>
                        ) : m.ajusteId !== null ? (
                          <YaCorregido
                            id={m.ajusteId}
                            ajuste={lista.find((otro) => otro.id === m.ajusteId)}
                          />
                        ) : (
                          <button
                            type="button"
                            className="boton boton-secundario boton-corto"
                            aria-label={`Registrar ajuste: ${NOMBRE_MOVIMIENTO[m.tipo]} de ${m.cantidad}, ${m.producto.nombre}, lote ${m.lote.codigoLote}`}
                            onClick={() => abrir(m)}
                          >
                            Registrar ajuste
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {producto && (
            <Paginas
              pagina={pagina}
              total={paginado.total}
              porPagina={paginado.porPagina}
              alCambiar={setPagina}
            />
          )}
        </section>
      )}

      {ajustado && (
        <FormularioAjuste
          {...ajustado}
          alCancelar={() => setAjustado(null)}
          alFallar={(texto) => {
            setAjustado(null);
            setMensaje({ tipo: "error", texto });
            setVez(vez + 1); // otra persona pudo corregirlo antes
          }}
          alGuardar={(stock) => {
            setAjustado(null);
            setMensaje({
              tipo: "exito",
              texto:
                `Ajuste registrado: ${ajustado.movimiento.producto.nombre}. Stock actual del lote ` +
                `${ajustado.movimiento.lote.codigoLote}: ${mostrarCantidad(stock, ajustado.unidad)}.`,
            });
            setVez(vez + 1);
            recargarAlertas();
            enfocarDespues(() => buscador.current?.enfocar());
          }}
        />
      )}
    </>
  );
}

function YaCorregido({ id, ajuste }: { id: number; ajuste?: Movimiento }) {
  return (
    <span className="revisada">
      <Check size={16} aria-hidden />
      <span>
        Corregido{ajuste && ` a ${ajuste.cantidad.toLocaleString("es-CL")}`}{" "}
        <small>(ajuste N° {id})</small>
      </span>
    </span>
  );
}

interface PropsFormulario extends Ajustado {
  alCancelar: () => void;
  alGuardar: (stockLote: number) => void;
  /** El ajuste no se puede hacer: no basta con cambiar los datos. */
  alFallar: (mensaje: string) => void;
}

function FormularioAjuste({
  movimiento: m,
  unidad,
  stockActual,
  alCancelar,
  alGuardar,
  alFallar,
}: PropsFormulario) {
  const [cantidad, setCantidad] = useState("");
  const [motivo, setMotivo] = useState("");
  const [errores, setErrores] = useState<{ cantidad?: string; motivo?: string }>({});
  const [enResumen, setEnResumen] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const campoCantidad = useRef<HTMLInputElement>(null);
  const campoMotivo = useRef<HTMLInputElement>(null);
  const idCliente = useIdCliente();

  const esEntero = /^\d+$/.test(cantidad.trim()) && Number(cantidad) <= CANTIDAD_MAXIMA;
  const diferencia = Number(cantidad) - m.cantidad;
  const resultante = esEntero
    ? stockActual + (m.tipo === "entrada" ? diferencia : -diferencia)
    : null;

  function revisarCantidad() {
    if (!esEntero) return "Debe ser un número entero, igual o mayor que cero.";
    if (diferencia === 0) return "Es la misma cantidad que ya está registrada.";
    if (resultante! < 0)
      return `El ajuste dejaría el stock en negativo (stock actual: ${mostrarCantidad(stockActual, unidad)}).`;
  }
  const revisarMotivo = () =>
    motivo.trim().length < MOTIVO_MINIMO
      ? `Explique el motivo, con al menos ${MOTIVO_MINIMO} caracteres.`
      : undefined;

  function continuar() {
    const encontrados = { cantidad: revisarCantidad(), motivo: revisarMotivo() };
    setErrores(encontrados);
    setError(null);
    if (encontrados.cantidad) campoCantidad.current?.focus();
    else if (encontrados.motivo) campoMotivo.current?.focus();
    else setEnResumen(true);
  }

  async function guardar() {
    const cuerpo = { cantidadCorregida: Number(cantidad), motivo: motivo.trim() };
    setGuardando(true);
    try {
      const { stockLote } = await api.post<{ stockLote: number }>(`/movimientos/${m.id}/ajustes`, {
        ...cuerpo,
        idCliente: idCliente.para(cuerpo),
      });
      alGuardar(stockLote);
    } catch (e) {
      const codigo = e instanceof ErrorApi ? e.codigo : "";
      if (["MOVIMIENTO_YA_AJUSTADO", "PRODUCTO_INACTIVO", "NO_ENCONTRADO"].includes(codigo))
        return alFallar(mensajeDe(e));
      const campo = e instanceof ErrorApi ? e.campo : undefined;
      setGuardando(false);
      setEnResumen(false);
      if (campo === "cantidadCorregida") setErrores({ cantidad: mensajeDe(e) });
      else if (campo === "motivo") setErrores({ motivo: mensajeDe(e) });
      else setError(mensajeAlGuardar(e));
    }
  }

  const original = (
    <>
      <dt>Movimiento</dt>
      <dd>
        {NOMBRE_MOVIMIENTO[m.tipo]} del {formatearFechaHora(new Date(m.fechaHora))}
      </dd>
      <dt>Producto</dt>
      <dd>{m.producto.nombre}</dd>
      <dt>Lote</dt>
      <dd>{m.lote.codigoLote}</dd>
      <dt>Cantidad registrada</dt>
      <dd>{mostrarCantidad(m.cantidad, unidad)}</dd>
    </>
  );
  const stock = (
    <>
      <dt>Stock actual del lote</dt>
      <dd>{mostrarCantidad(stockActual, unidad)}</dd>
      <dt>Stock resultante del lote</dt>
      <dd>{resultante === null || resultante < 0 ? "—" : mostrarCantidad(resultante, unidad)}</dd>
    </>
  );

  if (enResumen)
    return (
      <Dialogo
        key="resumen"
        titulo="Confirmar ajuste"
        confirmar="Confirmar"
        cancelar="Volver"
        enfocar="confirmar"
        ocupado={guardando}
        alCancelar={() => setEnResumen(false)}
        alConfirmar={guardar}
      >
        <dl className="detalle">
          {original}
          <dt>Cantidad corregida</dt>
          <dd>{mostrarCantidad(Number(cantidad), unidad)}</dd>
          <dt>Motivo</dt>
          <dd>{motivo.trim()}</dd>
          {stock}
        </dl>
        <Mensaje tipo="advertencia">
          Cada movimiento se puede corregir una sola vez. El original queda en el historial.
        </Mensaje>
      </Dialogo>
    );
  return (
    <Dialogo
      key="datos"
      titulo="Registrar ajuste"
      confirmar="Continuar"
      alCancelar={alCancelar}
      alConfirmar={continuar}
    >
      {error && <Mensaje tipo="error">{error}</Mensaje>}
      <dl className="detalle">
        {original}
        {stock}
      </dl>
      <Campo
        ref={campoCantidad}
        etiqueta={`Cantidad corregida (${unidad})`}
        required
        inputMode="numeric"
        autoComplete="off"
        maxLength={9}
        placeholder="La que debió registrarse; 0 para anularlo"
        value={cantidad}
        error={errores.cantidad}
        onChange={(e) => {
          setCantidad(e.target.value);
          setErrores({ ...errores, cantidad: undefined });
        }}
        onBlur={() => cantidad.trim() && setErrores({ ...errores, cantidad: revisarCantidad() })}
      />
      <Campo
        ref={campoMotivo}
        etiqueta="Motivo"
        required
        autoComplete="off"
        maxLength={300}
        placeholder="Ejemplo: se registraron 20, pero llegaron 18"
        value={motivo}
        error={errores.motivo}
        onChange={(e) => {
          setMotivo(e.target.value);
          setErrores({ ...errores, motivo: undefined });
        }}
        onBlur={() => motivo.trim() && setErrores({ ...errores, motivo: revisarMotivo() })}
      />
    </Dialogo>
  );
}

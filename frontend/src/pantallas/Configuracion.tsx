import { Search } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useOutletContext } from "react-router";

import { api, ErrorApi, mensajeDe } from "../api/cliente";
import type { Configuracion as Valores, Lista, Producto } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import { formatearFechaHora, type ContextoMarco } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { Encabezado, Paginas, type Columna } from "../componentes/Tabla";
import { leerHora, mostrarCantidad, NOMBRE_TIPO } from "../formato";
import { mensajeAlGuardar, useEnfocarDespues, useMensaje } from "../registro";

const PLAZO_MAXIMO = 180;
const STOCK_MAXIMO = 1_000_000;

const COLUMNAS: Columna[] = [
  { clave: "nombre", nombre: "Producto" },
  { clave: "tipo", nombre: "Tipo" },
  { clave: "stockDisponible", nombre: "Stock disponible", numero: true },
  { clave: "stockMinimo", nombre: "Stock mínimo", numero: true },
];

const dias = (n: number) => `${n} ${n === 1 ? "día" : "días"}`;
const esEnteroEntre = (texto: string, minimo: number, maximo: number) =>
  /^\d+$/.test(texto.trim()) && Number(texto) >= minimo && Number(texto) <= maximo;

/** RF-11: valores con que se generan las alertas. */
export function Configuracion() {
  const { recargarAlertas } = useOutletContext<ContextoMarco>();
  const [valores, setValores] = useState<Valores | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cargar = useCallback(
    () =>
      api.get<Valores>("/configuracion").then(
        (datos) => {
          setValores(datos);
          setError(null);
        },
        (e) => setError(mensajeDe(e)),
      ),
    [],
  );
  useEffect(() => {
    cargar();
  }, [cargar]);

  if (error)
    return (
      <>
        <Mensaje tipo="error">{error}</Mensaje>
        <div>
          <button type="button" className="boton boton-secundario" onClick={cargar}>
            Reintentar
          </button>
        </div>
      </>
    );
  if (!valores) return <p role="status">Cargando configuración…</p>;
  return (
    <>
      <Vencimientos
        valores={valores}
        alGuardar={(nuevos) => {
          setValores(nuevos);
          recargarAlertas();
        }}
      />
      <StockMinimo
        pendientes={valores.productosPendientes}
        alGuardar={() => {
          cargar();
          recargarAlertas();
        }}
      />
    </>
  );
}

interface PropsVencimientos {
  valores: Valores;
  alGuardar: (nuevos: Valores) => void;
}

function Vencimientos({ valores, alGuardar }: PropsVencimientos) {
  const [plazo, setPlazo] = useState(String(valores.plazoAvisoDias));
  const [hora, setHora] = useState(valores.horaRevision);
  const [errores, setErrores] = useState<{ plazo?: string; hora?: string }>({});
  const [cambios, setCambios] = useState<Partial<Valores> | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [mensaje, setMensaje] = useMensaje();
  const campoPlazo = useRef<HTMLInputElement>(null);
  const campoHora = useRef<HTMLInputElement>(null);

  function revisar(evento: FormEvent) {
    evento.preventDefault();
    setMensaje(null);
    const horaLeida = leerHora(hora);
    const encontrados = {
      plazo: esEnteroEntre(plazo, 1, PLAZO_MAXIMO)
        ? undefined
        : `Debe ser un número entero entre 1 y ${PLAZO_MAXIMO} días.`,
      hora: horaLeida ? undefined : "Debe ser una hora entre 00:00 y 23:59, como 07:00.",
    };
    setErrores(encontrados);
    if (encontrados.plazo) return campoPlazo.current?.focus();
    if (encontrados.hora) return campoHora.current?.focus();
    setHora(horaLeida!);
    // Solo se envía lo que cambió
    const nuevos: Partial<Valores> = {};
    if (Number(plazo) !== valores.plazoAvisoDias) nuevos.plazoAvisoDias = Number(plazo);
    if (horaLeida !== valores.horaRevision) nuevos.horaRevision = horaLeida!;
    if (Object.keys(nuevos).length === 0)
      setMensaje({ tipo: "error", texto: "No hay cambios para guardar." });
    else setCambios(nuevos);
  }

  async function guardar() {
    setGuardando(true);
    try {
      const nuevos = await api.put<Valores>("/configuracion", cambios);
      setPlazo(String(nuevos.plazoAvisoDias));
      setHora(nuevos.horaRevision);
      setMensaje({ tipo: "exito", texto: "Cambios guardados. Las alertas se actualizaron." });
      alGuardar(nuevos);
    } catch (e) {
      const campo = e instanceof ErrorApi ? e.campo : undefined;
      if (campo === "plazoAvisoDias") setErrores({ plazo: mensajeDe(e) });
      else if (campo === "horaRevision") setErrores({ hora: mensajeDe(e) });
      else setMensaje({ tipo: "error", texto: mensajeAlGuardar(e) });
    } finally {
      setGuardando(false);
      setCambios(null);
    }
  }

  return (
    <>
      <form
        className="tarjeta criterios"
        aria-labelledby="titulo-vencimientos"
        onSubmit={revisar}
        noValidate
      >
        <h2 id="titulo-vencimientos">Avisos de vencimiento</h2>
        {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}
        <div className="filtros-iguales">
          <Campo
            ref={campoPlazo}
            etiqueta="Plazo de aviso (días)"
            ayuda="Con cuántos días de anticipación se avisa que un lote va a vencer. Entre 1 y 180."
            required
            inputMode="numeric"
            autoComplete="off"
            maxLength={5}
            value={plazo}
            error={errores.plazo}
            onChange={(e) => {
              setPlazo(e.target.value);
              setErrores({ ...errores, plazo: undefined });
            }}
          />
          <Campo
            ref={campoHora}
            etiqueta="Hora de la revisión diaria"
            ayuda="Hora en que el sistema revisa cada día los vencimientos, en formato de 24 horas."
            required
            placeholder="hh:mm"
            autoComplete="off"
            maxLength={5}
            value={hora}
            error={errores.hora}
            onChange={(e) => {
              setHora(e.target.value);
              setErrores({ ...errores, hora: undefined });
            }}
          />
        </div>
        <div className="tabla-pie">
          <button type="submit" className="boton boton-principal">
            Guardar
          </button>
          {valores.actualizadoEn && (
            <p>
              Último cambio: {formatearFechaHora(new Date(valores.actualizadoEn))}
              {valores.actualizadoPor && `, ${valores.actualizadoPor.nombreCompleto}`}
            </p>
          )}
        </div>
      </form>
      {cambios && (
        <Dialogo
          titulo="Confirmar cambios"
          confirmar="Confirmar"
          enfocar="confirmar"
          ocupado={guardando}
          alCancelar={() => setCambios(null)}
          alConfirmar={guardar}
        >
          <dl className="detalle">
            {cambios.plazoAvisoDias !== undefined && (
              <>
                <dt>Plazo de aviso</dt>
                <dd>
                  De {dias(valores.plazoAvisoDias)} a {dias(cambios.plazoAvisoDias)}
                </dd>
              </>
            )}
            {cambios.horaRevision !== undefined && (
              <>
                <dt>Revisión diaria</dt>
                <dd>
                  De las {valores.horaRevision} a las {cambios.horaRevision}
                </dd>
              </>
            )}
          </dl>
          <p>Las alertas de todos los productos se actualizarán con estos valores.</p>
        </Dialogo>
      )}
    </>
  );
}

interface PropsStock {
  pendientes: Valores["productosPendientes"];
  alGuardar: () => void;
}

function StockMinimo({ pendientes, alGuardar }: PropsStock) {
  const [texto, setTexto] = useState("");
  const [errorTexto, setErrorTexto] = useState<string>();
  const [q, setQ] = useState("");
  const [orden, setOrden] = useState("nombre");
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<Lista<Producto> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [vez, setVez] = useState(0);
  const abriendo = useRef(false);
  const [editado, setEditado] = useState<Producto | null>(null);
  const [mensaje, setMensaje] = useMensaje();
  const campo = useRef<HTMLInputElement>(null);
  const enfocarDespues = useEnfocarDespues(editado !== null);

  const consulta = new URLSearchParams({ ...(q && { q }), orden, pagina: String(pagina) });
  const ruta = `/inventario?${consulta}`;
  useEffect(() => {
    let vigente = true;
    api.get<Lista<Producto>>(ruta).then(
      (datos) => {
        if (!vigente) return;
        setLista(datos);
        setError(null);
      },
      (e) => vigente && setError(mensajeDe(e)),
    );
    return () => {
      vigente = false;
    };
  }, [ruta, vez]);

  function buscar(evento: FormEvent) {
    evento.preventDefault();
    const nuevo = texto.trim();
    if (nuevo.length === 1) return setErrorTexto("Escriba al menos 2 caracteres.");
    setPagina(1);
    setQ(nuevo);
  }

  /** La lista de pendientes no trae el stock ni la unidad: se consultan al abrir. */
  async function abrir(codigoBarras: string) {
    // No se desactiva el botón: perdería el foco, que vuelve a él al cerrar el diálogo
    if (abriendo.current) return;
    abriendo.current = true;
    setMensaje(null);
    try {
      setEditado(await api.get<Producto>(`/productos?${new URLSearchParams({ codigo: codigoBarras })}`));
    } catch (e) {
      setMensaje({ tipo: "error", texto: mensajeDe(e) });
    } finally {
      abriendo.current = false;
    }
  }

  return (
    <section className="tarjeta criterios" aria-labelledby="titulo-stock">
      <h2 id="titulo-stock">Stock mínimo de cada producto</h2>
      {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}
      {pendientes.length > 0 && (
        <section className="parecidos" aria-label="Productos pendientes de configurar">
          <Mensaje tipo="advertencia">
            {pendientes.length === 1
              ? "Hay 1 producto sin stock mínimo. Mientras no lo tenga, no avisará stock bajo."
              : `Hay ${pendientes.length} productos sin stock mínimo. Mientras no lo tengan, no avisarán stock bajo.`}
          </Mensaje>
          <ul>
            {pendientes.map((p) => (
              <li key={p.id}>
                <button type="button" onClick={() => abrir(p.codigoBarras)}>
                  <span>
                    <strong>{p.nombre}</strong>
                    <small>
                      {p.codigoBarras} · {NOMBRE_TIPO[p.tipo]}
                    </small>
                  </span>
                  <span className="enlace">Definir stock mínimo</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <form className="busqueda" onSubmit={buscar} noValidate>
        <Campo
          ref={campo}
          etiqueta="Buscar producto"
          placeholder="Nombre o código de barras"
          autoComplete="off"
          maxLength={100}
          value={texto}
          error={errorTexto}
          onChange={(e) => {
            setTexto(e.target.value);
            setErrorTexto(undefined);
          }}
        />
        <button type="submit" className="boton boton-secundario">
          <Search size={18} aria-hidden />
          Buscar
        </button>
      </form>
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
        <div>
          <div className="tabla-pie">
            <p role="status">
              {lista === null
                ? "Cargando productos…"
                : lista.total === 0
                  ? "No se encontraron productos."
                  : `${lista.total} ${lista.total === 1 ? "producto" : "productos"}`}
            </p>
            {q && (
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => {
                  setTexto("");
                  setErrorTexto(undefined);
                  setQ("");
                  setPagina(1);
                }}
              >
                Ver todos
              </button>
            )}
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
                  conAcciones
                />
                <tbody>
                  {lista.items.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <strong>{p.nombre}</strong> <small>{p.codigoBarras}</small>
                      </td>
                      <td>{NOMBRE_TIPO[p.tipo]}</td>
                      <td className="numero">{mostrarCantidad(p.stockDisponible, p.unidadMedida)}</td>
                      <td className="numero">
                        {p.stockMinimo === null
                          ? "Sin definir"
                          : p.stockMinimo.toLocaleString("es-CL")}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="boton boton-secundario boton-corto"
                          aria-label={`Cambiar el stock mínimo de ${p.nombre}`}
                          onClick={() => abrir(p.codigoBarras)}
                        >
                          Cambiar
                        </button>
                      </td>
                    </tr>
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
        </div>
      )}
      {editado && (
        <FormularioStock
          producto={editado}
          alCancelar={() => setEditado(null)}
          alGuardar={(stockMinimo) => {
            setEditado(null);
            setMensaje({
              tipo: "exito",
              texto: `Stock mínimo de ${editado.nombre}: ${mostrarCantidad(stockMinimo, editado.unidadMedida)}.`,
            });
            setVez(vez + 1);
            alGuardar();
            // Un producto pendiente sale de la lista, y su botón ya no puede recibir el foco
            if (editado.stockMinimo === null) enfocarDespues(() => campo.current?.focus());
          }}
        />
      )}
    </section>
  );
}

interface PropsFormulario {
  producto: Producto;
  alCancelar: () => void;
  alGuardar: (stockMinimo: number) => void;
}

function FormularioStock({ producto, alCancelar, alGuardar }: PropsFormulario) {
  const [valor, setValor] = useState(producto.stockMinimo?.toString() ?? "");
  const [errorValor, setErrorValor] = useState<string>();
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const campo = useRef<HTMLInputElement>(null);
  useEffect(() => campo.current?.select(), []);

  const valido = esEnteroEntre(valor, 0, STOCK_MAXIMO);

  async function guardar() {
    setError(null);
    if (!valido) {
      setErrorValor("Debe ser un número entero entre 0 y 1.000.000.");
      campo.current?.focus();
      return;
    }
    setGuardando(true);
    try {
      await api.put(`/productos/${producto.id}/stock-minimo`, { stockMinimo: Number(valor) });
      alGuardar(Number(valor));
    } catch (e) {
      setGuardando(false);
      if (e instanceof ErrorApi && e.campo === "stockMinimo") setErrorValor(mensajeDe(e));
      else setError(mensajeAlGuardar(e));
    }
  }

  return (
    <Dialogo
      titulo="Stock mínimo"
      confirmar="Guardar"
      ocupado={guardando}
      alCancelar={alCancelar}
      alConfirmar={guardar}
    >
      {error && <Mensaje tipo="error">{error}</Mensaje>}
      <dl className="detalle">
        <dt>Producto</dt>
        <dd>{producto.nombre}</dd>
        <dt>Stock disponible</dt>
        <dd>{mostrarCantidad(producto.stockDisponible, producto.unidadMedida)}</dd>
        <dt>Stock mínimo actual</dt>
        <dd>
          {producto.stockMinimo === null
            ? "Sin definir"
            : mostrarCantidad(producto.stockMinimo, producto.unidadMedida)}
        </dd>
      </dl>
      <Campo
        ref={campo}
        etiqueta={`Nuevo stock mínimo (${producto.unidadMedida})`}
        required
        inputMode="numeric"
        autoComplete="off"
        maxLength={9}
        value={valor}
        error={errorValor}
        onChange={(e) => {
          setValor(e.target.value);
          setErrorValor(undefined);
        }}
      />
      <p>
        {valido && producto.stockDisponible <= Number(valor)
          ? "Con este valor, el producto quedará con alerta de stock bajo."
          : "Se avisará cuando el stock disponible sea igual o menor que este valor."}
      </p>
    </Dialogo>
  );
}

import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { Link, useLocation, useNavigate, useOutletContext } from "react-router";

import { api, ErrorApi, mensajeDe } from "../api/cliente";
import type { Lote, MovimientoGuardado, Producto } from "../api/tipos";
import { BuscarProducto, type ControlBuscador } from "../componentes/BuscarProducto";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import { Estado } from "../componentes/Estado";
import type { ContextoMarco } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { mostrarCantidad, mostrarFecha, mostrarPlazo, NOMBRE_MOTIVO, NOMBRE_TIPO } from "../formato";
import { TIPO_DEL_ROL } from "../menu";
import {
  mensajeAlGuardar,
  revisarCantidad,
  seleccionar,
  useEnfocarDespues,
  useIdCliente,
  useMensaje,
} from "../registro";
import { useSesion } from "../sesion/Sesion";
import { PAUSA_MAXIMA_MS, useLectura } from "../sesion/useLectura";

type TipoSalida = "uso" | "baja";

const VACIO = { loteId: null as number | null, cantidad: "1", motivoBaja: "", comentario: "" };
type Datos = typeof VACIO;
type Errores = Partial<Record<keyof Datos, string>>;

const estaVencido = (lote: Lote) => lote.estado === "vencido";

/** RF-02: registra el uso de un producto o su baja por vencimiento o daño. */
export function Salida() {
  const { sesion } = useSesion();
  const { recargarAlertas } = useOutletContext<ContextoMarco>();
  const tipoPropio = TIPO_DEL_ROL[sesion!.usuario.rol]!; // la jefatura no llega a esta pantalla

  const [tipo, setTipo] = useState<TipoSalida>("uso");
  const [producto, setProducto] = useState<Producto | null>(null);
  const [lotes, setLotes] = useState<Lote[]>([]);
  const [datos, setDatos] = useState<Datos>(VACIO);
  const [errores, setErrores] = useState<Errores>({});
  const [mensaje, setMensaje] = useMensaje();
  const [dialogo, setDialogo] = useState<"repetido" | "resumen" | null>(null);
  const [guardando, setGuardando] = useState(false);

  const id = useId();
  const buscador = useRef<ControlBuscador>(null);
  const listaLotes = useRef<HTMLDivElement>(null);
  const campoCantidad = useRef<HTMLInputElement>(null);
  const campoMotivo = useRef<HTMLSelectElement>(null);
  const idCliente = useIdCliente();
  const enfocarDespues = useEnfocarDespues(dialogo !== null);
  const leer = useLectura();
  const ultimaTecla = useRef(0);
  const antesDeLeer = useRef<Datos>(VACIO);

  // Una alerta de producto vencido abre la baja de su lote
  const navegar = useNavigate();
  const pedida = useLocation().state?.baja as { productoId: number; loteId: number } | undefined;
  const bajaPedida = useRef(pedida);
  useEffect(() => {
    if (bajaPedida.current) {
      buscador.current?.cargar(bajaPedida.current.productoId);
      navegar(".", { replace: true, state: null }); // para no repetirla al recargar la página
    } else buscador.current?.enfocar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // En un uso solo se muestran los lotes no vencidos; en una baja, todos
  const visibles = tipo === "uso" ? lotes.filter((l) => !estaVencido(l)) : lotes;
  const vencidos = tipo === "uso" ? lotes.filter(estaVencido) : [];
  const lote = visibles.find((l) => l.id === datos.loteId);
  const sugerido = tipo === "uso" ? visibles.find((l) => l.sugerido) : undefined;
  const cantidad = revisarCantidad(datos.cantidad) ? null : Number(datos.cantidad);
  const noSugerido =
    lote !== undefined &&
    sugerido !== undefined &&
    sugerido.fechaVencimiento < lote.fechaVencimiento;

  const enfocarLote = () =>
    (
      listaLotes.current?.querySelector<HTMLInputElement>("input:checked") ??
      listaLotes.current?.querySelector("input")
    )?.focus();

  /** Lote elegido al empezar: el sugerido o, en una baja, solo si no hay otro. */
  function loteInicial(deTipo: TipoSalida, disponibles: Lote[]) {
    if (deTipo === "uso") return disponibles.find((l) => l.sugerido)?.id ?? null;
    return disponibles.length === 1 ? disponibles[0].id : null;
  }

  function limpiar() {
    buscador.current?.limpiar();
    setTipo("uso");
    setProducto(null);
    setLotes([]);
    setDatos(VACIO);
    setErrores({});
    setDialogo(null);
    idCliente.olvidar();
    enfocarDespues(() => buscador.current?.enfocar());
  }

  function usarProducto(encontrado: Producto, actuales: Lote[]) {
    setProducto(encontrado);
    setLotes(actuales);
    const vencido = actuales.find((l) => l.id === bajaPedida.current?.loteId);
    bajaPedida.current = undefined;
    if (vencido) return darDeBaja(vencido);
    setDatos({ ...VACIO, loteId: loteInicial(tipo, actuales) });
    setErrores({});
    enfocarDespues(enfocarLote);
  }

  function cambiar(cambios: Partial<Datos>) {
    setDatos((d) => ({ ...d, ...cambios }));
    setErrores((e) => {
      const quedan = { ...e };
      for (const nombre of Object.keys(cambios)) delete quedan[nombre as keyof Datos];
      // El error de la cantidad puede depender del stock del lote
      if ("loteId" in cambios) delete quedan.cantidad;
      return quedan;
    });
  }

  function cambiarTipo(nuevo: TipoSalida) {
    setTipo(nuevo);
    setErrores({});
    setMensaje(null);
    const sigueVisible = lote && (nuevo === "baja" || !estaVencido(lote));
    // Al pasar a baja no se arrastra el lote sugerido para usar: hay que elegirlo
    const elegido = nuevo === "uso" && sigueVisible ? lote.id : loteInicial(nuevo, lotes);
    setDatos((d) => ({ ...d, loteId: elegido, motivoBaja: "", comentario: "" }));
  }

  function darDeBaja(vencido: Lote) {
    setTipo("baja");
    setErrores({});
    setMensaje(null);
    setDatos({ ...VACIO, loteId: vencido.id, motivoBaja: "vencido" });
    enfocarDespues(() => seleccionar(campoCantidad.current));
  }

  /** El lector escribe donde esté el foco: se reconoce la lectura y se borra lo que escribió. */
  function alTeclear(evento: KeyboardEvent) {
    if (evento.timeStamp - ultimaTecla.current > PAUSA_MAXIMA_MS) antesDeLeer.current = datos;
    ultimaTecla.current = evento.timeStamp;
    const leido = leer(evento);
    if (!leido) return;
    evento.preventDefault();
    if (!producto) return buscador.current?.buscar(leido);
    setDatos(antesDeLeer.current);
    setMensaje(null);
    const leidoLote = lotes.find((l) => l.codigoLote === leido);
    if (leido === producto.codigoBarras) {
      if (visibles.length > 0) setDialogo("repetido");
    } else if (leidoLote && tipo === "uso" && estaVencido(leidoLote)) {
      setMensaje({
        tipo: "error",
        texto: `El lote ${leido} está vencido y no se puede usar. Regístrelo como baja.`,
      });
    } else if (leidoLote) {
      cambiar({ loteId: leidoLote.id });
      enfocarDespues(() => seleccionar(campoCantidad.current));
    } else {
      setMensaje({
        tipo: "error",
        texto: `El código ${leido} no corresponde a este producto ni a sus lotes. Termine o cancele esta salida antes de leer otro producto.`,
      });
    }
  }

  function revisarLaCantidad() {
    const motivo = revisarCantidad(datos.cantidad);
    if (motivo) return motivo;
    if (lote && Number(datos.cantidad) > lote.stock)
      return `La cantidad supera el stock del lote (${mostrarCantidad(lote.stock, producto!.unidadMedida)}).`;
  }

  function revisarTodo(evento: FormEvent) {
    evento.preventDefault();
    setMensaje(null);
    const encontrados: Errores = {};
    const motivoCantidad = revisarLaCantidad();
    if (!lote) encontrados.loteId = "Seleccione el lote.";
    if (motivoCantidad) encontrados.cantidad = motivoCantidad;
    if (tipo === "baja" && !datos.motivoBaja)
      encontrados.motivoBaja = "Seleccione el motivo de la baja.";
    setErrores(encontrados);
    if (encontrados.loteId) enfocarLote();
    else if (encontrados.cantidad) campoCantidad.current?.focus();
    else if (encontrados.motivoBaja) campoMotivo.current?.focus();
    else setDialogo("resumen");
  }

  /** El stock pudo cambiar mientras se llenaba el formulario. */
  async function recargarLotes() {
    try {
      const actual = await api.get<{ producto: Producto; lotes: Lote[] }>(
        `/productos/${producto!.id}/lotes?incluirVencidos=true`,
      );
      setProducto(actual.producto);
      setLotes(actual.lotes);
    } catch {
      // se conserva lo que ya estaba en pantalla; el rechazo ya se informó
    }
  }

  async function guardar() {
    const cuerpo = {
      tipo,
      loteId: lote!.id,
      cantidad: cantidad!,
      motivoBaja: tipo === "baja" ? datos.motivoBaja : null,
      comentario: (tipo === "baja" && datos.comentario.trim()) || null,
    };
    setGuardando(true);
    try {
      const guardado = await api.post<MovimientoGuardado>("/movimientos/salidas", {
        ...cuerpo,
        idCliente: idCliente.para(cuerpo),
      });
      const unidad = producto!.unidadMedida;
      limpiar();
      setMensaje({
        tipo: "exito",
        texto:
          `${tipo === "uso" ? "Salida registrada" : "Baja registrada"}: ${guardado.producto}. ` +
          `Stock actual del lote ${guardado.lote}: ${mostrarCantidad(guardado.stockLote, unidad)}.`,
      });
      recargarAlertas();
    } catch (e) {
      setDialogo(null);
      const campo = e instanceof ErrorApi ? e.campo : undefined;
      if (campo === "cantidad" || campo === "motivoBaja") {
        setErrores({ [campo]: mensajeDe(e) });
        enfocarDespues(() =>
          (campo === "cantidad" ? campoCantidad : campoMotivo).current?.focus(),
        );
      } else {
        setMensaje({ tipo: "error", texto: mensajeAlGuardar(e) });
      }
      if (
        e instanceof ErrorApi &&
        ["STOCK_INSUFICIENTE", "SIN_STOCK", "LOTE_VENCIDO"].includes(e.codigo)
      )
        await recargarLotes();
    } finally {
      setGuardando(false);
    }
  }

  const avisoSugerido = noSugerido && (
    <Mensaje tipo="advertencia">
      El lote {sugerido.codigoLote} vence antes. Se recomienda usarlo primero.
    </Mensaje>
  );

  const resultante = lote && cantidad && cantidad <= lote.stock ? lote.stock - cantidad : null;
  const resumen = producto && (
    <dl className="detalle">
      <dt>Tipo de salida</dt>
      <dd>{tipo === "uso" ? "Uso" : "Baja"}</dd>
      <dt>Producto</dt>
      <dd>{producto.nombre}</dd>
      <dt>Lote</dt>
      <dd>{lote?.codigoLote ?? "—"}</dd>
      <dt>Vencimiento</dt>
      <dd>{lote ? mostrarFecha(lote.fechaVencimiento) : "—"}</dd>
      <dt>Cantidad</dt>
      <dd>{cantidad ? mostrarCantidad(cantidad, producto.unidadMedida) : "—"}</dd>
      {tipo === "baja" && (
        <>
          <dt>Motivo</dt>
          <dd>{NOMBRE_MOTIVO[datos.motivoBaja] ?? "—"}</dd>
          {datos.comentario.trim() && (
            <>
              <dt>Comentario</dt>
              <dd>{datos.comentario.trim()}</dd>
            </>
          )}
        </>
      )}
      <dt>Stock resultante del lote</dt>
      <dd>{resultante === null ? "—" : mostrarCantidad(resultante, producto.unidadMedida)}</dd>
    </dl>
  );

  return (
    <div className="registro" onKeyDown={alTeclear}>
      <div className="tarjeta registro-formulario">
        {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}
        <fieldset className="opciones">
          <legend>Tipo de salida</legend>
          {(["uso", "baja"] as const).map((valor) => (
            <label key={valor} className="opcion">
              <input
                type="radio"
                name={`${id}-tipo`}
                checked={tipo === valor}
                onChange={() => cambiarTipo(valor)}
              />
              <span>{valor === "uso" ? "Uso" : "Baja (vencido, dañado u otro)"}</span>
            </label>
          ))}
        </fieldset>
        <BuscarProducto
          ref={buscador}
          tipoPropio={tipoPropio}
          accion="puede registrar su salida"
          alEncontrar={usarProducto}
          alCambiar={() => {
            setProducto(null);
            setMensaje(null);
          }}
        />

        {producto && lotes.length === 0 && (
          <Mensaje tipo="error">
            No hay stock registrado de este producto. Puede haber una diferencia con el stock
            físico: revíselo antes de continuar.
          </Mensaje>
        )}
        {producto &&
          vencidos.map((v) => (
            <div key={v.id} className="aviso-vencido">
              <Mensaje tipo={visibles.length === 0 ? "error" : "advertencia"}>
                El lote {v.codigoLote} está vencido y no se puede usar. Regístrelo como baja.
              </Mensaje>
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => darDeBaja(v)}
              >
                Dar de baja {v.codigoLote}
              </button>
            </div>
          ))}

        <form onSubmit={revisarTodo} noValidate>
          {producto && visibles.length > 0 && (
            <>
              <div
                ref={listaLotes}
                className="lotes"
                role="radiogroup"
                aria-labelledby={`${id}-lotes`}
                aria-required
                aria-invalid={Boolean(errores.loteId)}
                aria-describedby={errores.loteId ? `${id}-error-lote` : undefined}
              >
                <strong id={`${id}-lotes`}>
                  Lote<span aria-hidden> *</span>
                </strong>
                {visibles.map((l) => (
                  <label key={l.id} className="opcion">
                    <input
                      type="radio"
                      name={`${id}-lote`}
                      checked={datos.loteId === l.id}
                      onChange={() => cambiar({ loteId: l.id })}
                    />
                    <span className="lote-datos">
                      <span>
                        <strong>{l.codigoLote}</strong>
                        {l === sugerido && <span className="sugerido">Sugerido</span>}
                      </span>
                      <span>{mostrarCantidad(l.stock, producto.unidadMedida)}</span>
                      <small>
                        {mostrarFecha(l.fechaVencimiento)} ({mostrarPlazo(l.diasRestantes)})
                      </small>
                      <Estado estado={l.estado} />
                    </span>
                  </label>
                ))}
                {errores.loteId && (
                  <p className="campo-error" id={`${id}-error-lote`}>
                    {errores.loteId}
                  </p>
                )}
              </div>
              {avisoSugerido}
              <Campo
                ref={campoCantidad}
                etiqueta={`Cantidad (${producto.unidadMedida})`}
                required
                inputMode="numeric"
                autoComplete="off"
                maxLength={9}
                value={datos.cantidad}
                error={errores.cantidad}
                onChange={(e) => cambiar({ cantidad: e.target.value })}
                onBlur={() => {
                  if (datos.cantidad.trim())
                    setErrores((e) => ({ ...e, cantidad: revisarLaCantidad() }));
                }}
              />
              {tipo === "baja" && (
                <>
                  <div className="campo">
                    <label htmlFor={`${id}-motivo`}>
                      Motivo de la baja<span aria-hidden> *</span>
                    </label>
                    <select
                      id={`${id}-motivo`}
                      ref={campoMotivo}
                      value={datos.motivoBaja}
                      aria-required
                      aria-invalid={Boolean(errores.motivoBaja)}
                      aria-describedby={errores.motivoBaja ? `${id}-error-motivo` : undefined}
                      onChange={(e) => cambiar({ motivoBaja: e.target.value })}
                    >
                      <option value="">Seleccione…</option>
                      {Object.entries(NOMBRE_MOTIVO).map(([valor, nombre]) => (
                        <option key={valor} value={valor}>
                          {nombre}
                        </option>
                      ))}
                    </select>
                    {errores.motivoBaja && (
                      <p className="campo-error" id={`${id}-error-motivo`}>
                        {errores.motivoBaja}
                      </p>
                    )}
                  </div>
                  <Campo
                    etiqueta="Comentario (opcional)"
                    autoComplete="off"
                    maxLength={200}
                    placeholder="Ejemplo: caja mojada en bodega"
                    value={datos.comentario}
                    onChange={(e) => cambiar({ comentario: e.target.value })}
                  />
                </>
              )}
            </>
          )}
          <div className="acciones">
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => {
                limpiar();
                setMensaje(null);
              }}
            >
              Cancelar
            </button>
            <button
              type="submit"
              className="boton boton-principal"
              disabled={!producto || visibles.length === 0}
            >
              {tipo === "uso" ? "Confirmar salida" : "Confirmar baja"}
            </button>
          </div>
        </form>
      </div>

      <section className="tarjeta" aria-labelledby="titulo-producto" aria-live="polite">
        <h2 id="titulo-producto">{producto ? producto.nombre : "Producto"}</h2>
        {producto ? (
          <>
            <p>
              {NOMBRE_TIPO[producto.tipo]} · Stock disponible:{" "}
              <strong>{mostrarCantidad(producto.stockDisponible, producto.unidadMedida)}</strong>
            </p>
            {resumen}
          </>
        ) : (
          <p>Lea el código de barras de un {tipoPropio} para ver sus lotes.</p>
        )}
        <p className="enlace-corregir">
          ¿Se equivocó en un registro anterior? <Link to="/ajustes">Corregir movimientos</Link>
        </p>
      </section>

      {dialogo === "repetido" && (
        <Dialogo
          titulo="Leyó el mismo código dos veces"
          confirmar="Sí, sumar 1"
          cancelar="No"
          enfocar="cancelar"
          alCancelar={() => setDialogo(null)}
          alConfirmar={() => {
            cambiar({ cantidad: String((cantidad ?? 0) + 1) });
            setDialogo(null);
          }}
        >
          <p>¿Es una segunda unidad de {producto!.nombre}?</p>
        </Dialogo>
      )}

      {dialogo === "resumen" && (
        <Dialogo
          titulo={tipo === "uso" ? "Confirmar salida" : "Confirmar baja"}
          confirmar="Confirmar"
          enfocar="confirmar"
          ocupado={guardando}
          alCancelar={() => setDialogo(null)}
          alConfirmar={guardar}
        >
          {resumen}
          {avisoSugerido}
        </Dialogo>
      )}
    </div>
  );
}

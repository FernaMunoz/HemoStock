import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { useOutletContext } from "react-router";

import { api, ErrorApi, esSinConexion, mensajeDe } from "../api/cliente";
import type { Lote, MovimientoGuardado, Producto } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import type { ContextoMarco } from "../componentes/Marco";
import { Mensaje } from "../componentes/Mensaje";
import { diasHasta, leerFecha, mostrarCantidad, mostrarFecha, NOMBRE_TIPO } from "../formato";
import { TIPO_DEL_ROL } from "../menu";
import { useSesion } from "../sesion/Sesion";
import { useLectura } from "../sesion/useLectura";
import { NuevoProducto } from "./NuevoProducto";

const VACIO = { lote: "", fechaVencimiento: "", cantidad: "", documentoRespaldo: "" };
type Datos = typeof VACIO;
type NombreCampo = keyof Datos;
const CAMPOS = Object.keys(VACIO) as NombreCampo[];

const CANTIDAD_MAXIMA = 1_000_000;

function revisarCodigo(valor: string, vacio: string) {
  if (!valor.trim()) return vacio;
  if (!/^[\p{L}\p{N}_\-/. ]+$/u.test(valor) || !/[\p{L}\p{N}]/u.test(valor))
    return "Use solo letras, números, guiones, puntos y «/».";
}

/** Motivo por el que el dato no es válido, o `undefined` si lo es. */
const REVISAR: Record<NombreCampo, (valor: string) => string | undefined> = {
  lote: (v) => revisarCodigo(v, "Ingrese el lote que aparece en el envase."),
  fechaVencimiento: (v) => {
    if (!v.trim()) return "Ingrese la fecha de vencimiento.";
    const fecha = leerFecha(v);
    if (!fecha) return "La fecha no es válida. Use el formato dd/mm/aaaa.";
    if (diasHasta(fecha) <= 0) return "No se puede ingresar un producto vencido. Revise la fecha.";
  },
  cantidad: (v) => {
    if (!/^\d+$/.test(v.trim()) || Number(v) === 0)
      return "La cantidad debe ser un número entero mayor que cero.";
    if (Number(v) > CANTIDAD_MAXIMA) return "La cantidad máxima es 1.000.000.";
  },
  documentoRespaldo: (v) => revisarCodigo(v, "Ingrese el número de la factura o guía de despacho."),
};

/** RF-01: registra el ingreso de un producto con su lote y documento de respaldo. */
export function Entrada() {
  const { sesion } = useSesion();
  const { recargarAlertas } = useOutletContext<ContextoMarco>();
  const plazo = sesion!.configuracion.plazoAvisoDias;
  const tipoPropio = TIPO_DEL_ROL[sesion!.usuario.rol]!; // la jefatura no llega a esta pantalla

  const [codigo, setCodigo] = useState("");
  const [buscando, setBuscando] = useState(false);
  const [producto, setProducto] = useState<Producto | null>(null);
  const [lotes, setLotes] = useState<Lote[]>([]);
  const [datos, setDatos] = useState(VACIO);
  const [errores, setErrores] = useState<Partial<Datos>>({});
  const [errorCodigo, setErrorCodigo] = useState<string>();
  const [mensaje, setMensaje] = useState<{ tipo: "exito" | "error"; texto: string } | null>(null);
  const [dialogo, setDialogo] = useState<"nuevo" | "repetido" | "resumen" | null>(null);
  const [guardando, setGuardando] = useState(false);

  const campoCodigo = useRef<HTMLInputElement>(null);
  const campos = useRef<Partial<Record<NombreCampo, HTMLInputElement | null>>>({});
  const busqueda = useRef(0);
  const ultima = useRef<string | null>(null); // producto y lote del último registro
  const intento = useRef<{ datos: string; idCliente: string } | null>(null);
  const leer = useLectura();

  useEffect(() => campoCodigo.current?.focus(), []);

  useEffect(() => {
    if (mensaje?.tipo !== "exito") return;
    const reloj = setTimeout(() => setMensaje(null), 5000);
    return () => clearTimeout(reloj);
  }, [mensaje]);

  // Con un diálogo abierto o los campos desactivados no se puede enfocar: se hace después
  // de dibujar la pantalla ya actualizada.
  const pendiente = useRef<(() => void) | null>(null);
  const [, redibujar] = useState(0);
  const enfocarDespues = (enfocar: () => void) => {
    pendiente.current = enfocar;
    redibujar((n) => n + 1);
  };
  useEffect(() => {
    if (dialogo !== null || !pendiente.current) return;
    pendiente.current();
    pendiente.current = null;
  });

  const fecha = leerFecha(datos.fechaVencimiento);
  const cantidad = REVISAR.cantidad(datos.cantidad) ? null : Number(datos.cantidad);
  const stockLote = lotes.find((l) => l.codigoLote === datos.lote.trim())?.stock ?? 0;
  const dias = fecha ? diasHasta(fecha) : null;
  const vencePronto = dias !== null && dias > 0 && dias <= plazo;
  const esRepetida =
    producto !== null && ultima.current === `${producto.id}|${datos.lote.trim()}`;

  function limpiar() {
    busqueda.current++;
    setCodigo("");
    setBuscando(false);
    setProducto(null);
    setLotes([]);
    setDatos(VACIO);
    setErrores({});
    setErrorCodigo(undefined);
    setDialogo(null);
    intento.current = null;
    enfocarDespues(() => campoCodigo.current?.focus());
  }

  function cancelar() {
    limpiar();
    setMensaje(null);
  }

  function usarProducto(encontrado: Producto, lotesActuales: Lote[]) {
    setLotes(lotesActuales);
    setProducto(encontrado);
    enfocarDespues(() => campos.current.lote?.focus());
  }

  const rechazarTipo = () => {
    setErrorCodigo(
      tipoPropio === "insumo"
        ? "Este producto es un reactivo: solo lo puede ingresar un tecnólogo médico."
        : "Este producto es un insumo: solo lo puede ingresar un TENS.",
    );
    enfocarDespues(() => campoCodigo.current?.select());
  };

  async function buscar(evento: FormEvent) {
    evento.preventDefault();
    const buscado = codigo.trim();
    setMensaje(null);
    if (!buscado) {
      setErrorCodigo("Lea o escriba el código de barras.");
      return;
    }
    const numero = ++busqueda.current;
    setErrorCodigo(undefined);
    setBuscando(true);
    try {
      const encontrado = await api.get<Producto>(
        `/productos?codigo=${encodeURIComponent(buscado)}`,
      );
      if (numero !== busqueda.current) return;
      if (encontrado.tipo !== tipoPropio) return rechazarTipo();
      const { lotes: actuales } = await api.get<{ lotes: Lote[] }>(
        `/productos/${encontrado.id}/lotes?incluirVencidos=true`,
      );
      if (numero === busqueda.current) usarProducto(encontrado, actuales);
    } catch (e) {
      if (numero !== busqueda.current) return;
      if (e instanceof ErrorApi && e.codigo === "PRODUCTO_NO_ENCONTRADO") setDialogo("nuevo");
      else {
        setErrorCodigo(mensajeDe(e));
        campoCodigo.current?.select();
      }
    } finally {
      if (numero === busqueda.current) setBuscando(false);
    }
  }

  function cambiar(nombre: NombreCampo, valor: string) {
    setDatos((d) => ({ ...d, [nombre]: valor }));
    if (errores[nombre]) setErrores((e) => ({ ...e, [nombre]: undefined }));
  }

  function alSalir(nombre: NombreCampo) {
    const valor = datos[nombre];
    if (!valor.trim()) return; // lo vacío se marca recién al confirmar
    setErrores((e) => ({ ...e, [nombre]: REVISAR[nombre](valor) }));
    if (nombre === "fechaVencimiento") {
      const leida = leerFecha(valor);
      if (leida) setDatos((d) => ({ ...d, fechaVencimiento: mostrarFecha(leida) }));
    }
  }

  /** El lector también escribe cuando el foco está en otro campo. */
  function alTeclear(nombre: NombreCampo, evento: KeyboardEvent<HTMLInputElement>) {
    const leido = leer(evento);
    if (!leido) return;
    evento.preventDefault();
    if (leido === producto?.codigoBarras) {
      const valor = evento.currentTarget.value;
      cambiar(nombre, valor.endsWith(leido) ? valor.slice(0, -leido.length) : valor);
      setDialogo("repetido");
    } else {
      // Por ejemplo, el lote leído desde el envase: sigue con el próximo campo
      campos.current[CAMPOS[CAMPOS.indexOf(nombre) + 1]]?.focus();
    }
  }

  function revisarTodo(evento: FormEvent) {
    evento.preventDefault();
    setMensaje(null);
    const encontrados: Partial<Datos> = {};
    for (const nombre of CAMPOS) {
      const motivo = REVISAR[nombre](datos[nombre]);
      if (motivo) encontrados[nombre] = motivo;
    }
    setErrores(encontrados);
    const primero = CAMPOS.find((nombre) => encontrados[nombre]);
    if (primero) campos.current[primero]?.focus();
    else setDialogo("resumen");
  }

  async function guardar() {
    const cuerpo = {
      codigoBarras: producto!.codigoBarras,
      lote: datos.lote.trim(),
      fechaVencimiento: fecha!,
      cantidad: cantidad!,
      documentoRespaldo: datos.documentoRespaldo.trim(),
    };
    // Al reintentar el mismo registro se repite el identificador, para no duplicarlo
    const huella = JSON.stringify(cuerpo);
    if (intento.current?.datos !== huella) {
      intento.current = { datos: huella, idCliente: crypto.randomUUID() };
    }
    setGuardando(true);
    try {
      const guardado = await api.post<MovimientoGuardado>("/movimientos/entradas", {
        ...cuerpo,
        idCliente: intento.current.idCliente,
      });
      const unidad = producto!.unidadMedida;
      ultima.current = `${producto!.id}|${cuerpo.lote}`;
      limpiar();
      setMensaje({
        tipo: "exito",
        texto:
          `Entrada registrada: ${guardado.producto}. ` +
          `Stock actual del lote ${guardado.lote}: ${mostrarCantidad(guardado.stockLote, unidad)}.`,
      });
      recargarAlertas();
    } catch (e) {
      setDialogo(null);
      const campo = e instanceof ErrorApi ? (e.campo as NombreCampo) : undefined;
      if (campo && CAMPOS.includes(campo)) {
        setErrores({ [campo]: mensajeDe(e) });
        enfocarDespues(() => campos.current[campo]?.focus());
      } else {
        setMensaje({
          tipo: "error",
          texto: esSinConexion(e)
            ? "El registro no se completó. Verifique la conexión y confirme nuevamente: no se duplicará."
            : mensajeDe(e),
        });
      }
    } finally {
      setGuardando(false);
    }
  }

  const propiedades = (nombre: NombreCampo) => ({
    ref: (elemento: HTMLInputElement | null) => {
      campos.current[nombre] = elemento;
    },
    required: true,
    autoComplete: "off",
    value: datos[nombre],
    error: errores[nombre],
    onChange: (e: { target: HTMLInputElement }) => cambiar(nombre, e.target.value),
    onBlur: () => alSalir(nombre),
    onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => alTeclear(nombre, e),
  });

  const avisoVencimiento = vencePronto && (
    <Mensaje tipo="advertencia">
      La fecha de vencimiento está dentro del plazo de aviso ({plazo} días).
    </Mensaje>
  );

  const resumen = producto && (
    <dl className="detalle">
      <dt>Producto</dt>
      <dd>{producto.nombre}</dd>
      <dt>Lote</dt>
      <dd>{datos.lote.trim() || "—"}</dd>
      <dt>Vencimiento</dt>
      <dd>{fecha ? mostrarFecha(fecha) : "—"}</dd>
      <dt>Cantidad</dt>
      <dd>{cantidad ? mostrarCantidad(cantidad, producto.unidadMedida) : "—"}</dd>
      <dt>N° de factura o guía</dt>
      <dd>{datos.documentoRespaldo.trim() || "—"}</dd>
      <dt>Stock resultante del lote</dt>
      <dd>
        {cantidad && datos.lote.trim()
          ? mostrarCantidad(stockLote + cantidad, producto.unidadMedida)
          : "—"}
      </dd>
    </dl>
  );

  return (
    <div className="registro">
      <div className="tarjeta registro-formulario">
        {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}
        <form className="busqueda" onSubmit={buscar} noValidate>
          <Campo
            ref={campoCodigo}
            etiqueta="Código de barras"
            required
            autoComplete="off"
            maxLength={50}
            placeholder="Lea el código o escríbalo"
            ayuda="Si el lector no funciona, escriba el número que está bajo las barras y presione Enter."
            value={codigo}
            error={errorCodigo}
            onChange={(e) => {
              busqueda.current++; // descarta una búsqueda en curso
              setBuscando(false);
              setCodigo(e.target.value);
              setErrorCodigo(undefined);
              setProducto(null);
            }}
          />
          <button type="submit" className="boton boton-secundario" disabled={buscando}>
            <Search size={18} aria-hidden />
            {buscando ? "Buscando…" : "Buscar"}
          </button>
        </form>

        <form onSubmit={revisarTodo} noValidate>
          <fieldset disabled={!producto}>
            <legend className="solo-lectores">Datos de la entrada</legend>
            <Campo
              etiqueta="Lote"
              maxLength={50}
              placeholder="Ejemplo: L2026-0417"
              ayuda="Está impreso en el envase, normalmente junto a la palabra LOT o LOTE."
              {...propiedades("lote")}
            />
            <Campo
              etiqueta="Fecha de vencimiento"
              maxLength={10}
              placeholder="dd/mm/aaaa"
              ayuda="Está en el envase, junto a VENC, EXP o un reloj de arena."
              {...propiedades("fechaVencimiento")}
            />
            {avisoVencimiento}
            <Campo
              etiqueta={producto ? `Cantidad (${producto.unidadMedida})` : "Cantidad"}
              inputMode="numeric"
              maxLength={9}
              placeholder="Ejemplo: 20"
              {...propiedades("cantidad")}
            />
            <Campo
              etiqueta="N° de factura o guía de despacho"
              maxLength={100}
              placeholder="Ejemplo: FAC-55821"
              ayuda="Es el número del documento que acompaña el despacho."
              {...propiedades("documentoRespaldo")}
            />
          </fieldset>
          <div className="acciones">
            <button type="button" className="boton boton-secundario" onClick={cancelar}>
              Cancelar
            </button>
            <button type="submit" className="boton boton-principal" disabled={!producto}>
              Confirmar entrada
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
          <p>Lea el código de barras de un {tipoPropio} para ver su stock.</p>
        )}
      </section>

      {dialogo === "nuevo" && (
        <NuevoProducto
          codigo={codigo.trim()}
          tipo={tipoPropio}
          alCancelar={limpiar} // también cancela la entrada en curso (RF-06)
          alRegistrar={(registrado, nuevo) => {
            setDialogo(null);
            if (registrado.tipo !== tipoPropio) return rechazarTipo();
            usarProducto(registrado, []);
            setMensaje({
              tipo: "exito",
              texto: nuevo
                ? "Producto registrado. Continúe con la entrada."
                : "El producto ya estaba registrado. Continúe con la entrada.",
            });
          }}
        />
      )}

      {dialogo === "repetido" && (
        <Dialogo
          titulo="Leyó el mismo código dos veces"
          confirmar="Sí, sumar 1"
          cancelar="No"
          enfocar="cancelar"
          alCancelar={() => setDialogo(null)}
          alConfirmar={() => {
            cambiar("cantidad", String((cantidad ?? 1) + 1));
            setDialogo(null);
          }}
        >
          <p>¿Es una unidad adicional de {producto!.nombre}?</p>
        </Dialogo>
      )}

      {dialogo === "resumen" && (
        <Dialogo
          titulo={esRepetida ? "¿Es un ingreso adicional?" : "Confirmar entrada"}
          confirmar={esRepetida ? "Sí, registrar otro" : "Confirmar"}
          enfocar={esRepetida ? "cancelar" : "confirmar"}
          ocupado={guardando}
          alCancelar={() => setDialogo(null)}
          alConfirmar={guardar}
        >
          {esRepetida && (
            <Mensaje tipo="advertencia">
              Acaba de registrar este mismo producto y lote. Confirme solo si es un ingreso adicional.
            </Mensaje>
          )}
          {resumen}
          {avisoVencimiento}
        </Dialogo>
      )}
    </div>
  );
}

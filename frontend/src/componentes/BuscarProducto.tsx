import { Search } from "lucide-react";
import { forwardRef, useImperativeHandle, useRef, useState } from "react";

import { api, ErrorApi, mensajeDe } from "../api/cliente";
import type { Lista, Lote, Producto, TipoProducto } from "../api/tipos";
import { mostrarCantidad } from "../formato";
import { seleccionar } from "../registro";
import { useLectura } from "../sesion/useLectura";
import { Campo } from "./Campo";

export interface ControlBuscador {
  enfocar: () => void;
  limpiar: () => void;
  buscar: (codigo: string) => void;
  rechazarTipo: (tipo: TipoProducto) => void;
  /** Carga un producto ya conocido, por ejemplo desde una alerta. */
  cargar: (productoId: number) => void;
}

interface Props {
  /** Tipo que gestiona el rol: los productos del otro tipo no se pueden elegir. */
  tipoPropio: TipoProducto;
  /** Completa «solo … un TENS». */
  accion: string;
  alEncontrar: (producto: Producto, lotes: Lote[]) => void;
  /** Cambió el código o empezó otra búsqueda: el producto anterior ya no vale. */
  alCambiar: () => void;
  /** Permite registrar un código que no existe. Sin esto, solo se informa. */
  alNoExistir?: (codigo: string) => void;
}

/** Busca por código de barras, leído o escrito, y también por nombre si no se puede leer. */
export const BuscarProducto = forwardRef<ControlBuscador, Props>(
  ({ tipoPropio, accion, alEncontrar, alCambiar, alNoExistir }, ref) => {
    const [texto, setTexto] = useState("");
    const [error, setError] = useState<string>();
    const [buscando, setBuscando] = useState(false);
    const [parecidos, setParecidos] = useState<Lista<Producto> | null>(null);
    const campo = useRef<HTMLInputElement>(null);
    const busqueda = useRef(0);
    const leer = useLectura();

    function rechazarTipo(tipo: TipoProducto) {
      const rol = tipo === "reactivo" ? "un tecnólogo médico" : "un TENS";
      setError(`Este producto es un ${tipo}: solo ${accion} ${rol}.`);
      seleccionar(campo.current);
    }

    /** Ejecuta una búsqueda. Si después empieza otra, su resultado se descarta. */
    async function ejecutar(tarea: (vigente: () => boolean) => Promise<void>) {
      const numero = ++busqueda.current;
      const vigente = () => numero === busqueda.current;
      setError(undefined);
      setParecidos(null);
      setBuscando(true);
      alCambiar();
      try {
        await tarea(vigente);
      } catch (e) {
        if (!vigente()) return;
        setError(mensajeDe(e));
        seleccionar(campo.current);
      } finally {
        if (vigente()) setBuscando(false);
      }
    }

    async function usar(id: number, vigente: () => boolean) {
      const { producto, lotes } = await api.get<{ producto: Producto; lotes: Lote[] }>(
        `/productos/${id}/lotes?incluirVencidos=true`,
      );
      if (!vigente()) return;
      setTexto(producto.codigoBarras);
      alEncontrar(producto, lotes);
    }

    function elegir(producto: Producto) {
      setTexto(producto.codigoBarras);
      ejecutar((vigente) => usar(producto.id, vigente));
    }

    function buscar(valor: string, leido: boolean) {
      const codigo = valor.trim();
      if (!codigo) {
        setError("Lea o escriba el código de barras, o busque por nombre.");
        return;
      }
      setTexto(codigo);
      ejecutar(async (vigente) => {
        try {
          const producto = await api.get<Producto>(
            `/productos?codigo=${encodeURIComponent(codigo)}`,
          );
          if (!vigente()) return;
          if (producto.tipo !== tipoPropio) return rechazarTipo(producto.tipo);
          await usar(producto.id, vigente);
        } catch (e) {
          if (!(e instanceof ErrorApi) || e.codigo !== "PRODUCTO_NO_ENCONTRADO") throw e;
          // Lo que escribe una persona puede ser un nombre; lo que lee el lector, no
          if (!leido && codigo.length >= 2) {
            const parametros = new URLSearchParams({ q: codigo, tipo: tipoPropio });
            const lista = await api.get<Lista<Producto>>(`/inventario?${parametros}`);
            if (!vigente()) return;
            if (lista.total > 0) return setParecidos(lista);
          }
          if (!vigente()) return;
          if (!alNoExistir) throw e;
          alNoExistir(codigo);
        }
      });
    }

    useImperativeHandle(ref, () => ({
      enfocar: () => campo.current?.focus(),
      limpiar: () => {
        busqueda.current++;
        setTexto("");
        setError(undefined);
        setBuscando(false);
        setParecidos(null);
      },
      buscar: (codigo) => buscar(codigo, true),
      rechazarTipo,
      cargar: (id) => ejecutar((vigente) => usar(id, vigente)),
    }));

    return (
      <>
        <form
          className="busqueda"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            buscar(texto, false);
          }}
        >
          <Campo
            ref={campo}
            etiqueta="Código de barras"
            required
            autoComplete="off"
            maxLength={100}
            placeholder="Lea el código o escriba el nombre"
            ayuda="Si el lector no funciona, escriba el número que está bajo las barras, o el nombre del producto, y presione Enter."
            value={texto}
            error={error}
            onChange={(e) => {
              busqueda.current++; // descarta una búsqueda en curso
              setBuscando(false);
              setTexto(e.target.value);
              setError(undefined);
              setParecidos(null);
              alCambiar();
            }}
            onKeyDown={(e) => {
              e.stopPropagation();
              const leido = leer(e);
              if (!leido) return;
              e.preventDefault();
              buscar(leido, true);
            }}
          />
          <button type="submit" className="boton boton-secundario" disabled={buscando}>
            <Search size={18} aria-hidden />
            {buscando ? "Buscando…" : "Buscar"}
          </button>
        </form>
        {parecidos && (
          <section className="parecidos" aria-label="Productos encontrados">
            <p role="status">
              {parecidos.total === 1
                ? "Se encontró 1 producto. Selecciónelo para continuar."
                : `Se encontraron ${parecidos.total} productos. Seleccione uno.`}
              {parecidos.total > parecidos.items.length &&
                ` Se muestran ${parecidos.items.length}: escriba más letras para acotar.`}
            </p>
            <ul>
              {parecidos.items.map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => elegir(p)}>
                    <span>
                      <strong>{p.nombre}</strong>
                      <small>{p.codigoBarras}</small>
                    </span>
                    <span>{mostrarCantidad(p.stockDisponible, p.unidadMedida)}</span>
                  </button>
                </li>
              ))}
            </ul>
            {alNoExistir && (
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => alNoExistir(texto.trim())}
              >
                Ninguno: registrar el código «{texto.trim()}»
              </button>
            )}
          </section>
        )}
      </>
    );
  },
);

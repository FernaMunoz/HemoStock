import { useEffect, useRef, useState } from "react";

import { api, ErrorApi, mensajeDe } from "../api/cliente";
import type { Producto, TipoProducto, UnidadMedida } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import { Mensaje } from "../componentes/Mensaje";
import { Seleccion } from "../componentes/Tabla";
import { OpcionesUnidad } from "./Catalogo";

interface Props {
  codigo: string;
  /** Lo asigna el sistema según el rol; aquí solo se informa. */
  tipo: TipoProducto;
  /** `nuevo` es falso si otra persona lo registró mientras tanto. */
  alRegistrar: (producto: Producto, nuevo: boolean) => void;
  alCancelar: () => void;
}

/** RF-06: registra en el catálogo un producto que llega por primera vez. */
export function NuevoProducto({ codigo, tipo, alRegistrar, alCancelar }: Props) {
  const [nombre, setNombre] = useState("");
  const [unidad, setUnidad] = useState<UnidadMedida | "">("");
  const [errores, setErrores] = useState<{ nombre?: string; unidadMedida?: string }>({});
  const [error, setError] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const campoNombre = useRef<HTMLInputElement>(null);

  useEffect(() => campoNombre.current?.focus(), []);

  async function registrar() {
    const faltan = {
      nombre: nombre.trim() ? undefined : "Ingrese el nombre del producto.",
      unidadMedida: unidad ? undefined : "Seleccione la unidad de medida.",
    };
    setErrores(faltan);
    setError(null);
    if (faltan.nombre || faltan.unidadMedida) return;
    setOcupado(true);
    try {
      const producto = await api.post<Producto>("/productos", {
        codigoBarras: codigo,
        nombre: nombre.trim(),
        unidadMedida: unidad,
      });
      alRegistrar(producto, true);
    } catch (e) {
      if (e instanceof ErrorApi && e.codigo === "CODIGO_DUPLICADO" && e.detalle?.producto) {
        alRegistrar(e.detalle.producto as Producto, false);
        return;
      }
      setOcupado(false);
      if (e instanceof ErrorApi && (e.campo === "nombre" || e.campo === "unidadMedida")) {
        setErrores({ [e.campo]: e.message });
      } else {
        setError(mensajeDe(e));
      }
    }
  }

  return (
    <Dialogo
      titulo="Registrar producto nuevo"
      confirmar="Registrar producto"
      ocupado={ocupado}
      alConfirmar={registrar}
      alCancelar={alCancelar}
    >
      <p>
        El código <strong>{codigo}</strong> no está en el catálogo. Regístrelo para continuar con la
        entrada.
      </p>
      <Mensaje tipo="advertencia">
        Se registrará como <strong>{tipo}</strong>.{" "}
        {tipo === "insumo"
          ? "Si es un reactivo, cancele: debe ingresarlo un tecnólogo médico."
          : "Si es un insumo, cancele: debe ingresarlo un TENS."}
      </Mensaje>
      {error && <Mensaje tipo="error">{error}</Mensaje>}
      <Campo
        ref={campoNombre}
        etiqueta="Nombre del producto"
        required
        maxLength={120}
        value={nombre}
        error={errores.nombre}
        onChange={(e) => setNombre(e.target.value)}
      />
      <Seleccion
        etiqueta="Unidad de medida"
        required
        valor={unidad}
        error={errores.unidadMedida}
        alCambiar={(valor) => setUnidad(valor as UnidadMedida)}
      >
        <option value="" disabled>
          Seleccione…
        </option>
        <OpcionesUnidad />
      </Seleccion>
    </Dialogo>
  );
}

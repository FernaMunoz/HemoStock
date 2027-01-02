import { useEffect, useRef, useState } from "react";

import { api, ErrorApi } from "../api/cliente";
import { UNIDADES } from "../api/tipos";
import type { Producto, UnidadMedida } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import { Mensaje } from "../componentes/Mensaje";
import { Seleccion } from "../componentes/Tabla";
import { mensajeAlGuardar } from "../registro";

interface Props {
  producto: Producto;
  alCancelar: () => void;
  alGuardar: (mensaje: string) => void;
}

/** RF-06: cambia el nombre o la unidad de medida de un producto del catálogo. */
export function EditarProducto({ producto, alCancelar, alGuardar }: Props) {
  const [nombre, setNombre] = useState(producto.nombre);
  const [unidad, setUnidad] = useState(producto.unidadMedida);
  const [errorNombre, setErrorNombre] = useState<string>();
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const campo = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (errorNombre && !guardando) campo.current?.focus();
  }, [errorNombre, guardando]);

  async function guardar() {
    const nuevo = nombre.trim();
    setError(null);
    setErrorNombre(nuevo ? undefined : "Ingrese el nombre del producto.");
    if (!nuevo) return;
    // Solo se envía lo que cambió
    const cambios = {
      ...(nuevo !== producto.nombre && { nombre: nuevo }),
      ...(unidad !== producto.unidadMedida && { unidadMedida: unidad }),
    };
    if (Object.keys(cambios).length === 0) return setError("No hay cambios para guardar.");
    setGuardando(true);
    try {
      await api.put(`/productos/${producto.id}`, cambios);
      alGuardar(`Cambios guardados: ${nuevo}.`);
    } catch (e) {
      setGuardando(false);
      if (e instanceof ErrorApi && e.campo === "nombre") setErrorNombre(e.message);
      else setError(mensajeAlGuardar(e));
    }
  }

  return (
    <Dialogo
      titulo="Editar producto"
      confirmar="Guardar"
      ocupado={guardando}
      alCancelar={alCancelar}
      alConfirmar={guardar}
    >
      {error && <Mensaje tipo="error">{error}</Mensaje>}
      <dl className="detalle">
        <dt>Código de barras</dt>
        <dd>{producto.codigoBarras}</dd>
      </dl>
      <Campo
        ref={campo}
        etiqueta="Nombre del producto"
        required
        autoComplete="off"
        maxLength={120}
        value={nombre}
        error={errorNombre}
        onChange={(e) => {
          setNombre(e.target.value);
          setErrorNombre(undefined);
        }}
      />
      <Seleccion
        etiqueta="Unidad de medida"
        required
        valor={unidad}
        alCambiar={(valor) => setUnidad(valor as UnidadMedida)}
      >
        <OpcionesUnidad />
      </Seleccion>
      {unidad !== producto.unidadMedida && (
        <Mensaje tipo="advertencia">
          Las cantidades ya registradas no se convierten: solo cambia el nombre de la unidad.
        </Mensaje>
      )}
    </Dialogo>
  );
}

export const OpcionesUnidad = () => (
  <>
    {UNIDADES.map((u) => (
      <option key={u} value={u}>
        {u[0].toUpperCase() + u.slice(1)}
      </option>
    ))}
  </>
);

/** RF-06: desactiva un producto que ya no se usa, o lo reactiva. No se elimina. */
export function CambiarEstadoProducto({ producto, alCancelar, alGuardar }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const { activo } = producto;

  async function guardar() {
    setError(null);
    setGuardando(true);
    try {
      await api.put(`/productos/${producto.id}`, { activo: !activo });
      alGuardar(
        activo
          ? `${producto.nombre} quedó desactivado. Su historial se conserva.`
          : `${producto.nombre} está activo nuevamente.`,
      );
    } catch (e) {
      setGuardando(false);
      setError(mensajeAlGuardar(e));
    }
  }

  return (
    <Dialogo
      titulo={activo ? "Desactivar producto" : "Reactivar producto"}
      confirmar={activo ? "Desactivar" : "Reactivar"}
      enfocar="cancelar"
      ocupado={guardando}
      alCancelar={alCancelar}
      alConfirmar={guardar}
    >
      {error && <Mensaje tipo="error">{error}</Mensaje>}
      <p>
        <strong>{producto.nombre}</strong>{" "}
        {activo
          ? "no aparecerá en las entradas, las salidas ni el inventario. Sus movimientos se conservan, y puede reactivarlo después."
          : "volverá a aparecer en las entradas, las salidas y el inventario."}
      </p>
    </Dialogo>
  );
}

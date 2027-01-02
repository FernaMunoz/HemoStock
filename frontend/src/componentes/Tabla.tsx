// Piezas comunes de las pantallas de consulta

import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, ChevronRight } from "lucide-react";
import { useId } from "react";
import type { ReactNode } from "react";

export interface Columna {
  clave: string;
  nombre: string;
  numero?: boolean;
}

interface PropsEncabezado {
  columnas: readonly Columna[];
  /** Columna por la que se ordena; con «-» delante, descendente. */
  orden: string;
  alOrdenar: (orden: string) => void;
  /** Agrega una última columna para los botones de cada fila. */
  conAcciones?: boolean;
}

export function Encabezado({ columnas, orden, alOrdenar, conAcciones }: PropsEncabezado) {
  const descendente = orden.startsWith("-");
  return (
    <thead>
      <tr>
        {columnas.map(({ clave, nombre, numero }) => {
          const activa = orden.replace("-", "") === clave;
          const Icono = !activa ? ArrowUpDown : descendente ? ArrowDown : ArrowUp;
          return (
            <th
              key={clave}
              scope="col"
              className={numero ? "numero" : undefined}
              aria-sort={activa ? (descendente ? "descending" : "ascending") : undefined}
            >
              <button
                type="button"
                onClick={() => alOrdenar(activa && !descendente ? `-${clave}` : clave)}
              >
                {nombre}
                <Icono size={14} aria-hidden />
              </button>
            </th>
          );
        })}
        {conAcciones && <th scope="col">Acciones</th>}
      </tr>
    </thead>
  );
}

interface PropsAbrir {
  abierto: boolean;
  alCambiar: () => void;
  children: ReactNode;
}

/** Botón de la primera columna, que muestra u oculta el detalle de la fila. */
export function AbrirFila({ abierto, alCambiar, children }: PropsAbrir) {
  const Icono = abierto ? ChevronDown : ChevronRight;
  return (
    <button type="button" className="tabla-abrir" aria-expanded={abierto} onClick={alCambiar}>
      <Icono size={18} aria-hidden />
      <span>{children}</span>
    </button>
  );
}

interface PropsPaginas {
  pagina: number;
  total: number;
  porPagina: number;
  alCambiar: (pagina: number) => void;
}

export function Paginas({ pagina, total, porPagina, alCambiar }: PropsPaginas) {
  const paginas = Math.ceil(total / porPagina);
  if (paginas <= 1) return null;
  return (
    <nav className="tabla-pie" aria-label="Páginas">
      <button
        type="button"
        className="boton boton-secundario"
        disabled={pagina <= 1}
        onClick={() => alCambiar(pagina - 1)}
      >
        Anterior
      </button>
      <span>
        Página {pagina} de {paginas}
      </span>
      <button
        type="button"
        className="boton boton-secundario"
        disabled={pagina >= paginas}
        onClick={() => alCambiar(pagina + 1)}
      >
        Siguiente
      </button>
    </nav>
  );
}

interface PropsSeleccion {
  etiqueta: string;
  valor: string;
  alCambiar: (valor: string) => void;
  required?: boolean;
  error?: string;
  children: ReactNode;
}

/** Lista desplegable con etiqueta, para filtros y formularios. */
export function Seleccion({
  etiqueta,
  valor,
  alCambiar,
  required,
  error,
  children,
}: PropsSeleccion) {
  const id = useId();
  return (
    <div className="campo">
      <label htmlFor={id}>
        {etiqueta}
        {required && <span aria-hidden> *</span>}
      </label>
      <select
        id={id}
        value={valor}
        aria-required={required}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(e) => alCambiar(e.target.value)}
      >
        {children}
      </select>
      {error && (
        <p className="campo-error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  );
}

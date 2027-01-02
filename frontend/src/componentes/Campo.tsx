import { forwardRef, useId } from "react";
import type { InputHTMLAttributes, ReactNode } from "react";

export interface PropsCampo extends InputHTMLAttributes<HTMLInputElement> {
  etiqueta: string;
  error?: string;
  /** Explicación breve, en un ícono «?» junto a la etiqueta. */
  ayuda?: string;
  /** Botón dentro del campo, a la derecha. */
  accion?: ReactNode;
}

/** Campo con etiqueta y, si el dato es inválido, el motivo debajo. */
export const Campo = forwardRef<HTMLInputElement, PropsCampo>(
  ({ etiqueta, error, ayuda, accion, required, ...resto }, ref) => {
    const id = useId();
    return (
      <div className="campo">
        <div className="campo-titulo">
          <label htmlFor={id}>
            {etiqueta}
            {required && <span aria-hidden> *</span>}
          </label>
          {ayuda && (
            <span className="ayuda">
              <button type="button" aria-label={`Ayuda sobre ${etiqueta}`} aria-describedby={`${id}-ayuda`}>
                ?
              </button>
              <span role="tooltip" id={`${id}-ayuda`}>
                {ayuda}
              </span>
            </span>
          )}
        </div>
        <div className={accion ? "campo-con-boton" : undefined}>
          <input
            {...resto}
            id={id}
            ref={ref}
            aria-required={required}
            aria-invalid={Boolean(error)}
            aria-describedby={error ? `${id}-error` : undefined}
          />
          {accion}
        </div>
        {error && (
          <p className="campo-error" id={`${id}-error`}>
            {error}
          </p>
        )}
      </div>
    );
  },
);

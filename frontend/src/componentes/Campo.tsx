import { forwardRef, useId } from "react";
import type { InputHTMLAttributes } from "react";

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  etiqueta: string;
  error?: string;
  /** Explicación breve, en un ícono «?» junto a la etiqueta. */
  ayuda?: string;
}

/** Campo con etiqueta y, si el dato es inválido, el motivo debajo. */
export const Campo = forwardRef<HTMLInputElement, Props>(
  ({ etiqueta, error, ayuda, required, ...resto }, ref) => {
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
        <input
          {...resto}
          id={id}
          ref={ref}
          aria-required={required}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : undefined}
        />
        {error && (
          <p className="campo-error" id={`${id}-error`}>
            {error}
          </p>
        )}
      </div>
    );
  },
);

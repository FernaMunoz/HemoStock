import { CalendarDays } from "lucide-react";
import { forwardRef, useEffect, useRef } from "react";

import { leerFecha, mostrarFecha } from "../formato";
import { Campo, type PropsCampo } from "./Campo";

interface Props extends Omit<PropsCampo, "accion" | "value"> {
  value: string;
  /** Recibe la fecha del calendario como `dd/mm/aaaa`, o vacía si se borró. */
  alElegir: (fecha: string) => void;
  /** Primera fecha que se puede elegir, como `aaaa-mm-dd`. */
  desde?: string;
}

/**
 * Fecha que se puede escribir o elegir en el calendario del navegador. El calendario se abre con
 * el botón o con Alt + flecha abajo; el botón no recibe Tab, para no frenar a quien escribe.
 */
export const CampoFecha = forwardRef<HTMLInputElement, Props>(function CampoFecha(
  { alElegir, desde, onKeyDown, ...resto },
  ref,
) {
  const calendario = useRef<HTMLInputElement>(null);

  const elegir = useRef(alElegir);
  useEffect(() => {
    elegir.current = alElegir;
  });
  useEffect(() => {
    // El `onChange` de React también avisa con cada flecha del teclado. Si en ese momento la
    // pantalla cambia, el navegador cierra el calendario: se espera al `change`, que es el final
    const campo = calendario.current!;
    const alTerminar = () => elegir.current(campo.value && mostrarFecha(campo.value));
    campo.addEventListener("change", alTerminar);
    return () => campo.removeEventListener("change", alTerminar);
  }, []);

  function abrir() {
    const campo = calendario.current!;
    campo.value = leerFecha(resto.value) ?? "";
    // Al cerrarse, el foco queda en el campo de texto
    campo.closest(".campo")?.querySelector("input")?.focus();
    campo.showPicker();
  }

  return (
    <Campo
      {...resto}
      ref={ref}
      placeholder="dd/mm/aaaa"
      maxLength={10}
      autoComplete="off"
      onKeyDown={(e) => {
        if (e.altKey && e.key === "ArrowDown") {
          e.preventDefault();
          abrir();
        } else onKeyDown?.(e);
      }}
      accion={
        <>
          <button
            type="button"
            tabIndex={-1}
            title="Elegir en el calendario"
            aria-label={`Calendario: ${resto.etiqueta}`}
            onClick={abrir}
          >
            <CalendarDays size={18} aria-hidden />
          </button>
          {/* Invisible: solo aporta el calendario. La fecha se muestra en el campo de texto */}
          <input
            ref={calendario}
            type="date"
            className="campo-calendario"
            tabIndex={-1}
            aria-hidden
            min={desde}
          />
        </>
      }
    />
  );
});

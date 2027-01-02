import { useRef } from "react";
import type { KeyboardEvent } from "react";

export const PAUSA_MAXIMA_MS = 50;
const LARGO_MINIMO = 4;

/**
 * Reconoce la lectura de una tarjeta o de un código de barras. El lector escribe como un teclado y termina con
 * Enter, pero mucho más rápido que una persona. Devuelve el código leído, o `null`.
 */
export function useLectura() {
  const rafaga = useRef({ texto: "", ultima: 0 });

  return (evento: KeyboardEvent): string | null => {
    const seguida = evento.timeStamp - rafaga.current.ultima <= PAUSA_MAXIMA_MS;
    if (evento.key === "Enter") {
      const { texto } = rafaga.current;
      rafaga.current = { texto: "", ultima: 0 };
      return seguida && texto.length >= LARGO_MINIMO ? texto : null;
    }
    if (evento.key.length === 1) {
      rafaga.current = {
        texto: seguida ? rafaga.current.texto + evento.key : evento.key,
        ultima: evento.timeStamp,
      };
    }
    return null;
  };
}

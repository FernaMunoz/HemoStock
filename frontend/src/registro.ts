// Lo que comparten las pantallas que registran movimientos

import { useEffect, useRef, useState } from "react";

import { esSinConexion, mensajeDe } from "./api/cliente";

const CANTIDAD_MAXIMA = 1_000_000;

/** Motivo por el que la cantidad no es válida, o `undefined` si lo es. */
export function revisarCantidad(valor: string): string | undefined {
  if (!/^\d+$/.test(valor.trim()) || Number(valor) === 0)
    return "La cantidad debe ser un número entero mayor que cero.";
  if (Number(valor) > CANTIDAD_MAXIMA) return "La cantidad máxima es 1.000.000.";
}

export const mensajeAlGuardar = (error: unknown) =>
  esSinConexion(error)
    ? "El registro no se completó. Verifique la conexión y confirme nuevamente: no se duplicará."
    : mensajeDe(error);

/** Mensaje sobre el formulario. El de éxito desaparece a los 5 segundos. */
export function useMensaje() {
  const estado = useState<{ tipo: "exito" | "error"; texto: string } | null>(null);
  const [mensaje, setMensaje] = estado;
  useEffect(() => {
    if (mensaje?.tipo !== "exito") return;
    const reloj = setTimeout(() => setMensaje(null), 5000);
    return () => clearTimeout(reloj);
  }, [mensaje, setMensaje]);
  return estado;
}

/**
 * Con un diálogo abierto o los campos desactivados no se puede enfocar: se hace después
 * de dibujar la pantalla ya actualizada.
 */
export function useEnfocarDespues(hayDialogo: boolean) {
  const pendiente = useRef<(() => void) | null>(null);
  const [, redibujar] = useState(0);
  useEffect(() => {
    if (hayDialogo || !pendiente.current) return;
    pendiente.current();
    pendiente.current = null;
  });
  return (enfocar: () => void) => {
    pendiente.current = enfocar;
    redibujar((n) => n + 1);
  };
}

/** Al reintentar el mismo registro se repite el identificador, para no duplicarlo. */
export function useIdCliente() {
  const intento = useRef<{ datos: string; idCliente: string } | null>(null);
  return {
    para(cuerpo: object) {
      const datos = JSON.stringify(cuerpo);
      if (intento.current?.datos !== datos)
        intento.current = { datos, idCliente: crypto.randomUUID() };
      return intento.current.idCliente;
    },
    olvidar() {
      intento.current = null;
    },
  };
}

/** Enfoca el campo y selecciona su texto, para reemplazarlo al escribir. */
export function seleccionar(campo: HTMLInputElement | null) {
  campo?.focus();
  campo?.select();
}

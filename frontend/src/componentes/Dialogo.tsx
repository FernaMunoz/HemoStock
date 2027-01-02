import { LoaderCircle } from "lucide-react";
import { useId, useLayoutEffect, useRef } from "react";
import type { FormEvent, ReactNode } from "react";

import { useLectura } from "../sesion/useLectura";

interface Props {
  titulo: string;
  confirmar: string;
  cancelar?: string;
  /** Texto del botón mientras se guarda. */
  guardando?: string;
  ocupado?: boolean;
  /** Botón enfocado al abrir. Sin indicarlo, decide el contenido. */
  enfocar?: "confirmar" | "cancelar";
  alConfirmar: () => void;
  alCancelar: () => void;
  children: ReactNode;
}

/** Ventana centrada sobre fondo oscurecido. Se cierra con Esc. */
export function Dialogo({
  titulo,
  confirmar,
  cancelar = "Cancelar",
  guardando = "Guardando…",
  ocupado = false,
  enfocar,
  alConfirmar,
  alCancelar,
  children,
}: Props) {
  const ventana = useRef<HTMLDialogElement>(null);
  const botonConfirmar = useRef<HTMLButtonElement>(null);
  const botonCancelar = useRef<HTMLButtonElement>(null);
  const id = useId();
  const leer = useLectura();

  // Se cierra antes de quitarla de la página: así el navegador devuelve el foco al campo anterior
  useLayoutEffect(() => {
    const dialogo = ventana.current!;
    if (!dialogo.open) dialogo.showModal();
    if (enfocar) (enfocar === "confirmar" ? botonConfirmar : botonCancelar).current?.focus();
    return () => dialogo.close();
  }, [enfocar]);

  return (
    <dialog
      ref={ventana}
      className="dialogo"
      aria-labelledby={id}
      onKeyDown={(e) => {
        // El Enter con que termina una lectura no debe aceptar el diálogo
        e.stopPropagation();
        if (leer(e)) e.preventDefault();
      }}
      onCancel={(e) => {
        e.preventDefault();
        if (!ocupado) alCancelar();
      }}
    >
      <form
        noValidate
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          if (!ocupado) alConfirmar();
        }}
      >
        <h2 id={id}>{titulo}</h2>
        {children}
        <div className="acciones">
          <button
            ref={botonCancelar}
            type="button"
            className="boton boton-secundario"
            disabled={ocupado}
            onClick={alCancelar}
          >
            {cancelar}
          </button>
          <button ref={botonConfirmar} type="submit" className="boton boton-principal" disabled={ocupado}>
            {ocupado && <LoaderCircle size={18} className="girando" aria-hidden />}
            {ocupado ? guardando : confirmar}
          </button>
        </div>
      </form>
    </dialog>
  );
}

import { forwardRef, useImperativeHandle, useRef, useState } from "react";

import { leerFecha, mostrarFecha } from "../formato";
import { Campo } from "./Campo";

const VACIO = { desde: "", hasta: "" };
export type FechasPeriodo = typeof VACIO;

export interface ControlPeriodo {
  /** Revisa las fechas. Si hay un error, lo muestra, enfoca el campo y devuelve `null`. */
  revisar: () => FechasPeriodo | null;
}

interface Props {
  etiquetas: FechasPeriodo;
  /** Las dos fechas son necesarias. Se exige al llamar a `revisar`, no al salir del campo. */
  obligatorio?: boolean;
  /** Recibe las fechas como `aaaa-mm-dd`, o vacías. Solo se llama si ambas son válidas. */
  alAplicar?: (fechas: FechasPeriodo) => void;
}

/** Par de fechas para filtrar. Para vaciarlo desde fuera, cambia su `key`. */
export const Periodo = forwardRef<ControlPeriodo, Props>(function Periodo(
  { etiquetas, obligatorio, alAplicar },
  ref,
) {
  const [fechas, setFechas] = useState(VACIO);
  const [errores, setErrores] = useState<Partial<FechasPeriodo>>({});
  const [aplicadas, setAplicadas] = useState(VACIO);
  const campos = {
    desde: useRef<HTMLInputElement>(null),
    hasta: useRef<HTMLInputElement>(null),
  };

  function leer(exigir: boolean) {
    const encontrados: Partial<FechasPeriodo> = {};
    const leidas = { ...VACIO };
    const escritas = { ...fechas };
    for (const campo of ["desde", "hasta"] as const) {
      if (!fechas[campo].trim()) {
        if (exigir) encontrados[campo] = "Ingrese la fecha.";
        continue;
      }
      const iso = leerFecha(fechas[campo]);
      if (iso) {
        leidas[campo] = iso;
        escritas[campo] = mostrarFecha(iso);
      } else encontrados[campo] = "La fecha no es válida. Use el formato dd/mm/aaaa.";
    }
    if (leidas.desde && leidas.hasta && leidas.desde > leidas.hasta)
      encontrados.hasta = "Debe ser igual o posterior a la fecha «desde».";
    setFechas(escritas);
    setErrores(encontrados);
    return { leidas, encontrados };
  }

  useImperativeHandle(ref, () => ({
    revisar() {
      const { leidas, encontrados } = leer(!!obligatorio);
      const conError = encontrados.desde ? "desde" : encontrados.hasta ? "hasta" : null;
      if (!conError) return leidas;
      campos[conError].current?.focus();
      return null;
    },
  }));

  function aplicar() {
    const { leidas, encontrados } = leer(false);
    if (Object.keys(encontrados).length > 0) return;
    if (leidas.desde === aplicadas.desde && leidas.hasta === aplicadas.hasta) return;
    setAplicadas(leidas);
    alAplicar?.(leidas);
  }

  return (
    <>
      {(["desde", "hasta"] as const).map((campo) => (
        <Campo
          key={campo}
          ref={campos[campo]}
          etiqueta={etiquetas[campo]}
          required={obligatorio}
          placeholder="dd/mm/aaaa"
          autoComplete="off"
          value={fechas[campo]}
          error={errores[campo]}
          onChange={(e) => setFechas({ ...fechas, [campo]: e.target.value })}
          onBlur={aplicar}
          onKeyDown={(e) => e.key === "Enter" && !obligatorio && aplicar()}
        />
      ))}
    </>
  );
});

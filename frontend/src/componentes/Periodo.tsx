import { useState } from "react";

import { leerFecha, mostrarFecha } from "../formato";
import { Campo } from "./Campo";

const VACIO = { desde: "", hasta: "" };
export type FechasPeriodo = typeof VACIO;

interface Props {
  etiquetas: FechasPeriodo;
  /** Recibe las fechas como `aaaa-mm-dd`, o vacías. Solo se llama si ambas son válidas. */
  alAplicar: (fechas: FechasPeriodo) => void;
}

/** Par de fechas para filtrar. Para vaciarlo desde fuera, cambia su `key`. */
export function Periodo({ etiquetas, alAplicar }: Props) {
  const [fechas, setFechas] = useState(VACIO);
  const [errores, setErrores] = useState<Partial<FechasPeriodo>>({});
  const [aplicadas, setAplicadas] = useState(VACIO);

  function aplicar() {
    const encontrados: Partial<FechasPeriodo> = {};
    const leidas = { ...VACIO };
    const escritas = { ...fechas };
    for (const campo of ["desde", "hasta"] as const) {
      if (!fechas[campo].trim()) continue;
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
    if (Object.keys(encontrados).length > 0) return;
    if (leidas.desde === aplicadas.desde && leidas.hasta === aplicadas.hasta) return;
    setAplicadas(leidas);
    alAplicar(leidas);
  }

  return (
    <>
      {(["desde", "hasta"] as const).map((campo) => (
        <Campo
          key={campo}
          etiqueta={etiquetas[campo]}
          placeholder="dd/mm/aaaa"
          autoComplete="off"
          value={fechas[campo]}
          error={errores[campo]}
          onChange={(e) => setFechas({ ...fechas, [campo]: e.target.value })}
          onBlur={aplicar}
          onKeyDown={(e) => e.key === "Enter" && aplicar()}
        />
      ))}
    </>
  );
}

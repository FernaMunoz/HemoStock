import { CircleCheck, CircleX, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

const ICONOS = { exito: CircleCheck, advertencia: TriangleAlert, error: CircleX };

interface Props {
  tipo: keyof typeof ICONOS;
  children: ReactNode;
}

/** Mensaje con color, ícono y texto. Los lectores de pantalla lo anuncian al aparecer. */
export function Mensaje({ tipo, children }: Props) {
  const Icono = ICONOS[tipo];
  return (
    <div className={`mensaje mensaje-${tipo}`} role={tipo === "error" ? "alert" : "status"}>
      <Icono size={20} aria-hidden />
      <span>{children}</span>
    </div>
  );
}

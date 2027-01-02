import {
  Bell,
  Boxes,
  ChartColumn,
  History,
  House,
  LogIn,
  LogOut,
  PencilLine,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

import type { Rol, TipoProducto } from "./api/tipos";

export interface OpcionMenu {
  ruta: string;
  titulo: string;
  icono: LucideIcon;
  roles: Rol[];
  /** El título de la pantalla indica el tipo de producto del rol. */
  porTipo?: boolean;
  /** Se abre desde otra pantalla y no aparece en el menú. */
  oculta?: boolean;
}

const TODOS: Rol[] = ["tens", "tm", "jefatura"];
const REGISTRAN: Rol[] = ["tens", "tm"];

/** Opciones por rol, según la sección 2.3 de la especificación de interfaces. */
export const MENU: OpcionMenu[] = [
  { ruta: "/", titulo: "Inicio", icono: House, roles: TODOS },
  { ruta: "/entrada", titulo: "Registrar entrada", icono: LogIn, roles: REGISTRAN, porTipo: true },
  { ruta: "/salida", titulo: "Registrar salida", icono: LogOut, roles: REGISTRAN, porTipo: true },
  {
    ruta: "/ajustes",
    titulo: "Corregir movimientos",
    icono: PencilLine,
    roles: REGISTRAN,
    porTipo: true,
    oculta: true,
  },
  { ruta: "/inventario", titulo: "Inventario", icono: Boxes, roles: TODOS },
  { ruta: "/alertas", titulo: "Alertas", icono: Bell, roles: TODOS, porTipo: true },
  { ruta: "/trazabilidad", titulo: "Trazabilidad", icono: History, roles: ["jefatura"] },
  { ruta: "/reportes", titulo: "Reportes", icono: ChartColumn, roles: ["jefatura"] },
  { ruta: "/configuracion", titulo: "Configuración", icono: Settings, roles: ["jefatura"] },
  { ruta: "/usuarios", titulo: "Usuarios", icono: Users, roles: ["jefatura"] },
];

/** Tipo de producto que gestiona cada rol. La jefatura ve ambos y no registra (RF-05). */
export const TIPO_DEL_ROL: Record<Rol, TipoProducto | null> = {
  tens: "insumo",
  tm: "reactivo",
  jefatura: null,
};

/** « de insumos», « de reactivos» o nada, para completar un título. */
export const deSuTipo = (rol: Rol) => (TIPO_DEL_ROL[rol] ? ` de ${TIPO_DEL_ROL[rol]}s` : "");

export const NOMBRE_ROL: Record<Rol, string> = {
  tens: "TENS",
  tm: "Tecnólogo médico",
  jefatura: "Jefatura",
};

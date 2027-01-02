import {
  Bell,
  Boxes,
  ChartColumn,
  History,
  House,
  LogIn,
  LogOut,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

import type { Rol } from "./api/tipos";

export interface OpcionMenu {
  ruta: string;
  titulo: string;
  icono: LucideIcon;
  roles: Rol[];
}

const TODOS: Rol[] = ["tens", "tm", "jefatura"];
const REGISTRAN: Rol[] = ["tens", "tm"];

/** Opciones por rol, según la sección 2.3 de la especificación de interfaces. */
export const MENU: OpcionMenu[] = [
  { ruta: "/", titulo: "Inicio", icono: House, roles: TODOS },
  { ruta: "/entrada", titulo: "Registrar entrada", icono: LogIn, roles: REGISTRAN },
  { ruta: "/salida", titulo: "Registrar salida", icono: LogOut, roles: REGISTRAN },
  { ruta: "/inventario", titulo: "Inventario", icono: Boxes, roles: TODOS },
  { ruta: "/alertas", titulo: "Alertas", icono: Bell, roles: TODOS },
  { ruta: "/trazabilidad", titulo: "Trazabilidad", icono: History, roles: ["jefatura"] },
  { ruta: "/reportes", titulo: "Reportes", icono: ChartColumn, roles: ["jefatura"] },
  { ruta: "/configuracion", titulo: "Configuración", icono: Settings, roles: ["jefatura"] },
  { ruta: "/usuarios", titulo: "Usuarios", icono: Users, roles: ["jefatura"] },
];

export const NOMBRE_ROL: Record<Rol, string> = {
  tens: "TENS",
  tm: "Tecnólogo médico",
  jefatura: "Jefatura",
};

import { WifiOff } from "lucide-react";
import { Route, Routes } from "react-router";

import { Marco } from "./componentes/Marco";
import { Mensaje } from "./componentes/Mensaje";
import { MENU } from "./menu";
import { Ajustes } from "./pantallas/Ajustes";
import { Alertas } from "./pantallas/Alertas";
import { Configuracion } from "./pantallas/Configuracion";
import { Entrada } from "./pantallas/Entrada";
import { Inventario } from "./pantallas/Inventario";
import { Ingreso } from "./pantallas/Ingreso";
import { Inicio } from "./pantallas/Inicio";
import { Reportes } from "./pantallas/Reportes";
import { Salida } from "./pantallas/Salida";
import { Trazabilidad } from "./pantallas/Trazabilidad";
import { Usuarios } from "./pantallas/Usuarios";
import { useSesion } from "./sesion/Sesion";

// Las pantallas se agregan aquí a medida que se construyen
const PANTALLAS: Record<string, JSX.Element> = {
  "/": <Inicio />,
  "/entrada": <Entrada />,
  "/salida": <Salida />,
  "/ajustes": <Ajustes />,
  "/inventario": <Inventario />,
  "/alertas": <Alertas />,
  "/trazabilidad": <Trazabilidad />,
  "/reportes": <Reportes />,
  "/configuracion": <Configuracion />,
  "/usuarios": <Usuarios />,
};

export function App() {
  const { sesion, conectado } = useSesion();
  return (
    <>
      {!conectado && (
        <div className="sin-conexion" role="alert">
          <WifiOff size={18} aria-hidden />
          Sin conexión con el servidor. Los cambios no se guardarán hasta recuperarla.
        </div>
      )}
      {sesion === undefined ? (
        <p className="cargando" role="status">
          Cargando…
        </p>
      ) : sesion === null ? (
        <Ingreso />
      ) : (
        <Routes>
          <Route element={<Marco sesion={sesion} />}>
            {MENU.map(({ ruta, roles }) => (
              <Route
                key={ruta}
                path={ruta}
                element={
                  !roles.includes(sesion.usuario.rol) ? (
                    <Mensaje tipo="error">No tiene permiso para realizar esta acción.</Mensaje>
                  ) : (
                    (PANTALLAS[ruta] ?? (
                      <Mensaje tipo="advertencia">Esta pantalla todavía no está disponible.</Mensaje>
                    ))
                  )
                }
              />
            ))}
            <Route
              path="*"
              element={
                <Mensaje tipo="error">
                  La página no existe. Elija una opción del menú para continuar.
                </Mensaje>
              }
            />
          </Route>
        </Routes>
      )}
    </>
  );
}

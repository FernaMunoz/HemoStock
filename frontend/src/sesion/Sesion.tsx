import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import { api, ErrorApi, escucharApi, esSinConexion } from "../api/cliente";
import type { Credenciales, DatosSesion } from "../api/tipos";

interface ContextoSesion {
  /** `undefined` mientras se averigua si hay sesión; `null` si no hay. */
  sesion: DatosSesion | null | undefined;
  /** Motivo por el que se cerró la sesión, para mostrarlo en el ingreso. */
  aviso: string | null;
  conectado: boolean;
  ingresar: (credenciales: Credenciales) => Promise<void>;
  salir: () => Promise<void>;
  /** Vuelve a pedir los datos, si el usuario cambió su propia cuenta. */
  actualizar: () => Promise<void>;
}

const Contexto = createContext<ContextoSesion | null>(null);

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [sesion, setSesion] = useState<DatosSesion | null>();
  const [aviso, setAviso] = useState<string | null>(null);
  const [conectado, setConectado] = useState(true);
  const actual = useRef<DatosSesion | null>(null);

  const cambiar = useCallback((nueva: DatosSesion | null, motivo: string | null = null) => {
    actual.current = nueva;
    setSesion(nueva);
    setAviso(motivo);
  }, []);

  useEffect(() => {
    escucharApi({
      alCambiarConexion: setConectado,
      alTerminarSesion: (error) => {
        // Una respuesta atrasada, después de salir, no debe mostrar un aviso
        if (actual.current === null) return;
        cambiar(
          null,
          error.codigo === "USUARIO_INACTIVO"
            ? error.message
            : "Su sesión expiró. Ingrese nuevamente.",
        );
      },
    });
    let vigente = true;
    api
      .get<DatosSesion>("/auth/me")
      .then((datos) => vigente && cambiar(datos))
      .catch((error) => {
        if (!vigente) return;
        const informar = error instanceof ErrorApi && error.codigo !== "NO_AUTENTICADO";
        // Sin conexión ya se muestra el aviso permanente
        cambiar(null, informar && !esSinConexion(error) ? error.message : null);
      });
    const sinRed = () => setConectado(false);
    const conRed = () => setConectado(true);
    window.addEventListener("offline", sinRed);
    window.addEventListener("online", conRed);
    return () => {
      vigente = false;
      escucharApi({});
      window.removeEventListener("offline", sinRed);
      window.removeEventListener("online", conRed);
    };
  }, [cambiar]);

  const ingresar = async (credenciales: Credenciales) =>
    cambiar(await api.post<DatosSesion>("/auth/login", credenciales));

  // Si falla, conserva los datos actuales; una sesión terminada la informa `alTerminarSesion`
  const actualizar = () => api.get<DatosSesion>("/auth/me").then(cambiar, () => {});

  const salir = async () => {
    try {
      await api.post("/auth/logout");
    } catch (error) {
      // Si la sesión ya había terminado, el resultado es el mismo
      if (actual.current !== null) throw error;
    }
    cambiar(null);
  };

  return (
    <Contexto.Provider value={{ sesion, aviso, conectado, ingresar, salir, actualizar }}>
      {children}
    </Contexto.Provider>
  );
}

export function useSesion() {
  const contexto = useContext(Contexto);
  if (!contexto) throw new Error("useSesion se usa dentro de ProveedorSesion");
  return contexto;
}

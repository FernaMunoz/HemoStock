const ESPERA_MAXIMA_MS = 10_000;

const MENSAJE_SIN_CONEXION =
  "No es posible conectarse con el servidor. Verifique la conexión e intente nuevamente.";

/** Error con un mensaje listo para mostrar al usuario. */
export class ErrorApi extends Error {
  constructor(
    readonly codigo: string,
    mensaje: string,
    readonly campo?: string,
    readonly detalle?: Record<string, unknown>,
  ) {
    super(mensaje);
  }
}

export const esSinConexion = (error: unknown) =>
  error instanceof ErrorApi && error.codigo === "SIN_CONEXION";

export const mensajeDe = (error: unknown) =>
  error instanceof ErrorApi ? error.message : "Ocurrió un problema. Intente nuevamente.";

interface Avisos {
  /** La sesión ya no es válida: hay que volver a la pantalla de ingreso. */
  alTerminarSesion?: (error: ErrorApi) => void;
  alCambiarConexion?: (conectado: boolean) => void;
}

let avisos: Avisos = {};
export const escucharApi = (nuevos: Avisos) => {
  avisos = nuevos;
};

const FIN_DE_SESION = ["NO_AUTENTICADO", "SESION_EXPIRADA", "USUARIO_INACTIVO"];

interface Opciones {
  cuerpo?: unknown;
  /** Consulta que nadie pidió, como la de cada 60 segundos: no renueva la sesión. */
  automatica?: boolean;
}

async function enviar(metodo: string, ruta: string, { cuerpo, automatica }: Opciones) {
  const cabeceras: Record<string, string> = {};
  if (cuerpo !== undefined) cabeceras["Content-Type"] = "application/json";
  if (automatica) cabeceras["X-Consulta-Automatica"] = "true";

  let estado: number;
  let correcta: boolean;
  let datos: any;
  try {
    const respuesta = await fetch(`/api${ruta}`, {
      method: metodo,
      credentials: "include",
      headers: cabeceras,
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
      signal: AbortSignal.timeout(ESPERA_MAXIMA_MS),
    });
    estado = respuesta.status;
    correcta = respuesta.ok;
    // Si no es JSON, respondió un intermediario y no la API
    datos = estado === 204 ? undefined : await respuesta.json();
  } catch {
    throw new ErrorApi("SIN_CONEXION", MENSAJE_SIN_CONEXION);
  }
  if (correcta) return datos;
  throw new ErrorApi(
    datos?.error ?? "ERROR_INTERNO",
    datos?.mensaje ?? "Ocurrió un problema. Intente nuevamente.",
    datos?.campo,
    datos?.detalle,
  );
}

async function pedir<T>(metodo: string, ruta: string, opciones: Opciones = {}): Promise<T> {
  try {
    let datos;
    try {
      datos = await enviar(metodo, ruta, opciones);
    } catch (error) {
      // Las consultas se reintentan una vez; los registros nunca, para no duplicarlos
      if (metodo !== "GET" || !esSinConexion(error)) throw error;
      datos = await enviar(metodo, ruta, opciones);
    }
    avisos.alCambiarConexion?.(true);
    return datos;
  } catch (error) {
    avisos.alCambiarConexion?.(!esSinConexion(error));
    if (
      error instanceof ErrorApi &&
      FIN_DE_SESION.includes(error.codigo) &&
      ruta !== "/auth/login"
    ) {
      avisos.alTerminarSesion?.(error);
    }
    throw error;
  }
}

export const api = {
  get: <T>(ruta: string, opciones?: Pick<Opciones, "automatica">) => pedir<T>("GET", ruta, opciones),
  post: <T>(ruta: string, cuerpo?: unknown) => pedir<T>("POST", ruta, { cuerpo }),
  put: <T>(ruta: string, cuerpo: unknown) => pedir<T>("PUT", ruta, { cuerpo }),
  patch: <T>(ruta: string) => pedir<T>("PATCH", ruta),
};

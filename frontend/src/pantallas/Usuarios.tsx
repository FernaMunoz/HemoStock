import { UserPlus } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { api, ErrorApi, mensajeDe } from "../api/cliente";
import type { Lista, Rol, UsuarioRegistrado } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Dialogo } from "../componentes/Dialogo";
import { Mensaje } from "../componentes/Mensaje";
import { Paginas, Seleccion } from "../componentes/Tabla";
import { NOMBRE_ROL } from "../menu";
import { mensajeAlGuardar, useEnfocarDespues, useMensaje } from "../registro";
import { useSesion } from "../sesion/Sesion";

const LARGO_MINIMO_CONTRASENA = 8;
const COLUMNAS = ["Nombre", "Usuario", "Rol", "Tarjeta", "Estado", "Acciones"];

/** RF-07: cuentas de los funcionarios. No se eliminan, para conservar la trazabilidad. */
export function Usuarios() {
  const { sesion, actualizar } = useSesion();
  const [filtros, setFiltros] = useState({ rol: "", activo: "" });
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<Lista<UsuarioRegistrado> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [vez, setVez] = useState(0);
  const [mensaje, setMensaje] = useMensaje();
  const [editado, setEditado] = useState<UsuarioRegistrado | "nuevo" | null>(null);
  const [porCambiar, setPorCambiar] = useState<UsuarioRegistrado | null>(null);
  const [guardando, setGuardando] = useState(false);
  const botonNuevo = useRef<HTMLButtonElement>(null);
  const enfocarDespues = useEnfocarDespues(editado !== null || porCambiar !== null);

  const consulta = new URLSearchParams();
  for (const [nombre, valor] of Object.entries(filtros)) if (valor) consulta.set(nombre, valor);
  consulta.set("pagina", String(pagina));
  const ruta = `/usuarios?${consulta}`;
  useEffect(() => {
    let vigente = true;
    api.get<Lista<UsuarioRegistrado>>(ruta).then(
      (datos) => {
        if (!vigente) return;
        setLista(datos);
        setError(null);
      },
      (e) => vigente && setError(mensajeDe(e)),
    );
    return () => {
      vigente = false;
    };
  }, [ruta, vez]);

  function filtrar(cambios: Partial<typeof filtros>) {
    setPagina(1);
    setFiltros({ ...filtros, ...cambios });
  }

  function alGuardar(usuario: UsuarioRegistrado, texto: string) {
    setEditado(null);
    setPorCambiar(null);
    setMensaje({ tipo: "exito", texto });
    setVez(vez + 1);
    // Con filtros, la fila pudo salir de la lista junto con su botón
    if (filtros.rol || filtros.activo) enfocarDespues(() => botonNuevo.current?.focus());
    // Cambió su propia cuenta: el menú y los permisos dependen de ella
    if (usuario.id === sesion!.usuario.id) actualizar();
  }

  async function cambiarEstado() {
    const { id, activo, nombreCompleto } = porCambiar!;
    setGuardando(true);
    try {
      const usuario = await api.put<UsuarioRegistrado>(`/usuarios/${id}`, { activo: !activo });
      alGuardar(
        usuario,
        activo
          ? `${nombreCompleto} ya no puede ingresar. Su historial se conserva.`
          : `${nombreCompleto} puede ingresar nuevamente.`,
      );
    } catch (e) {
      setPorCambiar(null);
      setMensaje({ tipo: "error", texto: mensajeAlGuardar(e) });
    } finally {
      setGuardando(false);
    }
  }

  return (
    <>
      {mensaje && <Mensaje tipo={mensaje.tipo}>{mensaje.texto}</Mensaje>}
      <section className="tarjeta filtros-iguales" aria-label="Filtros">
        <Seleccion etiqueta="Rol" valor={filtros.rol} alCambiar={(rol) => filtrar({ rol })}>
          <option value="">Todos</option>
          {Object.entries(NOMBRE_ROL).map(([valor, nombre]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </Seleccion>
        <Seleccion
          etiqueta="Estado"
          valor={filtros.activo}
          alCambiar={(activo) => filtrar({ activo })}
        >
          <option value="">Todos</option>
          <option value="true">Activos</option>
          <option value="false">Desactivados</option>
        </Seleccion>
      </section>

      <section className="tarjeta" aria-label="Lista de usuarios">
        <div className="tabla-pie">
          <p role="status">
            {error
              ? ""
              : lista === null
                ? "Cargando usuarios…"
                : lista.total === 0
                  ? "No hay usuarios con esos filtros."
                  : `${lista.total} ${lista.total === 1 ? "usuario" : "usuarios"}`}
          </p>
          <button
            ref={botonNuevo}
            type="button"
            className="boton boton-principal"
            onClick={() => {
              setMensaje(null);
              setEditado("nuevo");
            }}
          >
            <UserPlus size={18} aria-hidden />
            Nuevo usuario
          </button>
        </div>
        {error ? (
          <div className="parecidos">
            <Mensaje tipo="error">{error}</Mensaje>
            <button type="button" className="boton boton-secundario" onClick={() => setVez(vez + 1)}>
              Reintentar
            </button>
          </div>
        ) : (
          lista !== null &&
          lista.total > 0 && (
            <>
              <div className="tabla-marco">
                <table className="tabla">
                  <thead>
                    <tr>
                      {COLUMNAS.map((c) => (
                        <th key={c} scope="col">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {lista.items.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <strong>{u.nombreCompleto}</strong>
                          {u.id === sesion!.usuario.id && <small> (usted)</small>}
                        </td>
                        <td>{u.nombreUsuario}</td>
                        <td>{NOMBRE_ROL[u.rol]}</td>
                        <td>{u.tieneTarjeta ? "Asignada" : "Sin tarjeta"}</td>
                        <td>{u.activo ? "Activo" : "Desactivado"}</td>
                        <td className="sin-cortar">
                          <span className="acciones-fila">
                            <button
                              type="button"
                              className="boton boton-secundario boton-corto"
                              aria-label={`Editar a ${u.nombreCompleto}`}
                              onClick={() => {
                                setMensaje(null);
                                setEditado(u);
                              }}
                            >
                              Editar
                            </button>
                            <button
                              type="button"
                              className="boton boton-secundario boton-corto"
                              aria-label={`${u.activo ? "Desactivar" : "Reactivar"} a ${u.nombreCompleto}`}
                              onClick={() => {
                                setMensaje(null);
                                setPorCambiar(u);
                              }}
                            >
                              {u.activo ? "Desactivar" : "Reactivar"}
                            </button>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Paginas
                pagina={pagina}
                total={lista.total}
                porPagina={lista.porPagina}
                alCambiar={setPagina}
              />
            </>
          )
        )}
      </section>

      {editado && (
        <FormularioUsuario
          usuario={editado === "nuevo" ? null : editado}
          alCancelar={() => setEditado(null)}
          alGuardar={alGuardar}
        />
      )}
      {porCambiar && (
        <Dialogo
          titulo={porCambiar.activo ? "Desactivar usuario" : "Reactivar usuario"}
          confirmar={porCambiar.activo ? "Desactivar" : "Reactivar"}
          enfocar="cancelar"
          ocupado={guardando}
          alCancelar={() => setPorCambiar(null)}
          alConfirmar={cambiarEstado}
        >
          <p>
            <strong>{porCambiar.nombreCompleto}</strong>{" "}
            {porCambiar.activo
              ? "no podrá ingresar al sistema. Sus movimientos se conservan, y puede reactivar la cuenta después."
              : "podrá ingresar nuevamente, con su contraseña y su tarjeta anteriores."}
          </p>
          {porCambiar.id === sesion!.usuario.id && (
            <Mensaje tipo="advertencia">Es su propia cuenta: se cerrará su sesión.</Mensaje>
          )}
        </Dialogo>
      )}
    </>
  );
}

interface PropsFormulario {
  /** `null` para crear uno nuevo. */
  usuario: UsuarioRegistrado | null;
  alCancelar: () => void;
  alGuardar: (usuario: UsuarioRegistrado, mensaje: string) => void;
}

const CAMPOS = ["nombreCompleto", "nombreUsuario", "rol", "contrasena", "idTarjeta"] as const;
type Errores = Partial<Record<(typeof CAMPOS)[number], string>>;

function FormularioUsuario({ usuario, alCancelar, alGuardar }: PropsFormulario) {
  const [datos, setDatos] = useState({
    nombreCompleto: usuario?.nombreCompleto ?? "",
    nombreUsuario: usuario?.nombreUsuario ?? "",
    rol: (usuario?.rol ?? "") as Rol | "",
    contrasena: "",
    idTarjeta: "",
  });
  const [quitarTarjeta, setQuitarTarjeta] = useState(false);
  const [errores, setErrores] = useState<Errores>({});
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const formulario = useRef<HTMLDivElement>(null);

  function cambiar(campo: keyof Errores, valor: string) {
    setDatos({ ...datos, [campo]: valor });
    setErrores({ ...errores, [campo]: undefined });
  }

  const conError = Object.values(errores).some(Boolean);
  useEffect(() => {
    // Después de dibujar los errores, y con los campos ya habilitados
    if (conError && !guardando)
      formulario.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [guardando, conError]);

  function revisar(): Errores {
    const { nombreCompleto, nombreUsuario, rol, contrasena } = datos;
    const encontrados: Errores = {};
    if (!nombreCompleto.trim()) encontrados.nombreCompleto = "Ingrese el nombre completo.";
    if (!nombreUsuario.trim()) encontrados.nombreUsuario = "Ingrese el nombre de usuario.";
    if (!rol) encontrados.rol = "Seleccione el rol.";
    if ((!usuario || contrasena) && contrasena.length < LARGO_MINIMO_CONTRASENA)
      encontrados.contrasena = `Debe tener al menos ${LARGO_MINIMO_CONTRASENA} caracteres.`;
    return encontrados;
  }

  /** Al editar se envía solo lo que cambió. */
  function cuerpo() {
    const nombreCompleto = datos.nombreCompleto.trim();
    const idTarjeta = datos.idTarjeta.trim();
    return {
      ...(nombreCompleto !== usuario?.nombreCompleto && { nombreCompleto }),
      ...(!usuario && { nombreUsuario: datos.nombreUsuario.trim() }),
      ...(datos.rol !== usuario?.rol && { rol: datos.rol }),
      ...(datos.contrasena && { contrasena: datos.contrasena }),
      ...(quitarTarjeta ? { idTarjeta: null } : idTarjeta && { idTarjeta }),
    };
  }

  async function guardar() {
    setError(null);
    const encontrados = revisar();
    setErrores(encontrados);
    if (Object.keys(encontrados).length > 0) return;
    const enviado = cuerpo();
    if (Object.keys(enviado).length === 0) return setError("No hay cambios para guardar.");
    setGuardando(true);
    try {
      const guardado = usuario
        ? await api.put<UsuarioRegistrado>(`/usuarios/${usuario.id}`, enviado)
        : await api.post<UsuarioRegistrado>("/usuarios", enviado);
      alGuardar(
        guardado,
        usuario
          ? `Cambios guardados: ${guardado.nombreCompleto}.`
          : `Usuario creado: ${guardado.nombreCompleto}. Ya puede ingresar como ${guardado.nombreUsuario}.`,
      );
    } catch (e) {
      setGuardando(false);
      const campo = CAMPOS.find((c) => e instanceof ErrorApi && c === e.campo);
      if (campo) setErrores({ [campo]: mensajeDe(e) });
      else setError(mensajeAlGuardar(e));
    }
  }

  return (
    <Dialogo
      titulo={usuario ? "Editar usuario" : "Nuevo usuario"}
      confirmar={usuario ? "Guardar" : "Crear usuario"}
      ocupado={guardando}
      alCancelar={alCancelar}
      alConfirmar={guardar}
    >
      <div ref={formulario} className="criterios">
        {error && <Mensaje tipo="error">{error}</Mensaje>}
        <Campo
          etiqueta="Nombre completo"
          required
          autoComplete="off"
          maxLength={120}
          value={datos.nombreCompleto}
          error={errores.nombreCompleto}
          onChange={(e) => cambiar("nombreCompleto", e.target.value)}
        />
        {usuario ? (
          <dl className="detalle">
            <dt>Nombre de usuario</dt>
            <dd>{usuario.nombreUsuario}</dd>
          </dl>
        ) : (
          <Campo
            etiqueta="Nombre de usuario"
            required
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={50}
            value={datos.nombreUsuario}
            error={errores.nombreUsuario}
            onChange={(e) => cambiar("nombreUsuario", e.target.value)}
          />
        )}
        <Seleccion
          etiqueta="Rol"
          required
          valor={datos.rol}
          error={errores.rol}
          alCambiar={(rol) => cambiar("rol", rol)}
        >
          <option value="" disabled>
            Seleccione…
          </option>
          {Object.entries(NOMBRE_ROL).map(([valor, nombre]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </Seleccion>
        <Campo
          etiqueta={usuario ? "Nueva contraseña" : "Contraseña inicial"}
          required={!usuario}
          type="password"
          autoComplete="new-password"
          placeholder={usuario ? "Vacía, para no cambiarla" : "Al menos 8 caracteres"}
          value={datos.contrasena}
          error={errores.contrasena}
          onChange={(e) => cambiar("contrasena", e.target.value)}
        />
        {!quitarTarjeta && (
          <Campo
            etiqueta={usuario?.tieneTarjeta ? "Tarjeta nueva" : "Tarjeta institucional"}
            type="password"
            autoComplete="off"
            maxLength={50}
            placeholder={
              usuario?.tieneTarjeta
                ? "Vacía, para conservar la actual"
                : "Opcional: acerque la tarjeta al lector"
            }
            value={datos.idTarjeta}
            error={errores.idTarjeta}
            onChange={(e) => cambiar("idTarjeta", e.target.value)}
            // Al leer otra tarjeta, reemplaza la anterior
            onFocus={(e) => e.target.select()}
          />
        )}
        {usuario?.tieneTarjeta && (
          <label className="opcion">
            <input
              type="checkbox"
              checked={quitarTarjeta}
              onChange={(e) => {
                setQuitarTarjeta(e.target.checked);
                cambiar("idTarjeta", "");
              }}
            />
            Quitar la tarjeta asignada
          </label>
        )}
      </div>
    </Dialogo>
  );
}

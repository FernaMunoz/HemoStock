import { CreditCard, KeyRound, LoaderCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router";

import { mensajeDe } from "../api/cliente";
import type { Credenciales } from "../api/tipos";
import { Campo } from "../componentes/Campo";
import { Mensaje } from "../componentes/Mensaje";
import { useSesion } from "../sesion/Sesion";
import { useLectura } from "../sesion/useLectura";

/** RF-04: ingreso con usuario y contraseña o con la tarjeta institucional. */
export function Ingreso() {
  const { aviso, ingresar } = useSesion();
  const navegar = useNavigate();
  const leer = useLectura();
  const [conTarjeta, setConTarjeta] = useState(false);
  const [nombreUsuario, setNombreUsuario] = useState("");
  const [contrasena, setContrasena] = useState("");
  const [tarjeta, setTarjeta] = useState("");
  const [errores, setErrores] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const campoUsuario = useRef<HTMLInputElement>(null);
  const campoContrasena = useRef<HTMLInputElement>(null);
  const campoTarjeta = useRef<HTMLInputElement>(null);

  useEffect(() => {
    document.title = "Ingresar · HemoStock";
  }, []);

  useEffect(() => {
    (conTarjeta ? campoTarjeta : campoUsuario).current?.focus();
  }, [conTarjeta]);

  async function enviar(credenciales: Credenciales) {
    if (enviando) return;
    setErrores({});
    setError(null);
    setEnviando(true);
    try {
      await ingresar(credenciales);
      navegar("/", { replace: true }); // siempre parte en el panel de alertas
    } catch (e) {
      setError(mensajeDe(e));
      setEnviando(false);
      setContrasena("");
      setTarjeta("");
      if (conTarjeta) campoTarjeta.current?.focus();
      else if ("idTarjeta" in credenciales) campoUsuario.current?.focus();
      else campoContrasena.current?.focus();
    }
  }

  function alEnviar(evento: FormEvent) {
    evento.preventDefault();
    const faltan: Record<string, string> = {};
    if (conTarjeta) {
      if (!tarjeta.trim()) faltan.tarjeta = "Acerque su tarjeta al lector.";
    } else {
      if (!nombreUsuario.trim()) faltan.nombreUsuario = "Ingrese su nombre de usuario.";
      if (!contrasena) faltan.contrasena = "Ingrese su contraseña.";
    }
    setErrores(faltan);
    if (Object.keys(faltan).length > 0) {
      const primero = faltan.tarjeta ? campoTarjeta : faltan.nombreUsuario ? campoUsuario : campoContrasena;
      primero.current?.focus();
      return;
    }
    enviar(
      conTarjeta
        ? { idTarjeta: tarjeta.trim() }
        : { nombreUsuario: nombreUsuario.trim(), contrasena },
    );
  }

  function cambiarModo() {
    setConTarjeta(!conTarjeta);
    setErrores({});
    setError(null);
    setContrasena("");
    setTarjeta("");
  }

  return (
    <main className="ingreso">
      <form className="ingreso-tarjeta" onSubmit={alEnviar} noValidate>
        <img src="/logo-hemostock.png" alt="HemoStock" width={1208} height={862} />
        <h1>Inventario de Medicina Transfusional</h1>

        {error ? (
          <Mensaje tipo="error">{error}</Mensaje>
        ) : (
          aviso && <Mensaje tipo="advertencia">{aviso}</Mensaje>
        )}

        {conTarjeta ? (
          <Campo
            ref={campoTarjeta}
            etiqueta="Tarjeta institucional"
            type="password"
            autoComplete="off"
            placeholder="Acerque su tarjeta al lector"
            value={tarjeta}
            error={errores.tarjeta}
            onChange={(e) => setTarjeta(e.target.value)}
          />
        ) : (
          <>
            <Campo
              ref={campoUsuario}
              etiqueta="Usuario"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              value={nombreUsuario}
              error={errores.nombreUsuario}
              onChange={(e) => setNombreUsuario(e.target.value)}
              onKeyDown={(e) => {
                const codigo = leer(e);
                if (e.key !== "Enter") return;
                if (codigo) {
                  e.preventDefault();
                  setNombreUsuario("");
                  enviar({ idTarjeta: codigo });
                } else if (nombreUsuario.trim() && !contrasena) {
                  e.preventDefault();
                  campoContrasena.current?.focus();
                }
              }}
            />
            <Campo
              ref={campoContrasena}
              etiqueta="Contraseña"
              type="password"
              autoComplete="current-password"
              value={contrasena}
              error={errores.contrasena}
              onChange={(e) => setContrasena(e.target.value)}
            />
          </>
        )}

        <button type="submit" className="boton boton-principal" disabled={enviando}>
          {enviando && <LoaderCircle size={18} className="girando" aria-hidden />}
          {enviando ? "Ingresando…" : "Ingresar"}
        </button>

        <button type="button" className="boton boton-secundario" onClick={cambiarModo} disabled={enviando}>
          {conTarjeta ? <KeyRound size={18} aria-hidden /> : <CreditCard size={18} aria-hidden />}
          {conTarjeta ? "Usar usuario y contraseña" : "Usar tarjeta institucional"}
        </button>
      </form>
    </main>
  );
}

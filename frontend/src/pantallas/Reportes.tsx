import { ClipboardList, Download, PackageMinus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api, mensajeDe, traerTodos } from "../api/cliente";
import type { Producto, ProductoReporte, Reporte, UsuarioRegistrado } from "../api/tipos";
import { Mensaje } from "../componentes/Mensaje";
import { Periodo, type ControlPeriodo } from "../componentes/Periodo";
import { Encabezado, Seleccion, type Columna } from "../componentes/Tabla";
import { mostrarCantidad, mostrarFecha, NOMBRE_TIPO } from "../formato";
import { TIPO_DEL_ROL } from "../menu";

const COLUMNAS: Columna[] = [
  { clave: "producto", nombre: "Producto" },
  { clave: "tipo", nombre: "Tipo" },
  { clave: "entradas", nombre: "Entradas", numero: true },
  { clave: "usos", nombre: "Usos", numero: true },
  { clave: "bajas", nombre: "Bajas", numero: true },
  { clave: "consumo", nombre: "Consumo", numero: true },
  { clave: "stockActual", nombre: "Stock actual", numero: true },
  { clave: "stockMinimo", nombre: "Stock mínimo", numero: true },
];

const INDICADORES = [
  { clave: "movimientos", nombre: "Movimientos registrados", Icono: ClipboardList },
  { clave: "productosBajoMinimo", nombre: "Productos bajo el mínimo", Icono: PackageMinus },
  { clave: "unidadesDadasDeBaja", nombre: "Unidades dadas de baja", Icono: Trash2 },
] as const;

const FORMATOS = { pdf: "PDF", xlsx: "Excel" };
type Formato = keyof typeof FORMATOS;

const numero = (n: number) => n.toLocaleString("es-CL");

function ordenar(productos: ProductoReporte[], orden: string) {
  const clave = orden.replace("-", "");
  const sentido = orden.startsWith("-") ? -1 : 1;
  const valor = (p: ProductoReporte) =>
    clave === "producto"
      ? p.producto.nombre
      : clave === "tipo"
        ? p.producto.tipo
        : (p[clave as "consumo"] ?? -1); // sin stock mínimo definido
  return [...productos].sort((a, b) => {
    const [x, y] = [valor(a), valor(b)];
    return sentido * (typeof x === "string" ? x.localeCompare(y as string, "es") : x - (y as number));
  });
}

interface Generado {
  reporte: Reporte;
  /** Criterios con que se generó: la descarga los repite, aunque el formulario haya cambiado. */
  consulta: string;
  filtros: string;
}

/** RF-10: consumo y movimientos de un período, en pantalla y en un archivo. */
export function Reportes() {
  const [productos, setProductos] = useState<Producto[]>([]);
  const [usuarios, setUsuarios] = useState<UsuarioRegistrado[]>([]);
  const [filtros, setFiltros] = useState({ tipo: "", producto: "", usuario: "" });
  const [generado, setGenerado] = useState<Generado | null>(null);
  const [generando, setGenerando] = useState(false);
  const [descargando, setDescargando] = useState<Formato | null>(null);
  const [errorListas, setErrorListas] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorDescarga, setErrorDescarga] = useState<string | null>(null);
  const [orden, setOrden] = useState("producto");
  const [vez, setVez] = useState(0);
  const periodo = useRef<ControlPeriodo>(null);

  useEffect(() => {
    let vigente = true;
    setErrorListas(false);
    // Los productos desactivados también pueden tener movimientos en el período
    Promise.all([
      traerTodos<Producto>("/inventario"),
      traerTodos<Producto>("/inventario?activo=false"),
      traerTodos<UsuarioRegistrado>("/usuarios"),
    ]).then(
      ([activos, inactivos, todos]) => {
        if (!vigente) return;
        setProductos(
          [...activos, ...inactivos].sort((a, b) => a.nombre.localeCompare(b.nombre, "es")),
        );
        setUsuarios(todos);
      },
      () => vigente && setErrorListas(true),
    );
    return () => {
      vigente = false;
    };
  }, [vez]);

  function describirFiltros() {
    const producto = productos.find((p) => String(p.id) === filtros.producto);
    const usuario = usuarios.find((u) => String(u.id) === filtros.usuario);
    return [
      producto?.nombre ??
        (filtros.tipo ? `Solo ${filtros.tipo}s` : "Todos los productos"),
      usuario?.nombreCompleto ?? "Todos los funcionarios",
    ].join(" · ");
  }

  async function generar(evento: FormEvent) {
    evento.preventDefault();
    const fechas = periodo.current?.revisar();
    if (!fechas || generando) return;
    const consulta = new URLSearchParams({ ...fechas });
    for (const [nombre, valor] of Object.entries(filtros)) if (valor) consulta.set(nombre, valor);
    const descripcion = describirFiltros();
    setGenerando(true);
    setGenerado(null);
    setError(null);
    setErrorDescarga(null);
    try {
      const reporte = await api.reporte<Reporte>(`/reportes/consumo?${consulta}`);
      setGenerado({ reporte, consulta: String(consulta), filtros: descripcion });
    } catch (e) {
      setError(mensajeDe(e));
    } finally {
      setGenerando(false);
    }
  }

  async function descargar(formato: Formato) {
    const { consulta, reporte } = generado!;
    setErrorDescarga(null);
    setDescargando(formato);
    try {
      const archivo = await api.archivo(`/reportes/consumo?${consulta}&formato=${formato}`);
      const url = URL.createObjectURL(archivo);
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = `Reporte_consumo_${reporte.periodo.desde}_${reporte.periodo.hasta}.${formato}`;
      enlace.click();
      // Se libera después, para no interrumpir la descarga
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (e) {
      setErrorDescarga(`No se pudo descargar el archivo. ${mensajeDe(e)}`);
    } finally {
      setDescargando(null);
    }
  }

  const reporte = generado?.reporte;

  return (
    <>
      <form className="tarjeta criterios" aria-label="Período y filtros" onSubmit={generar} noValidate>
        {errorListas && (
          <>
            <Mensaje tipo="advertencia">
              No se pudieron cargar los productos y funcionarios para filtrar.
            </Mensaje>
            <div>
              <button
                type="button"
                className="boton boton-secundario"
                onClick={() => setVez(vez + 1)}
              >
                Reintentar
              </button>
            </div>
          </>
        )}
        <div className="filtros-iguales">
          <Periodo ref={periodo} obligatorio etiquetas={{ desde: "Desde", hasta: "Hasta" }} />
          <Seleccion
            etiqueta="Tipo de producto"
            valor={filtros.tipo}
            alCambiar={(tipo) => setFiltros({ tipo, producto: "", usuario: "" })}
          >
            <option value="">Todos</option>
            <option value="insumo">Insumos</option>
            <option value="reactivo">Reactivos</option>
          </Seleccion>
          <Seleccion
            etiqueta="Producto"
            valor={filtros.producto}
            alCambiar={(producto) => setFiltros({ ...filtros, producto })}
          >
            <option value="">Todos</option>
            {productos
              .filter((p) => !filtros.tipo || p.tipo === filtros.tipo)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nombre}
                  {p.activo ? "" : " (desactivado)"}
                </option>
              ))}
          </Seleccion>
          <Seleccion
            etiqueta="Funcionario"
            valor={filtros.usuario}
            alCambiar={(usuario) => setFiltros({ ...filtros, usuario })}
          >
            <option value="">Todos</option>
            {/* Solo quienes registran ese tipo de producto (RF-05) */}
            {usuarios
              .filter((u) => !filtros.tipo || TIPO_DEL_ROL[u.rol] === filtros.tipo)
              .map((u) => (
                <option key={u.id} value={u.id}>
                  {u.nombreCompleto}
                  {u.activo ? "" : " (desactivado)"}
                </option>
              ))}
          </Seleccion>
        </div>
        <div>
          <button type="submit" className="boton boton-principal" disabled={generando}>
            {generando ? "Generando…" : "Generar"}
          </button>
        </div>
      </form>

      {error && <Mensaje tipo="error">{error}</Mensaje>}

      {generado && reporte && (
        <section className="tarjeta" aria-labelledby="titulo-reporte">
          <div className="tabla-pie">
            <div>
              <h2 id="titulo-reporte">
                Consumo del {mostrarFecha(reporte.periodo.desde)} al{" "}
                {mostrarFecha(reporte.periodo.hasta)}
              </h2>
              <p>{generado.filtros}</p>
            </div>
            <div className="acciones">
              {(Object.keys(FORMATOS) as Formato[]).map((formato) => (
                <button
                  key={formato}
                  type="button"
                  className="boton boton-secundario"
                  disabled={descargando !== null}
                  onClick={() => descargar(formato)}
                >
                  <Download size={18} aria-hidden />
                  {descargando === formato ? "Descargando…" : `Descargar ${FORMATOS[formato]}`}
                </button>
              ))}
            </div>
          </div>
          {errorDescarga && <Mensaje tipo="error">{errorDescarga}</Mensaje>}
          <ul className="resumen">
            {INDICADORES.map(({ clave, nombre, Icono }) => (
              <li key={clave}>
                <div className="tarjeta resumen-indicador">
                  <Icono size={28} aria-hidden />
                  <strong>{numero(reporte.indicadores[clave])}</strong>
                  <span>{nombre}</span>
                </div>
              </li>
            ))}
          </ul>
          <p className="reporte-estado">
            Los productos bajo el mínimo se cuentan con el stock actual, no con el que había en el
            período.
          </p>
          <p role="status" className="reporte-estado">
            {reporte.productos.length === 0
              ? "Sin movimientos en el período"
              : `${reporte.productos.length} ${reporte.productos.length === 1 ? "producto" : "productos"} con movimientos`}
          </p>
          {reporte.productos.length > 0 && (
            <>
              <div className="tabla-marco">
                <table className="tabla">
                  <Encabezado columnas={COLUMNAS} orden={orden} alOrdenar={setOrden} />
                  <tbody>
                    {ordenar(reporte.productos, orden).map((p) => (
                      <tr key={p.producto.id}>
                        <td>{p.producto.nombre}</td>
                        <td>{NOMBRE_TIPO[p.producto.tipo]}</td>
                        <td className="numero">{numero(p.entradas)}</td>
                        <td className="numero">{numero(p.usos)}</td>
                        <td className="numero">{numero(p.bajas)}</td>
                        <td className="numero sin-cortar">
                          <strong>{mostrarCantidad(p.consumo, p.producto.unidadMedida)}</strong>
                        </td>
                        <td className="numero">{numero(p.stockActual)}</td>
                        <td className="numero">
                          {p.stockMinimo === null ? "Sin definir" : numero(p.stockMinimo)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                El consumo son los usos, corregidos por sus ajustes. Las bajas no se incluyen: se
                cuentan como pérdidas.
              </p>
            </>
          )}
        </section>
      )}
    </>
  );
}

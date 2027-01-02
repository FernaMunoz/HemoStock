// Formatos de docs/api.md

export type Rol = "tens" | "tm" | "jefatura";

export interface Usuario {
  id: number;
  nombreCompleto: string;
  nombreUsuario: string;
  rol: Rol;
}

export interface DatosSesion {
  usuario: Usuario;
  configuracion: { plazoAvisoDias: number };
}

export type Credenciales = { nombreUsuario: string; contrasena: string } | { idTarjeta: string };

export type TipoAlerta = "stock_bajo" | "proximo_vencimiento" | "vencido";

export interface Alerta {
  id: number;
  tipo: TipoAlerta;
  producto: { id: number; nombre: string; tipo: TipoProducto };
  /** Solo en las alertas de vencimiento, igual que `diasRestantes`. */
  lote: { id: number; codigoLote: string; fechaVencimiento: string; stock: number } | null;
  stockDisponible: number;
  stockMinimo: number | null;
  diasRestantes: number | null;
  activa: boolean;
  creadaEn: string;
  revisadaPor: { id: number; nombreCompleto: string } | null;
  revisadaEn: string | null;
  cerradaEn: string | null;
}

export interface ListaAlertas extends Lista<Alerta> {
  /** Alertas activas del rol, sin aplicar los filtros. */
  resumen: Record<TipoAlerta, number>;
}

export type TipoProducto = "insumo" | "reactivo";

export const UNIDADES = ["unidad", "caja", "frasco", "kit", "bolsa", "par", "rollo"] as const;
export type UnidadMedida = (typeof UNIDADES)[number];

export interface Producto {
  id: number;
  codigoBarras: string;
  nombre: string;
  tipo: TipoProducto;
  unidadMedida: UnidadMedida;
  stockMinimo: number | null;
  stockDisponible: number;
  activo: boolean;
}

export interface Lote {
  id: number;
  codigoLote: string;
  fechaVencimiento: string;
  stock: number;
  diasRestantes: number;
  estado: Exclude<EstadoProducto, "stock_bajo">;
  sugerido: boolean;
}

export interface MovimientoGuardado {
  idMovimiento: number;
  producto: string;
  lote: string;
  stockLote: number;
  stockDisponible: number;
  advertencias: { codigo: string; mensaje: string }[];
}

export type EstadoProducto = "disponible" | "stock_bajo" | "por_vencer" | "vencido";

export interface ProductoInventario extends Producto {
  /** Todas las condiciones que cumple, de la más a la menos urgente. */
  estados: EstadoProducto[];
  proximoVencimiento: string | null;
  loteProximo: string | null;
}

export interface Lista<T> {
  items: T[];
  total: number;
  pagina: number;
  porPagina: number;
}

export type TipoMovimiento = "entrada" | "uso" | "baja" | "ajuste";

export interface Movimiento {
  id: number;
  tipo: TipoMovimiento;
  producto: { id: number; nombre: string; tipo: TipoProducto };
  lote: { id: number; codigoLote: string; fechaVencimiento: string };
  /** En un ajuste, es la cantidad corregida. */
  cantidad: number;
  variacionStock: number;
  /** Stock del lote después de este movimiento. */
  stockLote: number;
  usuario: { id: number; nombreCompleto: string };
  fechaHora: string;
  documentoRespaldo: string | null;
  motivo: string | null;
  comentario: string | null;
  movimientoOriginalId: number | null;
  ajusteId: number | null;
}

export interface UsuarioRegistrado extends Usuario {
  tieneTarjeta: boolean;
  activo: boolean;
}

export interface ProductoReporte {
  producto: Pick<Producto, "id" | "nombre" | "tipo" | "unidadMedida">;
  entradas: number;
  usos: number;
  bajas: number;
  /** Usos corregidos por sus ajustes. Puede ser negativo. */
  consumo: number;
  stockActual: number;
  stockMinimo: number | null;
}

export interface Reporte {
  periodo: { desde: string; hasta: string };
  indicadores: { movimientos: number; productosBajoMinimo: number; unidadesDadasDeBaja: number };
  productos: ProductoReporte[];
}

export interface Configuracion {
  plazoAvisoDias: number;
  /** `hh:mm`, en 24 horas. */
  horaRevision: string;
  actualizadoPor: { id: number; nombreCompleto: string } | null;
  actualizadoEn: string | null;
  /** Productos activos sin stock mínimo. */
  productosPendientes: Pick<Producto, "id" | "codigoBarras" | "nombre" | "tipo">[];
}

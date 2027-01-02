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

export interface ListaAlertas {
  total: number;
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

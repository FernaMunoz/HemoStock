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

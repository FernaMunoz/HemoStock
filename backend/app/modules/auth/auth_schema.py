from pydantic import model_validator

from app.base_schema import BaseSchema, BaseSchemaORM
from app.modules.usuario.usuario_model import RolUsuario


class LoginRequest(BaseSchema):
    nombre_usuario: str | None = None
    contrasena: str | None = None
    id_tarjeta: str | None = None

    @model_validator(mode="after")
    def validar_campos(self) -> "LoginRequest":
        tiene_usuario = self.nombre_usuario is not None and self.contrasena is not None
        tiene_tarjeta = self.id_tarjeta is not None
        if not tiene_usuario and not tiene_tarjeta:
            raise ValueError("Ingrese usuario y contraseña, o el código de la tarjeta.")
        if tiene_usuario and tiene_tarjeta:
            raise ValueError("Envíe solo usuario/contraseña o tarjeta, no ambos.")
        return self


class UsuarioResumen(BaseSchemaORM):
    id: int
    nombre_completo: str
    nombre_usuario: str
    rol: RolUsuario


class ConfiguracionResumen(BaseSchema):
    plazo_aviso_dias: int


class LoginResponse(BaseSchema):
    usuario: UsuarioResumen
    configuracion: ConfiguracionResumen

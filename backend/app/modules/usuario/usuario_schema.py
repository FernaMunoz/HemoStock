from pydantic import Field, field_validator

from app.base_schema import BaseSchema
from app.modules.usuario.usuario_model import RolUsuario


class UsuarioOut(BaseSchema):
    id: int
    nombre_completo: str
    nombre_usuario: str
    rol: RolUsuario
    tiene_tarjeta: bool
    activo: bool


class UsuarioListResponse(BaseSchema):
    items: list[UsuarioOut]
    total: int
    pagina: int
    por_pagina: int


class UsuarioCreate(BaseSchema):
    nombre_completo: str = Field(max_length=120)
    nombre_usuario: str = Field(max_length=50)
    contrasena: str
    rol: RolUsuario
    id_tarjeta: str | None = Field(default=None, max_length=50)

    @field_validator("id_tarjeta")
    @classmethod
    def tarjeta_vacia_es_nula(cls, v: str | None) -> str | None:
        return (v.strip() or None) if v is not None else None

    @field_validator("contrasena")
    @classmethod
    def contrasena_valida(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        return v

    @field_validator("nombre_completo", "nombre_usuario")
    @classmethod
    def no_vacio(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Este campo es obligatorio.")
        return v.strip()


class UsuarioUpdate(BaseSchema):
    nombre_completo: str | None = Field(default=None, max_length=120)
    rol: RolUsuario | None = None
    id_tarjeta: str | None = Field(default=None, max_length=50)
    contrasena: str | None = None
    activo: bool | None = None

    @field_validator("id_tarjeta")
    @classmethod
    def tarjeta_vacia_es_nula(cls, v: str | None) -> str | None:
        return (v.strip() or None) if v is not None else None

    @field_validator("contrasena")
    @classmethod
    def contrasena_valida(cls, v: str | None) -> str | None:
        if v is not None and len(v) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres.")
        return v

    @field_validator("nombre_completo")
    @classmethod
    def no_vacio(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("El nombre completo no puede estar vacío.")
        return v.strip() if v is not None else v

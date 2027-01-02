from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.usuario.usuario_model import RolUsuario, Usuario
from app.modules.usuario.usuario_schema import (
    UsuarioCreate,
    UsuarioListResponse,
    UsuarioOut,
    UsuarioUpdate,
)
from app.modules.registro_actividad.registro_actividad_service import registrar
from app.reloj import ahora
from app.security import hashear_contrasena

_POR_PAGINA = 20


def _to_usuario_out(u: Usuario) -> UsuarioOut:
    return UsuarioOut(
        id=u.id,
        nombre_completo=u.nombre_completo,
        nombre_usuario=u.nombre_usuario,
        rol=u.rol,
        tiene_tarjeta=u.id_tarjeta is not None,
        activo=u.activo,
    )


def get_usuarios(
    db: Session,
    activo: bool | None = None,
    rol: RolUsuario | None = None,
    pagina: int = 1,
) -> UsuarioListResponse:
    query = db.query(Usuario)
    if activo is not None:
        query = query.filter(Usuario.activo == activo)
    if rol is not None:
        query = query.filter(Usuario.rol == rol)
    query = query.order_by(Usuario.nombre_completo)
    total = query.count()
    usuarios = query.offset((pagina - 1) * _POR_PAGINA).limit(_POR_PAGINA).all()
    return UsuarioListResponse(
        items=[_to_usuario_out(u) for u in usuarios],
        total=total,
        pagina=pagina,
        por_pagina=_POR_PAGINA,
    )


def crear_usuario(db: Session, datos: UsuarioCreate, usuario_actual: Usuario) -> UsuarioOut:
    duenio = (
        db.query(Usuario).filter(Usuario.nombre_usuario == datos.nombre_usuario).first()
    )
    if duenio is not None:
        raise ErrorNegocio(
            "NOMBRE_USUARIO_DUPLICADO",
            f"El nombre de usuario '{datos.nombre_usuario}' ya pertenece a "
            f"{duenio.nombre_completo}.",
            409,
            campo="nombreUsuario",
        )
    if datos.id_tarjeta is not None:
        duenio = db.query(Usuario).filter(Usuario.id_tarjeta == datos.id_tarjeta).first()
        if duenio is not None:
            raise ErrorNegocio(
                "TARJETA_DUPLICADA",
                f"La tarjeta ya pertenece a {duenio.nombre_completo}.",
                409,
                campo="idTarjeta",
            )
    usuario = Usuario(
        nombre_completo=datos.nombre_completo,
        nombre_usuario=datos.nombre_usuario,
        hash_contrasena=hashear_contrasena(datos.contrasena),
        id_tarjeta=datos.id_tarjeta,
        rol=datos.rol,
        activo=True,
        intentos_fallidos=0,
        creado_en=ahora(),
    )
    db.add(usuario)
    db.flush()
    registrar(
        db,
        "usuario_creado",
        {"usuario_id": usuario.id, "nombre_usuario": usuario.nombre_usuario, "rol": usuario.rol.value},
        usuario_actual.id,
    )
    return _to_usuario_out(usuario)


def actualizar_usuario(
    db: Session, usuario_id: int, datos: UsuarioUpdate, usuario_actual: Usuario
) -> UsuarioOut:
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if usuario is None:
        raise ErrorNegocio("NO_ENCONTRADO", "No se encontró el usuario.", 404)

    cambia_tarjeta = "id_tarjeta" in datos.model_fields_set

    # Proteger al único jefatura activo
    if datos.activo is False or (datos.rol is not None and datos.rol != RolUsuario.jefatura):
        if usuario.rol == RolUsuario.jefatura and usuario.activo:
            activos = (
                db.query(Usuario)
                .filter(Usuario.rol == RolUsuario.jefatura, Usuario.activo == True)  # noqa: E712
                .count()
            )
            if activos <= 1:
                raise ErrorNegocio(
                    "ULTIMA_JEFATURA",
                    "No se puede desactivar ni cambiar el rol del único usuario jefatura activo.",
                    409,
                )

    if datos.id_tarjeta is not None and datos.id_tarjeta != usuario.id_tarjeta:
        duenio = (
            db.query(Usuario)
            .filter(Usuario.id_tarjeta == datos.id_tarjeta, Usuario.id != usuario_id)
            .first()
        )
        if duenio is not None:
            raise ErrorNegocio(
                "TARJETA_DUPLICADA",
                f"La tarjeta ya pertenece a {duenio.nombre_completo}.",
                409,
                campo="idTarjeta",
            )

    if datos.nombre_completo is not None:
        usuario.nombre_completo = datos.nombre_completo
    if datos.rol is not None:
        usuario.rol = datos.rol
    if cambia_tarjeta:  # null explícito: quitar la tarjeta
        usuario.id_tarjeta = datos.id_tarjeta
    if datos.contrasena is not None:
        usuario.hash_contrasena = hashear_contrasena(datos.contrasena)
    if datos.activo is not None:
        usuario.activo = datos.activo

    usuario.actualizado_por = usuario_actual.id
    usuario.actualizado_en = ahora()
    # Ni la contraseña ni el id de tarjeta: son credenciales, solo consta que cambiaron
    cambios = datos.model_dump(
        mode="json", exclude_none=True, exclude={"contrasena", "id_tarjeta"}
    )
    registrar(
        db,
        "usuario_actualizado",
        {
            "usuario_id": usuario.id,
            "cambios": cambios,
            "cambio_contrasena": datos.contrasena is not None,
            "cambio_tarjeta": cambia_tarjeta,
        },
        usuario_actual.id,
    )
    db.flush()
    return _to_usuario_out(usuario)

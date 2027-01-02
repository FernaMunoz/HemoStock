import secrets
from datetime import timedelta

from sqlalchemy.orm import Session

from app.errors import ErrorNegocio
from app.modules.auth.auth_schema import LoginRequest
from app.modules.configuracion.configuracion_model import Configuracion
from app.modules.registro_actividad.registro_actividad_service import registrar
from app.modules.sesion.sesion_model import Sesion
from app.modules.usuario.usuario_model import Usuario
from app.reloj import ahora
from app.security import verificar_contrasena

_INTENTOS_MAX = 5
_BLOQUEO_MIN = 15
_SESION_MIN = 15


def autenticar(db: Session, datos: LoginRequest) -> tuple[Usuario, str, Configuracion]:
    if datos.id_tarjeta is not None:
        return _login_tarjeta(db, datos.id_tarjeta)
    # mypy: nombre_usuario y contrasena garantizados por el validator
    return _login_usuario(db, datos.nombre_usuario, datos.contrasena)  # type: ignore[arg-type]


def cerrar_sesion(db: Session, token: str) -> None:
    sesion = (
        db.query(Sesion).filter(Sesion.token == token, Sesion.cerrada == False).first()  # noqa: E712
    )
    if sesion:
        sesion.cerrada = True
        registrar(db, "logout", {}, sesion.usuario_id)


def obtener_sesion_activa(
    db: Session, token: str, renovar: bool = True
) -> tuple[Sesion, Usuario]:
    sesion = (
        db.query(Sesion).filter(Sesion.token == token, Sesion.cerrada == False).first()  # noqa: E712
    )
    if sesion is None:
        raise ErrorNegocio("NO_AUTENTICADO", "No hay sesión activa.", 401)

    limite = sesion.ultima_actividad + timedelta(minutes=_SESION_MIN)
    if ahora() > limite:
        sesion.cerrada = True
        db.commit()
        raise ErrorNegocio(
            "SESION_EXPIRADA",
            "Su sesión expiró. Inicie sesión nuevamente.",
            401,
        )

    usuario = db.query(Usuario).filter(Usuario.id == sesion.usuario_id).first()
    if usuario is None or not usuario.activo:
        sesion.cerrada = True
        db.commit()
        raise ErrorNegocio(
            "USUARIO_INACTIVO",
            "Usuario inactivo, contacte a la jefatura del servicio.",
            403,
        )

    # Se guarda de inmediato para que también las consultas renueven la sesión
    if renovar:
        sesion.ultima_actividad = ahora()
        db.commit()
    return sesion, usuario


def obtener_config(db: Session) -> Configuracion:
    config = db.query(Configuracion).filter(Configuracion.id == 1).first()
    if config is None:
        from datetime import time

        config = Configuracion(id=1, plazo_aviso_dias=30, hora_revision=time(7, 0))
        db.add(config)
        db.flush()
    return config


# ---------------------------------------------------------------------------
# Privadas
# ---------------------------------------------------------------------------


def _registrar_ingreso_rechazado(db: Session, usuario: Usuario, motivo: str) -> None:
    """Hace commit porque el error que viene después descarta la transacción."""
    registrar(
        db,
        "login_rechazado",
        {"nombre_usuario": usuario.nombre_usuario, "motivo": motivo},
        usuario.id,
    )
    db.commit()


def _verificar_bloqueo(db: Session, usuario: Usuario) -> None:
    if usuario.bloqueado_hasta and usuario.bloqueado_hasta > ahora():
        segundos = (usuario.bloqueado_hasta - ahora()).total_seconds()
        minutos = max(1, int(segundos / 60) + (1 if segundos % 60 > 0 else 0))
        _registrar_ingreso_rechazado(db, usuario, "CUENTA_BLOQUEADA")
        raise ErrorNegocio(
            "CUENTA_BLOQUEADA",
            f"La cuenta está bloqueada. Intente en {minutos} minuto(s).",
            423,
            detalle={"minutosRestantes": minutos},
        )


def _crear_token_sesion(db: Session, usuario_id: int) -> str:
    token = secrets.token_hex(32)
    ahora_ = ahora()
    db.add(
        Sesion(
            token=token,
            usuario_id=usuario_id,
            creada_en=ahora_,
            ultima_actividad=ahora_,
            cerrada=False,
        )
    )
    return token


def _login_usuario(db: Session, nombre_usuario: str, contrasena: str) -> tuple[Usuario, str, Configuracion]:
    usuario = db.query(Usuario).filter(Usuario.nombre_usuario == nombre_usuario).with_for_update().first()

    if usuario is None:
        registrar(db, "login_fallido", {"nombre_usuario": nombre_usuario})
        db.commit()
        raise ErrorNegocio("CREDENCIALES_INVALIDAS", "Usuario o contraseña incorrectos.", 401)

    _verificar_bloqueo(db, usuario)

    if not usuario.activo:
        _registrar_ingreso_rechazado(db, usuario, "USUARIO_INACTIVO")
        raise ErrorNegocio(
            "USUARIO_INACTIVO",
            "Usuario inactivo, contacte a la jefatura del servicio.",
            403,
        )

    if not verificar_contrasena(usuario.hash_contrasena, contrasena):
        usuario.intentos_fallidos += 1
        if usuario.intentos_fallidos >= _INTENTOS_MAX:
            usuario.bloqueado_hasta = ahora() + timedelta(minutes=_BLOQUEO_MIN)
            usuario.intentos_fallidos = 0
            db.flush()
            registrar(db, "login_bloqueado", {"nombre_usuario": nombre_usuario}, usuario.id)
            db.commit()
            raise ErrorNegocio(
                "CUENTA_BLOQUEADA",
                f"La cuenta está bloqueada por {_BLOQUEO_MIN} minutos tras varios intentos fallidos.",
                423,
                detalle={"minutosRestantes": _BLOQUEO_MIN},
            )
        db.flush()
        registrar(db, "login_fallido", {"nombre_usuario": nombre_usuario}, usuario.id)
        db.commit()
        raise ErrorNegocio("CREDENCIALES_INVALIDAS", "Usuario o contraseña incorrectos.", 401)

    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    token = _crear_token_sesion(db, usuario.id)
    db.flush()
    registrar(db, "login_exitoso", {"nombre_usuario": nombre_usuario}, usuario.id)
    return usuario, token, obtener_config(db)


def _login_tarjeta(db: Session, id_tarjeta: str) -> tuple[Usuario, str, Configuracion]:
    usuario = db.query(Usuario).filter(Usuario.id_tarjeta == id_tarjeta).first()

    if usuario is None:
        registrar(db, "login_fallido_tarjeta", {"id_tarjeta": id_tarjeta})
        db.commit()
        raise ErrorNegocio(
            "TARJETA_NO_RECONOCIDA",
            "Tarjeta no reconocida. Intente de nuevo o ingrese con usuario y contraseña.",
            401,
        )

    _verificar_bloqueo(db, usuario)

    if not usuario.activo:
        _registrar_ingreso_rechazado(db, usuario, "USUARIO_INACTIVO")
        raise ErrorNegocio(
            "USUARIO_INACTIVO",
            "Usuario inactivo, contacte a la jefatura del servicio.",
            403,
        )

    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    token = _crear_token_sesion(db, usuario.id)
    db.flush()
    registrar(db, "login_exitoso_tarjeta", {"id_tarjeta": id_tarjeta}, usuario.id)
    return usuario, token, obtener_config(db)

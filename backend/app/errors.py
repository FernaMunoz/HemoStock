import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class ErrorNegocio(Exception):
    def __init__(
        self,
        codigo: str,
        mensaje: str,
        status: int,
        campo: str | None = None,
        detalle: dict | None = None,
    ) -> None:
        self.codigo = codigo
        self.mensaje = mensaje
        self.status = status
        self.campo = campo
        self.detalle = detalle


def _respuesta_error(
    codigo: str,
    mensaje: str,
    campo: str | None = None,
    status: int = 400,
    detalle: dict | None = None,
) -> JSONResponse:
    body: dict = {"error": codigo, "mensaje": mensaje}
    if campo is not None:
        body["campo"] = campo
    if detalle is not None:
        body["detalle"] = detalle
    return JSONResponse(status_code=status, content=body)


async def handler_error_negocio(request: Request, exc: ErrorNegocio) -> JSONResponse:
    return _respuesta_error(exc.codigo, exc.mensaje, exc.campo, exc.status, exc.detalle)


_MENSAJES_VALIDACION = {
    "missing": "Este campo es obligatorio.",
    "int_type": "Debe ser un número entero.",
    "int_parsing": "Debe ser un número entero.",
    "int_from_float": "Debe ser un número entero.",
    "less_than_equal": "El número es demasiado grande.",
}


def _mensaje_validacion(error: dict) -> str:
    """Mensaje en español para el usuario. Nunca muestra el texto técnico de Pydantic."""
    tipo = error.get("type", "")
    if tipo == "value_error":  # mensaje escrito en los validadores de los schemas
        return str(error["ctx"]["error"])
    if tipo == "string_too_long":
        return f"No puede superar los {error['ctx']['max_length']} caracteres."
    if tipo.startswith("date"):
        return "La fecha no es válida."
    return _MENSAJES_VALIDACION.get(tipo, "El dato enviado no es válido.")


async def handler_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    campo = None
    mensaje = "El dato enviado no es válido."
    if exc.errors():
        loc = exc.errors()[0].get("loc", ())
        # skip "body" prefix if present
        partes = [str(p) for p in loc if p != "body"]
        campo = partes[-1] if partes else None
        mensaje = _mensaje_validacion(exc.errors()[0])
    return _respuesta_error("DATO_INVALIDO", mensaje, campo, 400)


async def handler_error_interno(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error inesperado en %s %s: %s", request.method, request.url, exc)
    return _respuesta_error(
        "ERROR_INTERNO",
        "No se pudo guardar. Intente nuevamente.",
        status=500,
    )

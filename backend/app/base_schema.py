from datetime import datetime
from typing import Annotated, Any

from fastapi import Query
from pydantic import AfterValidator, BaseModel, ConfigDict, field_validator
from pydantic.alias_generators import to_camel

from app.reloj import ZONA

# PostgreSQL devuelve las horas en UTC; la API las entrega siempre en hora de Chile.
FechaHora = Annotated[datetime, AfterValidator(lambda valor: valor.astimezone(ZONA))]


def _sin_nulos(valor: Any) -> Any:
    """PostgreSQL no admite el carácter nulo en los textos."""
    if isinstance(valor, str) and "\x00" in valor:
        raise ValueError("El texto tiene caracteres no válidos.")
    return valor


# Parámetros de consulta comunes
TextoConsulta = Annotated[str, AfterValidator(_sin_nulos)]
Pagina = Annotated[int, Query(ge=1, le=1_000_000)]


class BaseSchema(BaseModel):
    """Schema base: serializa a camelCase en JSON, acepta snake_case en Python."""
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )

    @field_validator("*", mode="before")
    @classmethod
    def sin_caracteres_nulos(cls, v: Any) -> Any:
        return _sin_nulos(v)


class BaseSchemaORM(BaseSchema):
    """BaseSchema con soporte para leer desde objetos SQLAlchemy (from_attributes)."""
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

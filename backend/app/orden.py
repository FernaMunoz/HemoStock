"""Orden por columna de las tablas paginadas (SRS, sección 3.1.1)."""

from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy.orm import Query


def patron_orden(columnas: Iterable[str]) -> str:
    """Expresión que valida el parámetro `orden`: «columna», o «-columna» si es descendente."""
    return f"^-?({'|'.join(columnas)})$"


def ordenar(
    query: Query[Any], columnas: Mapping[str, Any], orden: str, *desempate: Any
) -> Query[Any]:
    """Ordena la consulta. Las filas sin el dato van siempre al final."""
    columna = columnas[orden.removeprefix("-")]
    sentido = columna.desc() if orden.startswith("-") else columna.asc()
    return query.order_by(sentido.nulls_last(), *desempate)

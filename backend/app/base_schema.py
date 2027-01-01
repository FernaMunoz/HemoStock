from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class BaseSchema(BaseModel):
    """Schema base: serializa a camelCase en JSON, acepta snake_case en Python."""
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


class BaseSchemaORM(BaseSchema):
    """BaseSchema con soporte para leer desde objetos SQLAlchemy (from_attributes)."""
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

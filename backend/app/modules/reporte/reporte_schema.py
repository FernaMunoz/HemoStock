from datetime import date

from app.base_schema import BaseSchema


class PeriodoReporte(BaseSchema):
    desde: date
    hasta: date


class IndicadoresReporte(BaseSchema):
    movimientos: int
    productos_bajo_minimo: int
    unidades_dadas_de_baja: int


class ProductoReporteResumen(BaseSchema):
    id: int
    nombre: str
    tipo: str
    unidad_medida: str


class ProductoReporte(BaseSchema):
    producto: ProductoReporteResumen
    entradas: int
    usos: int
    bajas: int
    consumo: int
    stock_actual: int
    stock_minimo: int | None


class ReporteConsumoOut(BaseSchema):
    periodo: PeriodoReporte
    indicadores: IndicadoresReporte
    productos: list[ProductoReporte]

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.errors import (
    ORIGENES_PERMITIDOS,
    ErrorNegocio,
    handler_error_interno,
    handler_error_negocio,
    handler_validation_error,
)
from app.jobs import detener_scheduler, iniciar_scheduler
from app.modules.alerta.alerta_router import router as alertas_router
from app.modules.auth.auth_router import router as auth_router
from app.modules.configuracion.configuracion_router import router as configuracion_router
from app.modules.inventario.inventario_router import router as inventario_router
from app.modules.movimiento.movimiento_router import router as movimientos_router
from app.modules.producto.producto_router import router as productos_router
from app.modules.reporte.reporte_router import router as reportes_router
from app.modules.usuario.usuario_router import router as usuarios_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    iniciar_scheduler()
    yield
    detener_scheduler()


app = FastAPI(title="HemoStock API", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENES_PERMITIDOS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(ErrorNegocio, handler_error_negocio)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, handler_validation_error)  # type: ignore[arg-type]
app.add_exception_handler(Exception, handler_error_interno)

app.include_router(auth_router, prefix="/api")
app.include_router(usuarios_router, prefix="/api")
app.include_router(productos_router, prefix="/api")
app.include_router(movimientos_router, prefix="/api")
app.include_router(inventario_router, prefix="/api")
app.include_router(alertas_router, prefix="/api")
app.include_router(configuracion_router, prefix="/api")
app.include_router(reportes_router, prefix="/api")

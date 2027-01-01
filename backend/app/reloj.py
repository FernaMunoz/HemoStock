"""
Reloj inyectable para toda la app.
En pruebas se fija con fijar_ahora() para simular fechas sin depender del día real.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Santiago")
_override: datetime | None = None


def ahora() -> datetime:
    return _override if _override is not None else datetime.now(ZONA)


def fijar_ahora(dt: datetime | None) -> None:
    global _override
    _override = dt

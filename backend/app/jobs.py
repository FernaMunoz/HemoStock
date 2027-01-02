import logging

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)
_scheduler = BackgroundScheduler(timezone="America/Santiago")


def _revisar_diaria() -> None:
    """Recalcula alertas para todos los productos activos y actualiza ultima_revision."""
    from app.db import SessionLocal
    from app.modules.alerta.alerta_service import _recalcular_para_producto
    from app.modules.configuracion.configuracion_model import Configuracion
    from app.modules.producto.producto_model import Producto
    from app.reloj import ahora

    db = SessionLocal()
    try:
        config = db.query(Configuracion).filter(Configuracion.id == 1).first()
        if config is None:
            logger.warning("Sin configuración, omitiendo revisión diaria")
            return
        plazo = config.plazo_aviso_dias
        productos = db.query(Producto).filter(Producto.activo == True).all()  # noqa: E712
        for producto in productos:
            _recalcular_para_producto(db, producto, plazo)
        config.ultima_revision = ahora().date()
        db.commit()
        logger.info("Revisión diaria completada: %d productos revisados", len(productos))
    except Exception:
        logger.exception("Error en la revisión diaria de alertas")
        db.rollback()
    finally:
        db.close()


def iniciar_scheduler() -> None:
    from app.config import settings

    if not settings.habilitar_scheduler:
        return

    from app.db import SessionLocal
    from app.modules.configuracion.configuracion_model import Configuracion
    from app.reloj import ahora

    db = SessionLocal()
    try:
        config = db.query(Configuracion).filter(Configuracion.id == 1).first()
        hora = config.hora_revision if config else None
    finally:
        db.close()

    hora_h = hora.hour if hora else 7
    hora_m = hora.minute if hora else 0

    _scheduler.add_job(
        _revisar_diaria,
        trigger="cron",
        hour=hora_h,
        minute=hora_m,
        id="revision_diaria",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("Scheduler iniciado, revisión diaria a las %02d:%02d", hora_h, hora_m)

    # Recuperación: ejecutar si hoy no se revisó y ya pasó la hora programada
    ahora_local = ahora()
    hoy = ahora_local.date()

    db2 = SessionLocal()
    try:
        config2 = db2.query(Configuracion).filter(Configuracion.id == 1).first()
        ultima = config2.ultima_revision if config2 else None
    finally:
        db2.close()

    hora_hoy = ahora_local.replace(hour=hora_h, minute=hora_m, second=0, microsecond=0)
    if (ultima is None or ultima < hoy) and ahora_local >= hora_hoy:
        logger.info("Ejecutando revisión de recuperación (última fue %s)", ultima)
        _revisar_diaria()


def reprogramar_revision(hora_revision: str) -> None:
    """Aplica la nueva hora (hh:mm) sin reiniciar la API (RF-11)."""
    if not _scheduler.running:
        return
    hora, minuto = (int(parte) for parte in hora_revision.split(":"))
    _scheduler.reschedule_job("revision_diaria", trigger="cron", hour=hora, minute=minuto)
    logger.info("Revisión diaria reprogramada a las %02d:%02d", hora, minuto)


def detener_scheduler() -> None:
    if _scheduler.running:
        _scheduler.shutdown(wait=False)

"""Servicio del calendario de entregas (HU018 y HU020).

En este sistema la "entrega" es el propio pedido: su campo ``date`` es la fecha
comprometida de entrega. Por eso el calendario no mantiene una tabla aparte, sino
que se calcula a partir de los pedidos y del tope diario global que la dueña
configura en HU019 (``ConfiguracionNegocio.tope_pedidos_diario``).

Funciones reutilizables:
- ``tope_diario``: tope de pedidos por día vigente.
- ``conteo_por_fecha``: pedidos programados por fecha (no cancelados).
- ``estado_capacidad``: ocupación de una fecha puntual (la usa también la alerta
  de HU020 al registrar o editar un pedido).
- ``obtener_calendario``: resumen por día para un rango.
"""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ConfiguracionNegocio, Pedido

# Rango máximo que se puede consultar de una vez (evita barridos enormes).
MAX_RANGO_DIAS = 92
# Tope usado mientras la dueña no configure uno (igual al valor por defecto de HU019).
TOPE_POR_DEFECTO = 35
# Estado que libera el cupo del día.
ESTADO_CANCELADO = "Cancelado"


class ReglaNegocioError(Exception):
    """Error de regla de negocio; el router lo traduce a un HTTP 4xx."""

    def __init__(self, mensaje: str, status: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status


def tope_diario(db: Session) -> int:
    """Tope de pedidos por día configurado por la dueña (HU019)."""
    config = db.scalar(select(ConfiguracionNegocio))
    return config.tope_pedidos_diario if config else TOPE_POR_DEFECTO


def conteo_por_fecha(db: Session, desde: date, hasta: date) -> dict[str, int]:
    """Pedidos no cancelados agrupados por fecha de entrega (clave en texto ISO).

    ``Pedido.date`` se guarda como texto ``YYYY-MM-DD`` (que ordena igual que la
    fecha), así que el rango se compara como texto, igual que en Compras.
    """
    filas = db.execute(
        select(Pedido.date, func.count(Pedido.id))
        .where(
            Pedido.date >= desde.isoformat(),
            Pedido.date <= hasta.isoformat(),
            Pedido.status != ESTADO_CANCELADO,
        )
        .group_by(Pedido.date)
    ).all()
    return {fecha: total for fecha, total in filas}


def _resumen_dia(fecha: date, tope: int, programadas: int) -> dict:
    """Arma el resumen de un día, encendiendo la alerta de capacidad (HU020)."""
    return {
        "fecha": fecha,
        "capacidad_maxima": tope,
        "entregas_programadas": programadas,
        "cupos_disponibles": max(tope - programadas, 0),
        # HU020: la alerta se activa al alcanzar o superar el tope del día.
        "alerta": programadas >= tope,
    }


def estado_capacidad(db: Session, fecha: date, tope: int | None = None) -> dict:
    """Ocupación de una fecha puntual; reutilizable para la alerta de HU020."""
    tope = tope_diario(db) if tope is None else tope
    programadas = (
        db.scalar(
            select(func.count(Pedido.id)).where(
                Pedido.date == fecha.isoformat(),
                Pedido.status != ESTADO_CANCELADO,
            )
        )
        or 0
    )
    return _resumen_dia(fecha, tope, programadas)


def obtener_calendario(db: Session, desde: date, hasta: date) -> list[dict]:
    """Resumen de ocupación por día entre ``desde`` y ``hasta`` (inclusive)."""
    if hasta < desde:
        raise ReglaNegocioError("'hasta' no puede ser anterior a 'desde'.")
    if (hasta - desde).days > MAX_RANGO_DIAS:
        raise ReglaNegocioError(f"El rango máximo es de {MAX_RANGO_DIAS} días.")

    tope = tope_diario(db)
    conteo = conteo_por_fecha(db, desde, hasta)
    return [
        _resumen_dia(f, tope, conteo.get(f.isoformat(), 0))
        for f in (desde + timedelta(days=i) for i in range((hasta - desde).days + 1))
    ]

from datetime import date, timedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CapacidadDia, Entrega, Pedido  # ajusta Pedido si se llama distinto

CAPACIDAD_POR_DEFECTO = 20
MAX_RANGO_DIAS = 62
UMBRAL_ALERTA = 0.8


class ReglaNegocioError(Exception):
    def __init__(self, mensaje: str, status: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status


def _capacidad(db: Session, fecha: date) -> int:
    fila = db.scalar(select(CapacidadDia).where(CapacidadDia.fecha == fecha))
    return fila.capacidad_maxima if fila else CAPACIDAD_POR_DEFECTO


def _ocupados(db: Session, fecha: date) -> int:
    return db.scalar(
        select(func.count(Entrega.id)).where(
            Entrega.fecha_entrega == fecha, Entrega.estado != "cancelada"
        )
    ) or 0


def obtener_calendario(db: Session, desde: date, hasta: date) -> list[dict]:
    if hasta < desde:
        raise ReglaNegocioError("'hasta' no puede ser anterior a 'desde'")
    if (hasta - desde).days > MAX_RANGO_DIAS:
        raise ReglaNegocioError(f"El rango máximo es de {MAX_RANGO_DIAS} días")

    conteo = dict(
        db.execute(
            select(Entrega.fecha_entrega, func.count(Entrega.id))
            .where(
                Entrega.fecha_entrega.between(desde, hasta),
                Entrega.estado != "cancelada",
            )
            .group_by(Entrega.fecha_entrega)
        ).all()
    )
    capacidades = {
        c.fecha: c.capacidad_maxima
        for c in db.scalars(
            select(CapacidadDia).where(CapacidadDia.fecha.between(desde, hasta))
        )
    }

    dias = []
    for i in range((hasta - desde).days + 1):
        f = desde + timedelta(days=i)
        cap = capacidades.get(f, CAPACIDAD_POR_DEFECTO)
        usados = conteo.get(f, 0)
        dias.append({
            "fecha": f,
            "capacidad_maxima": cap,
            "entregas_programadas": usados,
            "cupos_disponibles": max(cap - usados, 0),
        })
    return dias


def programar_entrega(db: Session, pedido_id: int, fecha: date) -> Entrega:
    if fecha < date.today():
        raise ReglaNegocioError("No se puede programar una entrega en una fecha pasada")
    if not db.get(Pedido, pedido_id):
        raise ReglaNegocioError("El pedido no existe", 404)
    if db.scalar(select(Entrega).where(Entrega.pedido_id == pedido_id)):
        raise ReglaNegocioError("El pedido ya tiene una entrega programada", 409)
    if _ocupados(db, fecha) >= _capacidad(db, fecha):
        raise ReglaNegocioError("No hay capacidad disponible para esa fecha", 409)

    entrega = Entrega(pedido_id=pedido_id, fecha_entrega=fecha)
    db.add(entrega)
    db.commit()
    db.refresh(entrega)
    return entrega


def definir_capacidad(db: Session, fecha: date, capacidad: int) -> CapacidadDia:
    if _ocupados(db, fecha) > capacidad:
        raise ReglaNegocioError(
            "La capacidad no puede ser menor a las entregas ya programadas", 409
        )
    fila = db.scalar(select(CapacidadDia).where(CapacidadDia.fecha == fecha))
    if fila:
        fila.capacidad_maxima = capacidad
    else:
        fila = CapacidadDia(fecha=fecha, capacidad_maxima=capacidad)
        db.add(fila)
    db.commit()
    db.refresh(fila)
    return fila


# ---------- HU020: alertas de capacidad ----------

def estado_capacidad(db: Session, fecha: date) -> dict:
    cap = _capacidad(db, fecha)
    usados = _ocupados(db, fecha)
    return {
        "fecha": fecha,
        "capacidad_maxima": cap,
        "entregas_programadas": usados,
        "cupos_disponibles": max(cap - usados, 0),
        "capacidad_alcanzada": usados >= cap,
        "porcentaje_ocupacion": round(usados / cap * 100, 1) if cap else 100.0,
    }


def listar_alertas(
    db: Session, desde: date, hasta: date, umbral: float = UMBRAL_ALERTA
) -> list[dict]:
    alertas = []
    for dia in obtener_calendario(db, desde, hasta):
        cap, usados = dia["capacidad_maxima"], dia["entregas_programadas"]
        ocupacion = usados / cap if cap else 1.0
        if ocupacion >= umbral:
            alertas.append({
                **dia,
                "porcentaje_ocupacion": round(ocupacion * 100, 1),
                "nivel": "alcanzada" if usados >= cap else "cercana",
            })
    return alertas

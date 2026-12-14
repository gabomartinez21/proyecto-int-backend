from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

# ADAPTAR: Pedido, PedidoItem e Insumo.cost son nombres que no pude ver en tu models.py
from app.models import (
    CapacidadDia, Entrega, Insumo, Merma, Pedido, PedidoItem, Producto, RecetaItem,
)

CAPACIDAD_POR_DEFECTO = 20
MAX_RANGO_DIAS = 62
UMBRAL_ALERTA = 0.8


class ReglaNegocioError(Exception):
    def __init__(self, mensaje: str, status: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status


# =====================================================================
# HU018: Calendario de entregas
# =====================================================================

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


# =====================================================================
# HU020: Alerta de capacidad diaria alcanzada
# =====================================================================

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


# =====================================================================
# HU026: Dashboard ejecutivo de rentabilidad y mermas
# =====================================================================

def _pct(parte: float, total: float) -> float:
    return round(parte / total * 100, 2) if total else 0.0


def _unidades_vendidas(db: Session, desde: date, hasta: date) -> dict[int, float]:
    filas = db.execute(
        select(PedidoItem.producto_id, func.sum(PedidoItem.quantity))
        .join(Pedido, Pedido.id == PedidoItem.pedido_id)
        .where(func.date(Pedido.created_at).between(desde, hasta))
        .group_by(PedidoItem.producto_id)
    ).all()
    return {pid: float(q or 0) for pid, q in filas}


def _costo_receta_por_producto(db: Session) -> dict[int, float]:
    filas = db.execute(
        select(RecetaItem.producto_id, func.sum(RecetaItem.quantity * Insumo.cost))
        .join(Insumo, Insumo.id == RecetaItem.insumo_id)
        .group_by(RecetaItem.producto_id)
    ).all()
    return {pid: float(c or 0) for pid, c in filas}


def _mermas(db: Session, desde: date, hasta: date) -> list[dict]:
    filas = db.execute(
        select(
            Insumo.id,
            Insumo.name,
            func.sum(Merma.quantity),
            func.sum(Merma.quantity * Insumo.cost),
        )
        .join(Insumo, Insumo.id == Merma.insumo_id)
        .where(Merma.fecha.between(desde, hasta))
        .group_by(Insumo.id, Insumo.name)
        .order_by(func.sum(Merma.quantity * Insumo.cost).desc())
    ).all()
    return [
        {
            "insumo_id": i,
            "insumo": n,
            "cantidad": float(q or 0),
            "costo": round(float(c or 0), 2),
        }
        for i, n, q, c in filas
    ]


def registrar_merma(
    db: Session, insumo_id: int, cantidad: float, fecha: date | None, motivo: str
) -> Merma:
    if not db.get(Insumo, insumo_id):
        raise ReglaNegocioError("El insumo no existe", 404)
    merma = Merma(
        insumo_id=insumo_id, quantity=cantidad, fecha=fecha or date.today(), motivo=motivo
    )
    db.add(merma)
    db.commit()
    db.refresh(merma)
    return merma


def obtener_dashboard(db: Session, desde: date, hasta: date) -> dict:
    if hasta < desde:
        raise ReglaNegocioError("'hasta' no puede ser anterior a 'desde'")

    vendidas = _unidades_vendidas(db, desde, hasta)
    costos = _costo_receta_por_producto(db)
    productos = []
    for p in db.scalars(select(Producto).where(Producto.id.in_(list(vendidas)))):
        unidades = vendidas[p.id]
        ingresos = unidades * p.price
        costo = unidades * costos.get(p.id, 0.0)
        productos.append({
            "producto_id": p.id,
            "nombre": p.name,
            "unidades_vendidas": unidades,
            "ingresos": round(ingresos, 2),
            "costo": round(costo, 2),
            "utilidad": round(ingresos - costo, 2),
            "margen_pct": _pct(ingresos - costo, ingresos),
        })
    productos.sort(key=lambda x: x["utilidad"], reverse=True)

    mermas = _mermas(db, desde, hasta)
    ingresos = sum(p["ingresos"] for p in productos)
    costo_ventas = sum(p["costo"] for p in productos)
    costo_mermas = sum(m["costo"] for m in mermas)
    utilidad_bruta = ingresos - costo_ventas
    utilidad_neta = utilidad_bruta - costo_mermas

    return {
        "desde": desde,
        "hasta": hasta,
        "ingresos": round(ingresos, 2),
        "costo_ventas": round(costo_ventas, 2),
        "utilidad_bruta": round(utilidad_bruta, 2),
        "costo_mermas": round(costo_mermas, 2),
        "utilidad_neta": round(utilidad_neta, 2),
        "margen_neto_pct": _pct(utilidad_neta, ingresos),
        "productos": productos,
        "mermas": mermas,
    }

"""Servicio del dashboard ejecutivo de rentabilidad y mermas (HU026).

Calcula, para un rango de fechas, los ingresos de los pedidos entregados, el
costo estimado de los insumos consumidos, la utilidad bruta y el valor de las
mermas registradas. Son funciones de solo lectura y reutilizables.

Distinción entre lo comprobado y lo estimado (la pide la rúbrica):
- Ingresos: suma de precio x cantidad de los pedidos en estado "Entregado".
  Es un dato COMPROBADO: cada línea guarda el precio al que se vendió.
- Costo de insumos: receta x cantidad de esos pedidos, valorizada al costo
  ACTUAL de cada insumo. Es una ESTIMACIÓN (el costo pudo variar desde que se
  preparó el pedido); el modelo no versiona el costo histórico.
- Merma: salidas de stock registradas a mano (no las de preparación de pedidos),
  valorizadas al costo actual del insumo.
"""
from collections import defaultdict
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Insumo, MovimientoStock, Pedido
from app.stock import necesidades

ESTADO_ENTREGADO = "Entregado"
# Prefijo de las salidas automáticas al preparar un pedido: son consumo, no merma.
NOTA_PREPARACION = "Preparación de pedido"
MAX_FILAS_DETALLE = 5


def resumen(db: Session, desde: date, hasta: date) -> dict:
    """Arma el resumen de rentabilidad y mermas del rango [desde, hasta]."""
    inicio, fin = desde.isoformat(), hasta.isoformat()
    costos = {i.id: i.cost for i in db.scalars(select(Insumo))}

    pedidos = db.scalars(
        select(Pedido)
        .options(selectinload(Pedido.items))
        .where(
            Pedido.status == ESTADO_ENTREGADO,
            Pedido.date >= inicio,
            Pedido.date <= fin,
        )
    ).all()

    ingresos_dia: dict[str, float] = defaultdict(float)
    costo_dia: dict[str, float] = defaultdict(float)
    por_producto: dict[str, dict] = {}
    ingresos_total = costo_total = 0.0
    unidades_total = 0

    for pedido in pedidos:
        ingreso = sum(it.price * it.quantity for it in pedido.items)
        # Costo del pedido: insumos que consume su receta, al costo actual.
        costo = sum(
            cantidad * costos.get(insumo_id, 0.0)
            for insumo_id, cantidad in necesidades(pedido.items).items()
        )
        ingresos_total += ingreso
        costo_total += costo
        ingresos_dia[pedido.date] += ingreso
        costo_dia[pedido.date] += costo
        for it in pedido.items:
            unidades_total += it.quantity
            acc = por_producto.setdefault(
                it.product_id,
                {"producto_id": it.product_id, "name": it.name, "unidades": 0, "ingresos": 0.0},
            )
            acc["unidades"] += it.quantity
            acc["ingresos"] = round(acc["ingresos"] + it.price * it.quantity, 2)

    serie = [
        {
            "fecha": date.fromisoformat(f),
            "ingresos": round(ingresos_dia[f], 2),
            "costo": round(costo_dia.get(f, 0.0), 2),
            "utilidad": round(ingresos_dia[f] - costo_dia.get(f, 0.0), 2),
        }
        for f in sorted(set(ingresos_dia) | set(costo_dia))
    ]
    top_productos = sorted(por_producto.values(), key=lambda p: p["ingresos"], reverse=True)[
        :MAX_FILAS_DETALLE
    ]
    mermas = _mermas_por_insumo(db, desde, hasta, costos)

    entregados = len(pedidos)
    utilidad = round(ingresos_total - costo_total, 2)
    return {
        "desde": desde,
        "hasta": hasta,
        "ingresos": round(ingresos_total, 2),
        "pedidos_entregados": entregados,
        "ticket_promedio": round(ingresos_total / entregados, 2) if entregados else 0.0,
        "unidades_vendidas": unidades_total,
        "costo_insumos_estimado": round(costo_total, 2),
        "utilidad_bruta_estimada": utilidad,
        "margen_pct": round(utilidad / ingresos_total * 100, 1) if ingresos_total else 0.0,
        "merma_valorizada": round(sum(m["costo"] for m in mermas), 2),
        "serie": serie,
        "top_productos": top_productos,
        "mermas_por_insumo": mermas,
    }


def _mermas_por_insumo(db: Session, desde: date, hasta: date, costos: dict[int, float]) -> list[dict]:
    """Salidas manuales (no de preparación) del rango, agrupadas y valorizadas.

    El filtro por día se hace en Python a partir de ``MovimientoStock.date`` para
    no depender del dialecto (SQLite en tests, PostgreSQL en producción).
    """
    insumos = {i.id: i for i in db.scalars(select(Insumo))}
    acumulado: dict[int, dict] = {}
    movimientos = db.scalars(select(MovimientoStock).where(MovimientoStock.quantity < 0))
    for m in movimientos:
        if m.note.startswith(NOTA_PREPARACION):
            continue  # consumo de producción, no es merma
        if isinstance(m.date, datetime):
            dt = m.date if m.date.tzinfo is not None else m.date.replace(tzinfo=timezone.utc)
            dia = dt.astimezone().date()
        else:
            dia = m.date
        if dia < desde or dia > hasta:
            continue
        cantidad = abs(m.quantity)
        insumo = insumos.get(m.insumo_id)
        fila = acumulado.setdefault(
            m.insumo_id,
            {
                "insumo_id": m.insumo_id,
                "name": insumo.name if insumo else m.ingredient,
                "unit": insumo.unit.value if insumo else m.unit,
                "cantidad": 0.0,
                "costo": 0.0,
            },
        )
        fila["cantidad"] = round(fila["cantidad"] + cantidad, 6)
        fila["costo"] = round(fila["costo"] + cantidad * costos.get(m.insumo_id, 0.0), 2)
    return sorted(acumulado.values(), key=lambda x: x["costo"], reverse=True)[:MAX_FILAS_DETALLE]
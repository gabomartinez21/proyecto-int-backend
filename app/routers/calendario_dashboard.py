from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.deps import get_db  # ADAPTAR: mira si get_db está en deps.py o en database.py
from app import schemas
from app.services import calendario_dashboard as svc

router = APIRouter(tags=["Calendario de entregas y Dashboard"])


def _http(e: svc.ReglaNegocioError) -> HTTPException:
    return HTTPException(status_code=e.status, detail=e.mensaje)


# ---------- HU018: calendario de entregas ----------

@router.get("/entregas/calendario", response_model=list[schemas.DiaCalendario])
def calendario(desde: date, hasta: date, db: Session = Depends(get_db)):
    try:
        return svc.obtener_calendario(db, desde, hasta)
    except svc.ReglaNegocioError as e:
        raise _http(e)


@router.post("/entregas", response_model=schemas.EntregaOut, status_code=201)
def programar(datos: schemas.EntregaCreate, db: Session = Depends(get_db)):
    try:
        return svc.programar_entrega(db, datos.pedido_id, datos.fecha_entrega)
    except svc.ReglaNegocioError as e:
        raise _http(e)


@router.put("/entregas/capacidad")
def definir_capacidad(datos: schemas.CapacidadIn, db: Session = Depends(get_db)):
    try:
        fila = svc.definir_capacidad(db, datos.fecha, datos.capacidad_maxima)
        return {"fecha": fila.fecha, "capacidad_maxima": fila.capacidad_maxima}
    except svc.ReglaNegocioError as e:
        raise _http(e)


# ---------- HU020: alertas de capacidad ----------

@router.get("/entregas/capacidad/{fecha}", response_model=schemas.EstadoCapacidad)
def estado_capacidad(fecha: date, db: Session = Depends(get_db)):
    return svc.estado_capacidad(db, fecha)


@router.get("/entregas/alertas", response_model=list[schemas.AlertaCapacidad])
def alertas(desde: date, hasta: date, umbral: float = 0.8, db: Session = Depends(get_db)):
    try:
        return svc.listar_alertas(db, desde, hasta, umbral)
    except svc.ReglaNegocioError as e:
        raise _http(e)


# ---------- HU026: dashboard de rentabilidad y mermas ----------

@router.get("/dashboard/rentabilidad", response_model=schemas.DashboardOut)
def rentabilidad(desde: date, hasta: date, db: Session = Depends(get_db)):
    try:
        return svc.obtener_dashboard(db, desde, hasta)
    except svc.ReglaNegocioError as e:
        raise _http(e)


@router.post("/mermas", status_code=201)
def registrar_merma(datos: schemas.MermaCreate, db: Session = Depends(get_db)):
    try:
        m = svc.registrar_merma(db, datos.insumo_id, datos.cantidad, datos.fecha, datos.motivo)
        return {"id": m.id, "insumo_id": m.insumo_id, "cantidad": m.quantity, "fecha": m.fecha}
    except svc.ReglaNegocioError as e:
        raise _http(e)

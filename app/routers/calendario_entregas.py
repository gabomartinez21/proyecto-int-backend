from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db  # ajusta al nombre real de tu dependencia
from app import schemas
from app.services import calendario_entregas as svc

router = APIRouter(prefix="/entregas", tags=["Calendario de entregas"])


def _http(e: svc.ReglaNegocioError) -> HTTPException:
    return HTTPException(status_code=e.status, detail=e.mensaje)


@router.get("/calendario", response_model=list[schemas.DiaCalendario])
def calendario(desde: date, hasta: date, db: Session = Depends(get_db)):
    try:
        return svc.obtener_calendario(db, desde, hasta)
    except svc.ReglaNegocioError as e:
        raise _http(e)


@router.post("", response_model=schemas.EntregaOut, status_code=201)
def programar(datos: schemas.EntregaCreate, db: Session = Depends(get_db)):
    try:
        return svc.programar_entrega(db, datos.pedido_id, datos.fecha_entrega)
    except svc.ReglaNegocioError as e:
        raise _http(e)


@router.put("/capacidad")
def capacidad(datos: schemas.CapacidadIn, db: Session = Depends(get_db)):
    try:
        fila = svc.definir_capacidad(db, datos.fecha, datos.capacidad_maxima)
        return {"fecha": fila.fecha, "capacidad_maxima": fila.capacidad_maxima}
    except svc.ReglaNegocioError as e:
        raise _http(e)

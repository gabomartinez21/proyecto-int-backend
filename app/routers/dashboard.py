from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_owner
from app.models import User
from app.schemas import DashboardResumen
from app.services import dashboard as svc

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

# Ventana por defecto cuando no se indican fechas: últimos 30 días.
DIAS_POR_DEFECTO = 29


@router.get("/resumen", response_model=DashboardResumen)
def resumen_rentabilidad(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_owner)],
    desde: Annotated[date | None, Query()] = None,
    hasta: Annotated[date | None, Query()] = None,
):
    """HU026: resumen de rentabilidad y mermas del negocio (solo la dueña)."""
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=DIAS_POR_DEFECTO)
    if hasta < desde:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="'hasta' no puede ser anterior a 'desde'.",
        )
    return svc.resumen(db, desde, hasta)

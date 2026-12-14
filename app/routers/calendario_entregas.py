from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import DiaCalendario
from app.services import calendario_entregas as calendario

router = APIRouter(prefix="/api/calendario", tags=["calendario"])


@router.get("", response_model=list[DiaCalendario])
def ver_calendario(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    desde: Annotated[date, Query()],
    hasta: Annotated[date, Query()],
):
    """HU018/HU020: ocupación de entregas por día, con alerta al llegar al tope."""
    try:
        return calendario.obtener_calendario(db, desde, hasta)
    except calendario.ReglaNegocioError as e:
        raise HTTPException(status_code=e.status, detail=e.mensaje)

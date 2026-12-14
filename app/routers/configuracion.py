from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_owner
from app.models import ConfiguracionNegocio, User
from app.schemas import TopeDiarioConfig

router = APIRouter(prefix="/api/configuracion", tags=["configuracion"])


@router.get("/tope-diario", response_model=TopeDiarioConfig)
def obtener_tope_diario(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
):
    """HU019: Devuelve el tope diario configurado (por defecto 35)."""
    config = db.scalar(select(ConfiguracionNegocio))
    return TopeDiarioConfig(tope_pedidos_diario=config.tope_pedidos_diario if config else 35)


@router.put("/tope-diario", response_model=TopeDiarioConfig)
def actualizar_tope_diario(
    payload: TopeDiarioConfig,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_owner)],
):
    """HU019: Actualiza el tope diario de pedidos (solo Dueña)."""
    config = db.scalar(select(ConfiguracionNegocio))
    if not config:
        config = ConfiguracionNegocio(tope_pedidos_diario=payload.tope_pedidos_diario)
        db.add(config)
    else:
        config.tope_pedidos_diario = payload.tope_pedidos_diario
    db.commit()
    db.refresh(config)
    return TopeDiarioConfig(tope_pedidos_diario=config.tope_pedidos_diario)
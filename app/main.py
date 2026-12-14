from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401
from app.core.config import settings
from app.database import Base, engine
from app.migrations import migrate
from app.routers import (
    auth,
    calendario_entregas,
    compras,
    configuracion,
    dashboard,
    insumos,
    pedidos,
    productos,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    migrate(engine)
    yield


app = FastAPI(title="Consolidador de Pedidos e Insumos", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(insumos.router)
app.include_router(pedidos.router)
app.include_router(productos.router)
app.include_router(compras.router)
app.include_router(configuracion.router)
app.include_router(calendario_entregas.router)
app.include_router(dashboard.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
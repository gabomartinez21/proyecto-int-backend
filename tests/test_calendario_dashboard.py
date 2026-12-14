from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, Entrega
from app.services import calendario_dashboard as svc


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        yield s


# ---------- HU018 ----------

def test_calendario_devuelve_un_dia_por_fecha(db):
    hoy = date.today()
    dias = svc.obtener_calendario(db, hoy, hoy + timedelta(days=2))
    assert len(dias) == 3
    assert dias[0]["cupos_disponibles"] == svc.CAPACIDAD_POR_DEFECTO


def test_rango_invalido(db):
    hoy = date.today()
    with pytest.raises(svc.ReglaNegocioError):
        svc.obtener_calendario(db, hoy, hoy - timedelta(days=1))


def test_cupos_se_descuentan(db):
    hoy = date.today()
    db.add(Entrega(pedido_id=1, fecha_entrega=hoy))
    db.commit()
    dia = svc.obtener_calendario(db, hoy, hoy)[0]
    assert dia["entregas_programadas"] == 1
    assert dia["cupos_disponibles"] == svc.CAPACIDAD_POR_DEFECTO - 1


def test_no_baja_capacidad_bajo_lo_programado(db):
    hoy = date.today()
    db.add_all([Entrega(pedido_id=1, fecha_entrega=hoy), Entrega(pedido_id=2, fecha_entrega=hoy)])
    db.commit()
    with pytest.raises(svc.ReglaNegocioError):
        svc.definir_capacidad(db, hoy, 1)


# ---------- HU020 ----------

def test_alerta_cuando_se_alcanza_capacidad(db):
    hoy = date.today()
    svc.definir_capacidad(db, hoy, 2)
    db.add_all([Entrega(pedido_id=1, fecha_entrega=hoy), Entrega(pedido_id=2, fecha_entrega=hoy)])
    db.commit()
    assert svc.estado_capacidad(db, hoy)["capacidad_alcanzada"] is True
    assert svc.listar_alertas(db, hoy, hoy)[0]["nivel"] == "alcanzada"


def test_sin_alertas_si_hay_cupo(db):
    hoy = date.today()
    assert svc.listar_alertas(db, hoy, hoy) == []


# ---------- HU026 ----------

def test_pct_con_total_cero():
    assert svc._pct(10, 0) == 0.0


def test_pct_normal():
    assert svc._pct(25, 100) == 25.0


def test_dashboard_rango_invalido(db):
    hoy = date.today()
    with pytest.raises(svc.ReglaNegocioError):
        svc.obtener_dashboard(db, hoy, hoy - timedelta(days=1))


def test_dashboard_vacio(db):
    hoy = date.today()
    r = svc.obtener_dashboard(db, hoy, hoy)
    assert r["ingresos"] == 0 and r["productos"] == [] and r["mermas"] == []

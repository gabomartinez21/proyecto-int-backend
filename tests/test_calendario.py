from datetime import date, timedelta

from tests.test_pedidos import catalogo, crear_pedido, employee_headers, owner_headers  # noqa: F401


def _rango(dias_atras=0, dias_adelante=6):
    hoy = date.today()
    return (hoy - timedelta(days=dias_atras)).isoformat(), (hoy + timedelta(days=dias_adelante)).isoformat()


def test_calendario_requiere_sesion(client):
    desde, hasta = _rango()
    assert client.get(f"/api/calendario?desde={desde}&hasta={hasta}").status_code == 401


def test_calendario_cuenta_pedidos_por_dia(client, employee_headers, catalogo):
    crear_pedido(client, employee_headers, catalogo["torta"]["id"], quantity=1)
    crear_pedido(client, employee_headers, catalogo["torta"]["id"], quantity=1)
    desde, hasta = _rango()
    res = client.get(f"/api/calendario?desde={desde}&hasta={hasta}", headers=employee_headers)
    assert res.status_code == 200, res.text
    dias = {d["fecha"]: d for d in res.json()}
    hoy = date.today().isoformat()
    assert dias[hoy]["entregas_programadas"] == 2
    assert dias[hoy]["capacidad_maxima"] == 35  # tope por defecto (HU019)
    assert dias[hoy]["cupos_disponibles"] == 33
    assert dias[hoy]["alerta"] is False


def test_calendario_enciende_alerta_al_llegar_al_tope(client, employee_headers, owner_headers, catalogo):
    # La dueña baja el tope a 1; el segundo pedido del día debe disparar la alerta (HU020).
    assert client.put(
        "/api/configuracion/tope-diario", json={"tope_pedidos_diario": 1}, headers=owner_headers
    ).status_code == 200
    crear_pedido(client, employee_headers, catalogo["torta"]["id"], quantity=1)
    desde, hasta = _rango()
    hoy = date.today().isoformat()
    dia = next(d for d in client.get(f"/api/calendario?desde={desde}&hasta={hasta}", headers=employee_headers).json() if d["fecha"] == hoy)
    assert (dia["entregas_programadas"], dia["cupos_disponibles"], dia["alerta"]) == (1, 0, True)


def test_calendario_rechaza_rango_invalido(client, employee_headers):
    assert client.get("/api/calendario?desde=2030-01-10&hasta=2030-01-01", headers=employee_headers).status_code == 400

from tests.test_pedidos import cambiar_estado, catalogo, crear_pedido, employee_headers, owner_headers  # noqa: F401


def entregar_pedido(client, headers, product_id, quantity=1):
    """Lleva un pedido de Pendiente de pago hasta Entregado."""
    pedido = crear_pedido(client, headers, product_id, quantity)
    assert cambiar_estado(client, headers, pedido["id"], "Confirmado").status_code == 200
    for estado in ("En preparación", "Listo para entrega", "Entregado"):
        res = cambiar_estado(client, headers, pedido["id"], estado)
        assert res.status_code == 200, res.text
    return pedido


def test_resumen_es_solo_de_la_duena(client, employee_headers):
    assert client.get("/api/dashboard/resumen", headers=employee_headers).status_code == 403


def test_resumen_calcula_ingresos_costo_y_utilidad(client, employee_headers, owner_headers, catalogo):
    entregar_pedido(client, employee_headers, catalogo["torta"]["id"], quantity=1)
    data = client.get("/api/dashboard/resumen", headers=owner_headers).json()
    assert data["pedidos_entregados"] == 1
    assert data["ingresos"] == 50            # precio 50 x 1 (comprobado)
    assert data["costo_insumos_estimado"] == 8   # 2 kg x S/ 4
    assert data["utilidad_bruta_estimada"] == 42
    assert data["unidades_vendidas"] == 1
    assert data["top_productos"][0]["name"] == "Torta"
    assert data["top_productos"][0]["ingresos"] == 50


def test_resumen_valoriza_la_merma(client, owner_headers, catalogo):
    harina_id = catalogo["harina"]["id"]
    res = client.post(
        f"/api/insumos/{harina_id}/stock",
        json={"kind": "salida", "quantity": 1, "note": "Merma por vencimiento"},
        headers=owner_headers,
    )
    assert res.status_code == 200, res.text
    data = client.get("/api/dashboard/resumen", headers=owner_headers).json()
    assert data["merma_valorizada"] == 4
    assert data["mermas_por_insumo"][0]["name"] == "Harina"
    assert data["mermas_por_insumo"][0]["costo"] == 4


def test_resumen_rechaza_rango_invalido(client, owner_headers):
    assert client.get(
        "/api/dashboard/resumen?desde=2030-01-10&hasta=2030-01-01", headers=owner_headers
    ).status_code == 400

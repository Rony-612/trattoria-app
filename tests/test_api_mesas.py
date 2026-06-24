"""
Tests de la API HTTP sobre mesas: ocupar, liberar, reservar, cancelar
reserva y cambiar a balcón. Usan el test_client de Flask directamente
contra los endpoints reales (no llaman a los servicios a mano), para
validar también el manejo de errores HTTP y el formato JSON.
"""

from app.models import Mesa


def _id_de_mesa(app, numero):
    with app.app_context():
        return Mesa.query.filter_by(numero=numero).first().id


def test_ocupar_mesa_libre_devuelve_200_y_estado_ocupado(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)

    resp = client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Familia Hernandez", "num_personas": 3},
    )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["estado"] == "ocupada"
    assert data["cliente_nombre"] == "Familia Hernandez"
    assert data["mesero_nombre"] == "Ana"  # primer turno del ciclo FIFO


def test_ocupar_mesa_sin_body_devuelve_400(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)

    resp = client_con_datos.post(f"/api/mesa/{mesa_id}/ocupar", json={})

    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_ocupar_mesa_inexistente_devuelve_404(client_con_datos):
    resp = client_con_datos.post(
        "/api/mesa/9999/ocupar",
        json={"cliente_nombre": "X", "num_personas": 2},
    )
    assert resp.status_code == 404


def test_ocupar_mesa_ya_ocupada_devuelve_409(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Grupo A", "num_personas": 2},
    )

    resp = client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Grupo B", "num_personas": 2},
    )

    assert resp.status_code == 409


def test_liberar_mesa_normal_sin_espera_no_sugiere_nada(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Grupo A", "num_personas": 2},
    )

    resp = client_con_datos.post(f"/api/mesa/{mesa_id}/liberar", json={})

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["mesa"]["estado"] == "libre"
    assert data["sugerencia"]["fuente"] is None


def test_liberar_mesa_normal_con_espera_sugiere_espera(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Grupo A", "num_personas": 2},
    )
    client_con_datos.post(
        "/api/espera", json={"nombre_grupo": "Grupo B", "num_personas": 4}
    )

    resp = client_con_datos.post(f"/api/mesa/{mesa_id}/liberar", json={})

    data = resp.get_json()
    assert data["sugerencia"]["fuente"] == "espera"
    assert data["sugerencia"]["sugerencia"]["nombre_grupo"] == "Grupo B"


def test_liberar_balcon_con_candidato_en_fila_sugiere_candidato_balcon(
    client_con_datos, app_con_datos
):
    mesa_normal_id = _id_de_mesa(app_con_datos, 31)
    mesa_balcon_id = _id_de_mesa(app_con_datos, 20)

    # Sienta a un grupo en mesa normal -> entra automático a la fila de balcón
    client_con_datos.post(
        f"/api/mesa/{mesa_normal_id}/ocupar",
        json={"cliente_nombre": "Familia Torres", "num_personas": 3},
    )
    # Ocupa el balcón con otro grupo y luego lo libera
    client_con_datos.post(
        f"/api/mesa/{mesa_balcon_id}/ocupar",
        json={"cliente_nombre": "Grupo balcon", "num_personas": 2},
    )

    resp = client_con_datos.post(f"/api/mesa/{mesa_balcon_id}/liberar", json={})

    data = resp.get_json()
    assert data["sugerencia"]["fuente"] == "candidato_balcon"
    assert data["sugerencia"]["sugerencia"]["mesa_id"] == mesa_normal_id


def test_reservar_y_cancelar_reserva(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 32)

    resp = client_con_datos.post(
        f"/api/mesa/{mesa_id}/reservar",
        json={"cliente_nombre": "Sr. Gomez", "num_personas": 4},
    )
    assert resp.status_code == 200
    assert resp.get_json()["estado"] == "reservada"

    resp2 = client_con_datos.post(f"/api/mesa/{mesa_id}/cancelar-reserva")
    assert resp2.status_code == 200
    assert resp2.get_json()["estado"] == "libre"


def test_confirmar_llegada_pasa_reserva_a_ocupada(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 32)

    client_con_datos.post(
        f"/api/mesa/{mesa_id}/reservar",
        json={"cliente_nombre": "Sr. Gomez", "num_personas": 4},
    )

    resp = client_con_datos.post(f"/api/mesa/{mesa_id}/confirmar-llegada", json={})

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["estado"] == "ocupada"
    assert data["cliente_nombre"] == "Sr. Gomez"
    assert data["mesero_nombre"] is not None


def test_ocupar_mesa_unida_via_api_ocupa_ambas(client_con_datos, app_con_datos):
    mesa31_id = _id_de_mesa(app_con_datos, 31)
    mesa32_id = _id_de_mesa(app_con_datos, 32)

    client_con_datos.post(
        "/api/mesas-unidas/unir", json={"mesa_ids": [mesa31_id, mesa32_id]}
    )
    client_con_datos.post(
        f"/api/mesa/{mesa31_id}/ocupar",
        json={"cliente_nombre": "Familia Grande", "num_personas": 8},
    )

    estado = client_con_datos.get("/api/estado").get_json()
    mesa32 = next(m for m in estado["mesas"] if m["id"] == mesa32_id)
    assert mesa32["estado"] == "ocupada"
    assert mesa32["cliente_nombre"] == "Familia Grande"


def test_unir_grupo_de_tres_mesas_via_api(client_con_datos, app_con_datos):
    mesa31_id = _id_de_mesa(app_con_datos, 31)
    mesa32_id = _id_de_mesa(app_con_datos, 32)
    mesa33_id = _id_de_mesa(app_con_datos, 33)

    resp = client_con_datos.post(
        "/api/mesas-unidas/unir", json={"mesa_ids": [mesa31_id, mesa32_id, mesa33_id]}
    )
    assert resp.status_code == 201
    grupo = resp.get_json()
    assert set(grupo["mesa_ids"]) == {mesa31_id, mesa32_id, mesa33_id}

    client_con_datos.post(
        f"/api/mesa/{mesa32_id}/ocupar",
        json={"cliente_nombre": "Cumpleaños", "num_personas": 12},
    )

    estado = client_con_datos.get("/api/estado").get_json()
    for mid in (mesa31_id, mesa32_id, mesa33_id):
        mesa = next(m for m in estado["mesas"] if m["id"] == mid)
        assert mesa["estado"] == "ocupada"
        assert mesa["cliente_nombre"] == "Cumpleaños"

    resp_estado = client_con_datos.get("/api/estado").get_json()
    assert len(resp_estado["mesas_unidas"]) == 1
    assert set(resp_estado["mesas_unidas"][0]["mesa_ids"]) == {mesa31_id, mesa32_id, mesa33_id}


def test_separar_una_mesa_del_grupo_via_api(client_con_datos, app_con_datos):
    mesa31_id = _id_de_mesa(app_con_datos, 31)
    mesa32_id = _id_de_mesa(app_con_datos, 32)
    mesa33_id = _id_de_mesa(app_con_datos, 33)

    client_con_datos.post(
        "/api/mesas-unidas/unir", json={"mesa_ids": [mesa31_id, mesa32_id, mesa33_id]}
    )
    resp = client_con_datos.post("/api/mesas-unidas/separar", json={"mesa_id": mesa31_id})
    assert resp.status_code == 200

    estado = client_con_datos.get("/api/estado").get_json()
    assert len(estado["mesas_unidas"]) == 1
    assert set(estado["mesas_unidas"][0]["mesa_ids"]) == {mesa32_id, mesa33_id}


def test_cambiar_a_balcon_mueve_el_grupo_y_libera_origen(client_con_datos, app_con_datos):
    mesa_normal_id = _id_de_mesa(app_con_datos, 31)
    mesa_balcon_id = _id_de_mesa(app_con_datos, 20)

    client_con_datos.post(
        f"/api/mesa/{mesa_normal_id}/ocupar",
        json={"cliente_nombre": "Familia Torres", "num_personas": 3},
    )

    resp = client_con_datos.post(
        f"/api/mesa/{mesa_normal_id}/cambiar-a-balcon",
        json={"mesa_balcon_id": mesa_balcon_id},
    )

    assert resp.status_code == 200
    data = resp.get_json()
    assert data["estado_balcon"]["cliente_nombre"] == "Familia Torres"

    estado_general = client_con_datos.get("/api/estado").get_json()
    mesa_origen = next(m for m in estado_general["mesas"] if m["id"] == mesa_normal_id)
    assert mesa_origen["estado"] == "libre"

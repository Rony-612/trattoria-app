"""
Tests de la API HTTP para: GET /api/estado, cola de espera, fila de
candidatos a balcón, y meseros.
"""

from app.models import Mesa


def _id_de_mesa(app, numero):
    with app.app_context():
        return Mesa.query.filter_by(numero=numero).first().id


def test_estado_devuelve_todas_las_secciones(client_con_datos):
    resp = client_con_datos.get("/api/estado")

    assert resp.status_code == 200
    data = resp.get_json()
    assert set(data.keys()) == {
        "mesas",
        "meseros",
        "cola_espera",
        "candidatos_balcon",
        "mesas_unidas",
        "minutos_alerta_mesa",
    }
    assert len(data["mesas"]) == 5  # 3 normales + 2 balcón del fixture
    assert len(data["meseros"]) == 3


def test_agregar_y_listar_espera(client_con_datos):
    resp = client_con_datos.post(
        "/api/espera", json={"nombre_grupo": "Familia Ruiz", "num_personas": 5}
    )
    assert resp.status_code == 201

    resp2 = client_con_datos.get("/api/espera")
    data = resp2.get_json()
    assert len(data) == 1
    assert data[0]["nombre_grupo"] == "Familia Ruiz"


def test_marcar_atendido_sin_sentar_lo_saca_de_la_cola(client_con_datos):
    resp = client_con_datos.post(
        "/api/espera", json={"nombre_grupo": "Se cansaron", "num_personas": 2}
    )
    espera_id = resp.get_json()["id"]

    client_con_datos.post(f"/api/espera/{espera_id}/atendido")

    resp2 = client_con_datos.get("/api/espera")
    assert resp2.get_json() == []


def test_candidatos_balcon_se_llena_automatico_al_ocupar_mesa_normal(
    client_con_datos, app_con_datos
):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Familia Torres", "num_personas": 3},
    )

    resp = client_con_datos.get("/api/candidatos-balcon")
    data = resp.get_json()
    assert len(data) == 1
    assert data[0]["mesa_id"] == mesa_id


def test_rechazar_oferta_balcon_lo_saca_de_la_fila(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Familia Torres", "num_personas": 3},
    )
    candidato_id = client_con_datos.get("/api/candidatos-balcon").get_json()[0]["id"]

    resp = client_con_datos.post(f"/api/candidatos-balcon/{candidato_id}/rechazar")

    assert resp.status_code == 200
    assert resp.get_json()["siguiente_candidato"] is None
    assert client_con_datos.get("/api/candidatos-balcon").get_json() == []


def test_inactivar_mesero_lo_salta_en_el_ciclo(client_con_datos, app_con_datos):
    """
    Ana (orden 1 del turno de hoy) se desactiva (se va a media turno)
    -> el siguiente del ciclo debe ser Juan.
    """
    from app.models import Mesero

    with app_con_datos.app_context():
        ana_id = Mesero.query.filter_by(nombre="Ana").first().id

    resp = client_con_datos.post(f"/api/meseros/turno/{ana_id}/desactivar")
    assert resp.status_code == 200

    siguiente = client_con_datos.get("/api/meseros/siguiente").get_json()
    assert siguiente["nombre"] == "Juan"


def test_catalogo_de_meseros_y_turno_actual(client_con_datos):
    """El catálogo lista a todos los del fixture (Ana, Juan, Pedro)."""
    resp = client_con_datos.get("/api/meseros/catalogo")
    nombres = {m["nombre"] for m in resp.get_json()}
    assert nombres == {"Ana", "Juan", "Pedro"}

    resp_turno = client_con_datos.get("/api/meseros/turno")
    data_turno = resp_turno.get_json()
    assert len(data_turno) == 3
    assert all(m["activo"] for m in data_turno)


def test_agregar_mesero_nuevo_desde_la_api(client_con_datos):
    """
    Caso real: llega un mesero que no está en el catálogo. La host lo
    agrega por nombre y queda activo de inmediato en el turno de hoy.
    """
    resp = client_con_datos.post(
        "/api/meseros/turno/agregar", json={"nombre": "Sofia"}
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["nombre"] == "Sofia"
    assert data["activo"] is True
    assert data["orden_turno"] == 4  # llega después de Ana, Juan, Pedro

    # Debe quedar disponible en el catálogo para otros turnos
    catalogo = client_con_datos.get("/api/meseros/catalogo").get_json()
    assert any(m["nombre"] == "Sofia" for m in catalogo)


def test_reiniciar_turno_vacia_la_lista_de_hoy(client_con_datos):
    """Al cerrar el día, la lista de activos se vacía pero el catálogo no."""
    resp = client_con_datos.post("/api/meseros/turno/reiniciar")
    assert resp.status_code == 200

    assert client_con_datos.get("/api/meseros/turno").get_json() == []
    catalogo = client_con_datos.get("/api/meseros/catalogo").get_json()
    assert len(catalogo) == 3

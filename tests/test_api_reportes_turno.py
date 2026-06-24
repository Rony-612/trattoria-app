"""
Tests de la API HTTP sobre reportes y cierre de turno. Usan el
test_client de Flask directamente contra los endpoints reales.
"""

from app.models import Mesa


def _id_de_mesa(app, numero):
    with app.app_context():
        return Mesa.query.filter_by(numero=numero).first().id


def test_reporte_resumen_vacio(client_con_datos):
    resp = client_con_datos.get("/api/reportes/resumen")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total_servicios"] == 0


def test_reporte_resumen_tras_un_servicio_completo(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Familia A", "num_personas": 3},
    )
    client_con_datos.post(f"/api/mesa/{mesa_id}/liberar")

    resp = client_con_datos.get("/api/reportes/resumen")
    data = resp.get_json()
    assert data["total_servicios"] == 1
    assert data["total_personas_atendidas"] == 3


def test_reporte_completo_trae_las_tres_secciones(client_con_datos):
    resp = client_con_datos.get("/api/reportes/completo")
    data = resp.get_json()
    assert "resumen" in data
    assert "ranking_meseros" in data
    assert "ranking_mesas" in data


def test_cerrar_turno_sin_mesas_ocupadas_devuelve_200(client_con_datos):
    resp = client_con_datos.post("/api/turno/cerrar")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["cerrado"] is True

    # Confirma que de verdad vació el turno de meseros
    turno_resp = client_con_datos.get("/api/meseros/turno")
    assert turno_resp.get_json() == []


def test_cerrar_turno_con_mesa_ocupada_sin_forzar_devuelve_409(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Familia Sentada", "num_personas": 3},
    )

    resp = client_con_datos.post("/api/turno/cerrar")
    assert resp.status_code == 409
    data = resp.get_json()
    assert data["se_puede_forzar"] is True
    assert len(data["mesas_ocupadas"]) == 1
    assert data["mesas_ocupadas"][0]["cliente_nombre"] == "Familia Sentada"

    # No debe haberse cerrado nada
    turno_resp = client_con_datos.get("/api/meseros/turno")
    assert len(turno_resp.get_json()) == 3


def test_cerrar_turno_forzado_libera_mesa_ocupada(client_con_datos, app_con_datos):
    mesa_id = _id_de_mesa(app_con_datos, 31)
    client_con_datos.post(
        f"/api/mesa/{mesa_id}/ocupar",
        json={"cliente_nombre": "Familia Sentada", "num_personas": 3},
    )

    resp = client_con_datos.post("/api/turno/cerrar", json={"forzar": True})
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["mesas_liberadas_forzosamente"]) == 1

    # La mesa debe quedar libre
    estado_resp = client_con_datos.get("/api/estado")
    mesas = estado_resp.get_json()["mesas"]
    mesa31 = next(m for m in mesas if m["id"] == mesa_id)
    assert mesa31["estado"] == "libre"

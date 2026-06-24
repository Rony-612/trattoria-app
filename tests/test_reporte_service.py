from datetime import timedelta

from app.extensions import db
from app.models import Mesa
from app.services import mesa_service, espera_service, reporte_service
from app.utils import ahora_utc


def _mesa_por_numero(numero):
    return Mesa.query.filter_by(numero=numero).first()


def test_resumen_vacio_sin_servicios(app_con_datos):
    with app_con_datos.app_context():
        resumen = reporte_service.resumen_general()
        assert resumen["total_servicios"] == 0
        assert resumen["duracion_promedio_minutos"] is None
        assert resumen["tiempo_espera_promedio_minutos"] is None


def test_resumen_cuenta_servicios_y_duracion_promedio(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia A", 3)
        # Retrocedemos la hora_ocupacion manualmente para simular que
        # ya pasaron 20 minutos antes de liberar.
        mesa31.estado.hora_ocupacion = ahora_utc() - timedelta(minutes=20)
        db.session.commit()
        mesa_service.liberar_mesa(mesa31.id)

        resumen = reporte_service.resumen_general()
        assert resumen["total_servicios"] == 1
        assert resumen["duracion_promedio_minutos"] == 20
        assert resumen["total_personas_atendidas"] == 3


def test_resumen_captura_tiempo_de_espera_real(app_con_datos):
    """
    Caso clave: si el grupo venía de la cola de espera, el historial
    debe guardar el tiempo de espera REAL (no None ni False fijo).
    """
    with app_con_datos.app_context():
        grupo = espera_service.agregar_a_espera("Familia Garcia", 4)
        # Simulamos que esperó 15 minutos antes de sentarse
        grupo.hora_llegada = ahora_utc() - timedelta(minutes=15)
        db.session.commit()

        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(
            mesa31.id, grupo.nombre_grupo, grupo.num_personas, espera_id=grupo.id
        )
        mesa_service.liberar_mesa(mesa31.id)

        resumen = reporte_service.resumen_general()
        assert resumen["tiempo_espera_promedio_minutos"] == 15
        assert resumen["pct_venian_de_espera"] == 100.0


def test_resumen_no_cuenta_quien_se_sento_directo_como_espera(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Cliente directo", 2)
        mesa_service.liberar_mesa(mesa31.id)

        resumen = reporte_service.resumen_general()
        assert resumen["pct_venian_de_espera"] == 0.0
        assert resumen["tiempo_espera_promedio_minutos"] is None


def test_resumen_excluye_servicios_descartados(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Error de captura", 2)
        mesa_service.liberar_mesa(mesa31.id, descartar_historial=True)

        resumen = reporte_service.resumen_general()
        assert resumen["total_servicios"] == 0


def test_ranking_meseros_cuenta_por_mesero(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa33 = _mesa_por_numero(33)

        # Ana atiende 2 mesas, Juan atiende 1 (según el ciclo FIFO: Ana, Juan, Pedro)
        mesa_service.ocupar_mesa(mesa31.id, "Grupo 1", 2)  # Ana
        mesa_service.liberar_mesa(mesa31.id)
        mesa_service.ocupar_mesa(mesa32.id, "Grupo 2", 2)  # Juan
        mesa_service.liberar_mesa(mesa32.id)
        mesa_service.ocupar_mesa(mesa33.id, "Grupo 3", 2)  # Pedro
        mesa_service.liberar_mesa(mesa33.id)
        mesa_service.ocupar_mesa(mesa31.id, "Grupo 4", 2)  # Ana otra vez
        mesa_service.liberar_mesa(mesa31.id)

        ranking = reporte_service.ranking_meseros()
        primero = ranking[0]
        assert primero["nombre"] == "Ana"
        assert primero["total_servicios"] == 2


def test_ranking_mesas_cuenta_por_mesa(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)

        mesa_service.ocupar_mesa(mesa31.id, "G1", 2)
        mesa_service.liberar_mesa(mesa31.id)
        mesa_service.ocupar_mesa(mesa31.id, "G2", 2)
        mesa_service.liberar_mesa(mesa31.id)
        mesa_service.ocupar_mesa(mesa32.id, "G3", 2)
        mesa_service.liberar_mesa(mesa32.id)

        ranking = reporte_service.ranking_mesas()
        primero = ranking[0]
        assert primero["mesa_numero"] == 31
        assert primero["total_servicios"] == 2


def test_reporte_completo_junta_las_tres_vistas(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "G1", 2)
        mesa_service.liberar_mesa(mesa31.id)

        reporte = reporte_service.reporte_completo()
        assert "resumen" in reporte
        assert "ranking_meseros" in reporte
        assert "ranking_mesas" in reporte
        assert reporte["resumen"]["total_servicios"] == 1


def test_filtro_de_fechas_excluye_servicios_fuera_de_rango(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "G1", 2)
        mesa_service.liberar_mesa(mesa31.id)

        # Pedimos un rango que termina ayer: no debe incluir el servicio de hoy
        hasta_ayer = ahora_utc() - timedelta(days=1)
        resumen = reporte_service.resumen_general(hasta=hasta_ayer)
        assert resumen["total_servicios"] == 0

        # Pedimos desde hace una hora: sí debe incluirlo
        desde_hace_una_hora = ahora_utc() - timedelta(hours=1)
        resumen2 = reporte_service.resumen_general(desde=desde_hace_una_hora)
        assert resumen2["total_servicios"] == 1

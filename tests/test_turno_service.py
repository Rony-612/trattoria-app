import pytest

from app.models import Mesa, HistorialServicio
from app.services import mesa_service, mesero_service, turno_service


def _mesa_por_numero(numero):
    return Mesa.query.filter_by(numero=numero).first()


def test_cerrar_turno_sin_mesas_ocupadas_resetea_meseros(app_con_datos):
    with app_con_datos.app_context():
        assert len(mesero_service.meseros_del_turno_actual()) == 3

        resultado = turno_service.cerrar_turno()

        assert resultado["cerrado"] is True
        assert mesero_service.meseros_del_turno_actual() == []
        # El catálogo sigue intacto
        assert len(mesero_service.catalogo_completo()) == 3


def test_cerrar_turno_resetea_reservas_sin_pedir_confirmacion(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.reservar_mesa(mesa31.id, "Familia Reservada", 4)

        resultado = turno_service.cerrar_turno()

        mesa31_fresca = _mesa_por_numero(31)
        assert mesa31_fresca.estado.estado == "libre"
        assert len(resultado["mesas_reservadas_canceladas"]) == 1
        assert resultado["mesas_reservadas_canceladas"][0]["mesa_numero"] == 31


def test_cerrar_turno_con_mesa_ocupada_y_sin_forzar_lanza_error(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Sentada", 3)

        with pytest.raises(turno_service.MesasOcupadasError) as exc_info:
            turno_service.cerrar_turno(forzar=False)

        ocupadas = exc_info.value.mesas_ocupadas
        assert len(ocupadas) == 1
        assert ocupadas[0]["mesa_numero"] == 31
        assert ocupadas[0]["cliente_nombre"] == "Familia Sentada"

        # No debe haber cambiado NADA (ni meseros ni la mesa)
        mesa31_fresca = _mesa_por_numero(31)
        assert mesa31_fresca.estado.estado == "ocupada"
        assert len(mesero_service.meseros_del_turno_actual()) == 3


def test_cerrar_turno_forzado_libera_mesas_ocupadas_y_guarda_historial(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Sentada", 3)

        resultado = turno_service.cerrar_turno(forzar=True)

        assert len(resultado["mesas_liberadas_forzosamente"]) == 1
        assert resultado["mesas_liberadas_forzosamente"][0]["mesa_numero"] == 31

        mesa31_fresca = _mesa_por_numero(31)
        assert mesa31_fresca.estado.estado == "libre"

        # El historial debe haberse guardado, no perdido
        historial = HistorialServicio.query.filter_by(mesa_id=mesa31.id).first()
        assert historial is not None
        assert historial.num_personas == 3

        # Y los meseros también se resetearon
        assert mesero_service.meseros_del_turno_actual() == []


def test_cerrar_turno_resetea_puntero_fifo(app_con_datos):
    with app_con_datos.app_context():
        mesero_service.asignar_siguiente_mesero()  # avanza el puntero

        turno_service.cerrar_turno()

        turno = mesero_service.obtener_turno_actual()
        assert turno.mesero_index == 0

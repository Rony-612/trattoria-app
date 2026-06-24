import pytest

from app.models import Mesa
from app.services import mesa_service, espera_service, candidato_balcon_service


def _mesa_por_numero(numero):
    return Mesa.query.filter_by(numero=numero).first()


def test_ocupar_mesa_libre_asigna_siguiente_mesero_automaticamente(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        estado = mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        assert estado.estado == "ocupada"
        assert estado.cliente_nombre == "Familia Hernandez"
        assert estado.mesero.nombre == "Ana"  # primer turno del ciclo

        mesa32 = _mesa_por_numero(32)
        estado2 = mesa_service.ocupar_mesa(mesa32.id, "Familia Lopez", 2)
        assert estado2.mesero.nombre == "Juan"


def test_no_se_puede_ocupar_mesa_ya_ocupada(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        with pytest.raises(mesa_service.MesaNoDisponibleError):
            mesa_service.ocupar_mesa(mesa31.id, "Otro grupo", 2)


def test_ocupar_mesa_normal_entra_automatico_a_fila_de_balcon(app_con_datos):
    """
    Caso clave del negocio: al sentar a un grupo en mesa NORMAL con
    <=5 personas, debe entrar automaticamente a la fila de candidatos
    a cambio de balcon, sin que nadie lo "pida".
    """
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        fila = candidato_balcon_service.fila_candidatos()
        assert len(fila) == 1
        assert fila[0].mesa_id == mesa31.id


def test_ocupar_mesa_normal_con_mas_de_5_no_entra_a_fila(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Grupo grande", 6)

        assert candidato_balcon_service.fila_candidatos() == []


def test_ocupar_mesa_de_balcon_no_entra_a_fila_de_cambio(app_con_datos):
    with app_con_datos.app_context():
        mesa_balcon = _mesa_por_numero(20)
        mesa_service.ocupar_mesa(mesa_balcon.id, "Familia Torres", 2)

        assert candidato_balcon_service.fila_candidatos() == []


def test_liberar_mesa_resetea_estado_y_guarda_historial(app_con_datos):
    with app_con_datos.app_context():
        from app.models import HistorialServicio

        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        resultado = mesa_service.liberar_mesa(mesa31.id)

        mesa31_actualizada = _mesa_por_numero(31)
        assert mesa31_actualizada.estado.estado == "libre"
        assert mesa31_actualizada.estado.cliente_nombre is None
        assert mesa31_actualizada.estado.mesero_id is None

        historial = HistorialServicio.query.filter_by(mesa_id=mesa31.id).first()
        assert historial is not None
        assert historial.num_personas == 3

        assert resultado["sugerencia"] is None
        assert resultado["fuente"] is None


def test_liberar_mesa_normal_quita_de_fila_de_candidatos(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)
        assert len(candidato_balcon_service.fila_candidatos()) == 1

        mesa_service.liberar_mesa(mesa31.id)

        assert candidato_balcon_service.fila_candidatos() == []


def test_no_se_puede_liberar_mesa_que_ya_esta_libre(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        with pytest.raises(mesa_service.MesaNoDisponibleError):
            mesa_service.liberar_mesa(mesa31.id)


def test_liberar_mesa_normal_sugiere_cola_de_espera_general(app_con_datos):
    with app_con_datos.app_context():
        espera_service.agregar_a_espera("Familia Garcia", 4)
        espera_service.agregar_a_espera("Familia Lopez", 2)

        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Cliente temporal", 2)
        resultado = mesa_service.liberar_mesa(mesa31.id)

        assert resultado["fuente"] == "espera"
        assert resultado["sugerencia"]["nombre_grupo"] == "Familia Garcia"


def test_liberar_mesa_balcon_prioriza_fila_de_candidatos_sobre_espera(app_con_datos):
    with app_con_datos.app_context():
        espera_service.agregar_a_espera("Familia SinMesa", 2)

        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Sentada", 3)

        mesa_balcon = _mesa_por_numero(20)
        mesa_service.ocupar_mesa(mesa_balcon.id, "Cliente temporal", 2)
        resultado = mesa_service.liberar_mesa(mesa_balcon.id)

        assert resultado["fuente"] == "candidato_balcon"
        assert resultado["sugerencia"]["mesa_numero"] == 31


def test_liberar_mesa_balcon_sin_candidatos_cae_a_espera(app_con_datos):
    with app_con_datos.app_context():
        espera_service.agregar_a_espera("Familia SinMesa", 2)

        mesa_balcon = _mesa_por_numero(20)
        mesa_service.ocupar_mesa(mesa_balcon.id, "Cliente temporal", 2)
        resultado = mesa_service.liberar_mesa(mesa_balcon.id)

        assert resultado["fuente"] == "espera"
        assert resultado["sugerencia"]["nombre_grupo"] == "Familia SinMesa"


def test_cambiar_a_balcon_mueve_los_datos_del_grupo(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        mesa_balcon = _mesa_por_numero(20)
        resultado = mesa_service.cambiar_a_balcon(mesa31.id, mesa_balcon.id)

        assert resultado["estado_balcon"]["cliente_nombre"] == "Familia Hernandez"
        assert resultado["estado_balcon"]["num_personas"] == 3

        mesa31_actualizada = _mesa_por_numero(31)
        assert mesa31_actualizada.estado.estado == "libre"

        assert candidato_balcon_service.fila_candidatos() == []


def test_cambiar_a_balcon_no_genera_historial_de_servicio_extra(app_con_datos):
    with app_con_datos.app_context():
        from app.models import HistorialServicio

        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        mesa_balcon = _mesa_por_numero(20)
        mesa_service.cambiar_a_balcon(mesa31.id, mesa_balcon.id)

        assert HistorialServicio.query.count() == 0


def test_cambiar_a_balcon_falla_si_mesa_balcon_no_esta_libre(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        mesa_balcon = _mesa_por_numero(20)
        mesa_service.ocupar_mesa(mesa_balcon.id, "Otro grupo", 2)

        with pytest.raises(mesa_service.MesaNoDisponibleError):
            mesa_service.cambiar_a_balcon(mesa31.id, mesa_balcon.id)


def test_cambiar_a_balcon_falla_si_destino_no_es_balcon(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa_service.ocupar_mesa(mesa31.id, "Familia Hernandez", 3)

        with pytest.raises(mesa_service.MesaNoDisponibleError):
            mesa_service.cambiar_a_balcon(mesa31.id, mesa32.id)


def test_ocupar_mesa_desde_espera_marca_atendido_y_libera_de_la_cola(app_con_datos):
    with app_con_datos.app_context():
        grupo = espera_service.agregar_a_espera("Familia Garcia", 4)

        mesa31 = _mesa_por_numero(31)
        mesa_service.ocupar_mesa(
            mesa31.id,
            grupo.nombre_grupo,
            grupo.num_personas,
            espera_id=grupo.id,
        )

        assert espera_service.cola_espera_general() == []


def test_reservar_y_cancelar_reserva(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        estado = mesa_service.reservar_mesa(mesa31.id, "Familia Reservada", 4)
        assert estado.estado == "reservada"

        with pytest.raises(mesa_service.MesaNoDisponibleError):
            mesa_service.ocupar_mesa(mesa31.id, "Otro grupo", 2)

        estado_cancelado = mesa_service.cancelar_reserva(mesa31.id)
        assert estado_cancelado.estado == "libre"

        estado_ocupada = mesa_service.ocupar_mesa(mesa31.id, "Familia Nueva", 2)
        assert estado_ocupada.estado == "ocupada"


def test_confirmar_llegada_reserva_pasa_a_ocupada_sin_perder_datos(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa_service.reservar_mesa(mesa31.id, "Sr. Gomez", 4)

        estado = mesa_service.confirmar_llegada_reserva(mesa31.id)

        assert estado.estado == "ocupada"
        assert estado.cliente_nombre == "Sr. Gomez"
        assert estado.num_personas == 4
        assert estado.mesero.nombre == "Ana"  # primer turno del ciclo
        assert estado.hora_ocupacion is not None


def test_confirmar_llegada_falla_si_la_mesa_no_esta_reservada(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        with pytest.raises(mesa_service.MesaNoDisponibleError):
            mesa_service.confirmar_llegada_reserva(mesa31.id)


def test_ocupar_mesa_unida_ocupa_tambien_la_mesa_pareja(app_con_datos):
    with app_con_datos.app_context():
        from app.services import mesa_unida_service

        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])

        mesa_service.ocupar_mesa(mesa31.id, "Familia Grande", 8)

        # refrescar desde la BD
        mesa32_fresca = _mesa_por_numero(32)
        assert mesa32_fresca.estado.estado == "ocupada"
        assert mesa32_fresca.estado.cliente_nombre == "Familia Grande"
        assert mesa32_fresca.estado.num_personas == 8
        assert mesa32_fresca.estado.mesero_id == _mesa_por_numero(31).estado.mesero_id


def test_liberar_mesa_unida_libera_tambien_la_mesa_pareja(app_con_datos):
    with app_con_datos.app_context():
        from app.services import mesa_unida_service

        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])
        mesa_service.ocupar_mesa(mesa31.id, "Familia Grande", 8)

        mesa_service.liberar_mesa(mesa31.id)

        mesa32_fresca = _mesa_por_numero(32)
        assert mesa32_fresca.estado.estado == "libre"
        assert mesa32_fresca.estado.cliente_nombre is None


def test_ocupar_mesa_sin_union_no_afecta_otras_mesas(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)

        mesa_service.ocupar_mesa(mesa31.id, "Grupo solo", 2)

        mesa32_fresca = _mesa_por_numero(32)
        assert mesa32_fresca.estado.estado == "libre"

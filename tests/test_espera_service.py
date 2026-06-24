from app.services import espera_service


def test_fifo_puro_en_cola_general(app):
    """El orden de la cola general es estrictamente por llegada."""
    with app.app_context():
        espera_service.agregar_a_espera("Familia Garcia", 4)
        espera_service.agregar_a_espera("Familia Lopez", 2)
        espera_service.agregar_a_espera("Familia Torres", 3)

        cola = espera_service.cola_espera_general()
        nombres = [g.nombre_grupo for g in cola]
        assert nombres == ["Familia Garcia", "Familia Lopez", "Familia Torres"]

        siguiente = espera_service.siguiente_en_espera()
        assert siguiente.nombre_grupo == "Familia Garcia"


def test_marcar_atendido_lo_saca_de_la_cola(app):
    """Una vez sentado, el grupo no debe aparecer más en la cola de espera."""
    with app.app_context():
        g1 = espera_service.agregar_a_espera("Familia Garcia", 3)
        espera_service.marcar_atendido(g1.id)

        assert espera_service.cola_espera_general() == []
        assert espera_service.siguiente_en_espera() is None


def test_sin_nadie_en_espera_devuelve_none(app):
    with app.app_context():
        assert espera_service.siguiente_en_espera() is None

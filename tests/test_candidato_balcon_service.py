from app.models import Mesa
from app.services import candidato_balcon_service


def _mesa_por_numero(numero):
    return Mesa.query.filter_by(numero=numero).first()


def test_registrar_candidato_si_mesa_normal_y_cabe_en_balcon(app_con_datos):
    """Mesa normal + <=5 personas -> debe entrar a la fila."""
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        candidato = candidato_balcon_service.registrar_candidato_si_aplica(mesa31.id, 4)

        assert candidato is not None
        fila = candidato_balcon_service.fila_candidatos()
        assert len(fila) == 1
        assert fila[0].mesa_id == mesa31.id


def test_no_se_registra_si_mas_de_5_personas(app_con_datos):
    """Mesa normal pero con 6 personas -> nunca calificaría, no se registra."""
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        candidato = candidato_balcon_service.registrar_candidato_si_aplica(mesa31.id, 6)

        assert candidato is None
        assert candidato_balcon_service.fila_candidatos() == []


def test_no_se_registra_si_la_mesa_ya_es_balcon(app_con_datos):
    """Una mesa que YA es de balcón no necesita entrar a la fila de cambio."""
    with app_con_datos.app_context():
        mesa_balcon = _mesa_por_numero(20)
        candidato = candidato_balcon_service.registrar_candidato_si_aplica(mesa_balcon.id, 2)

        assert candidato is None
        assert candidato_balcon_service.fila_candidatos() == []


def test_limite_exacto_de_5_personas_si_califica(app_con_datos):
    """Exactamente 5 personas SÍ debe calificar (límite inclusivo)."""
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        candidato = candidato_balcon_service.registrar_candidato_si_aplica(mesa31.id, 5)
        assert candidato is not None


def test_fila_respeta_orden_de_llegada(app_con_datos):
    """El orden de la fila es por entrada_en, no por número de mesa."""
    with app_con_datos.app_context():
        mesa32 = _mesa_por_numero(32)
        mesa31 = _mesa_por_numero(31)
        mesa33 = _mesa_por_numero(33)

        # Se sientan en este orden: 32, luego 31, luego 33
        candidato_balcon_service.registrar_candidato_si_aplica(mesa32.id, 2)
        candidato_balcon_service.registrar_candidato_si_aplica(mesa31.id, 3)
        candidato_balcon_service.registrar_candidato_si_aplica(mesa33.id, 2)

        fila = candidato_balcon_service.fila_candidatos()
        numeros = [c.mesa.numero for c in fila]
        assert numeros == [32, 31, 33]

        assert candidato_balcon_service.siguiente_candidato().mesa.numero == 32


def test_rechazo_de_balcon_sale_de_fila_y_se_queda_en_su_mesa(app_con_datos):
    """
    Si el primero de la fila rechaza el cambio, sale de la fila
    (se queda en su mesa actual) y se ofrece al siguiente.
    """
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)

        c1 = candidato_balcon_service.registrar_candidato_si_aplica(mesa31.id, 3)
        candidato_balcon_service.registrar_candidato_si_aplica(mesa32.id, 2)

        siguiente = candidato_balcon_service.rechazar_oferta_balcon(c1.id)

        assert siguiente.mesa.numero == 32
        # mesa31 ya no debe estar en la fila
        fila = candidato_balcon_service.fila_candidatos()
        assert all(c.mesa.numero != 31 for c in fila)


def test_salir_de_fila_por_mesa_id_la_quita_sin_importar_razon(app_con_datos):
    """Si la mesa de origen se desocupa antes de su turno, debe salir de la fila."""
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        candidato_balcon_service.registrar_candidato_si_aplica(mesa31.id, 3)

        candidato_balcon_service.salir_de_fila(mesa31.id)

        assert candidato_balcon_service.fila_candidatos() == []


def test_fila_vacia_siguiente_candidato_es_none(app_con_datos):
    with app_con_datos.app_context():
        assert candidato_balcon_service.siguiente_candidato() is None

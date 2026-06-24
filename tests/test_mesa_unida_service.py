import pytest

from app.models import Mesa
from app.services import mesa_unida_service


def _mesa_por_numero(numero):
    return Mesa.query.filter_by(numero=numero).first()


def test_unir_dos_mesas_crea_grupo_activo(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)

        grupo = mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])
        assert grupo.activo is True
        assert set(grupo.ids_mesas()) == {mesa31.id, mesa32.id}
        assert len(mesa_unida_service.grupos_activos()) == 1


def test_unir_tres_o_mas_mesas_en_un_solo_grupo(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa33 = _mesa_por_numero(33)

        grupo = mesa_unida_service.unir_mesas([mesa31.id, mesa32.id, mesa33.id])

        assert set(grupo.ids_mesas()) == {mesa31.id, mesa32.id, mesa33.id}
        assert len(mesa_unida_service.grupos_activos()) == 1


def test_unir_menos_de_dos_mesas_falla(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        with pytest.raises(mesa_unida_service.UnionInvalidaError):
            mesa_unida_service.unir_mesas([mesa31.id])


def test_unir_mesa_extiende_grupo_existente_en_vez_de_duplicar(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa33 = _mesa_por_numero(33)

        grupo1 = mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])
        grupo2 = mesa_unida_service.unir_mesas([mesa32.id, mesa33.id])  # 32 ya estaba unida

        assert grupo1.id == grupo2.id  # mismo grupo extendido, no uno nuevo
        assert len(mesa_unida_service.grupos_activos()) == 1
        assert set(grupo2.ids_mesas()) == {mesa31.id, mesa32.id, mesa33.id}


def test_se_pueden_tener_varios_grupos_independientes_a_la_vez(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa20 = _mesa_por_numero(20)
        mesa21 = _mesa_por_numero(21)

        mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])
        mesa_unida_service.unir_mesas([mesa20.id, mesa21.id])

        grupos = mesa_unida_service.grupos_activos()
        assert len(grupos) == 2


def test_separar_mesa_la_saca_del_grupo_pero_las_demas_siguen_unidas(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa33 = _mesa_por_numero(33)

        mesa_unida_service.unir_mesas([mesa31.id, mesa32.id, mesa33.id])
        resultado = mesa_unida_service.separar_mesa(mesa31.id)

        assert resultado is True
        grupo_restante = mesa_unida_service.grupo_de_mesa(mesa32.id)
        assert set(grupo_restante) == {mesa32.id, mesa33.id}
        assert mesa_unida_service.grupo_de_mesa(mesa31.id) == [mesa31.id]


def test_separar_mesa_disuelve_el_grupo_si_queda_con_menos_de_dos(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)

        mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])
        mesa_unida_service.separar_mesa(mesa31.id)

        assert mesa_unida_service.grupos_activos() == []
        assert mesa_unida_service.grupo_de_mesa(mesa32.id) == [mesa32.id]


def test_separar_mesa_no_unida_devuelve_false(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        resultado = mesa_unida_service.separar_mesa(mesa31.id)
        assert resultado is False


def test_disolver_grupo_completo_de_una_vez(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa33 = _mesa_por_numero(33)

        grupo = mesa_unida_service.unir_mesas([mesa31.id, mesa32.id, mesa33.id])
        resultado = mesa_unida_service.disolver_grupo(grupo.id)

        assert resultado is True
        assert mesa_unida_service.grupos_activos() == []


def test_no_se_puede_unir_mesa_que_ya_esta_en_otro_grupo_distinto(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        mesa32 = _mesa_por_numero(32)
        mesa33 = _mesa_por_numero(33)
        mesa34 = _mesa_por_numero(34)

        mesa_unida_service.unir_mesas([mesa31.id, mesa32.id])
        mesa_unida_service.unir_mesas([mesa33.id, mesa34.id])

        # 32 y 33 pertenecen a grupos activos DISTINTOS -> ambiguo, debe fallar
        with pytest.raises(mesa_unida_service.UnionInvalidaError):
            mesa_unida_service.unir_mesas([mesa32.id, mesa33.id])


def test_mesa_sin_union_devuelve_solo_a_si_misma(app_con_datos):
    with app_con_datos.app_context():
        mesa31 = _mesa_por_numero(31)
        grupo = mesa_unida_service.grupo_de_mesa(mesa31.id)
        assert grupo == [mesa31.id]

import pytest

from app.models import Mesero, MeseroTurno
from app.services import mesero_service


def test_ciclo_basico_en_orden(app_con_datos):
    """Ana -> Juan -> Pedro -> Ana -> ... en ese orden exacto."""
    with app_con_datos.app_context():
        nombres = [mesero_service.asignar_siguiente_mesero().nombre for _ in range(6)]
        assert nombres == ["Ana", "Juan", "Pedro", "Ana", "Juan", "Pedro"]


def test_vista_previa_no_avanza_el_puntero(app_con_datos):
    """vista_previa debe poder llamarse varias veces sin alterar el ciclo."""
    with app_con_datos.app_context():
        p1 = mesero_service.vista_previa_siguiente_mesero().nombre
        p2 = mesero_service.vista_previa_siguiente_mesero().nombre
        p3 = mesero_service.vista_previa_siguiente_mesero().nombre
        assert p1 == p2 == p3 == "Ana"

        real = mesero_service.asignar_siguiente_mesero().nombre
        assert real == "Ana"
        assert mesero_service.vista_previa_siguiente_mesero().nombre == "Juan"


def test_saltar_mesero_inactivo_sin_romper_ciclo(app_con_datos):
    """
    Caso crítico del negocio: si Juan se retira a media turno, el
    ciclo debe saltarlo y seguir siendo justo entre Ana y Pedro.
    """
    with app_con_datos.app_context():
        juan = Mesero.query.filter_by(nombre="Juan").first()
        mesero_service.desactivar_mesero_del_turno(juan.id)

        nombres = [mesero_service.asignar_siguiente_mesero().nombre for _ in range(4)]
        assert nombres == ["Ana", "Pedro", "Ana", "Pedro"]


def test_reactivar_mesero_lo_reincorpora_al_ciclo(app_con_datos):
    """Si Juan se había retirado y vuelve, debe poder reincorporarse al ciclo."""
    with app_con_datos.app_context():
        juan = Mesero.query.filter_by(nombre="Juan").first()
        mesero_service.desactivar_mesero_del_turno(juan.id)

        assert mesero_service.asignar_siguiente_mesero().nombre == "Ana"
        assert mesero_service.asignar_siguiente_mesero().nombre == "Pedro"

        mesero_service.activar_mesero_en_turno(juan.id)

        siguientes = [mesero_service.asignar_siguiente_mesero().nombre for _ in range(3)]
        assert "Juan" in siguientes


def test_reactivar_mesero_conserva_su_orden_original_de_hoy(app_con_datos):
    """
    Si Juan (orden_turno=2) se retira y vuelve, debe recuperar su
    MISMO lugar en el orden de hoy, no irse al final de la fila.
    """
    with app_con_datos.app_context():
        juan = Mesero.query.filter_by(nombre="Juan").first()
        mesero_service.desactivar_mesero_del_turno(juan.id)
        mesero_service.activar_mesero_en_turno(juan.id)

        turno_juan = MeseroTurno.query.filter_by(mesero_id=juan.id).first()
        assert turno_juan.orden_turno == 2


def test_sin_meseros_activos_lanza_error(app):
    """Si no hay nadie activo en el turno, debe fallar explícitamente."""
    with app.app_context():
        from app.extensions import db
        from app.models import TurnoActual

        db.session.add(TurnoActual(id=1, mesero_index=0))
        db.session.commit()

        with pytest.raises(mesero_service.SinMeserosActivosError):
            mesero_service.asignar_siguiente_mesero()


# ---------------------------------------------------------------------
# Catálogo permanente + activación por turno
# ---------------------------------------------------------------------

def test_catalogo_completo_incluye_a_todos_aunque_no_esten_activos(app):
    """El catálogo es independiente de quién esté activo hoy."""
    with app.app_context():
        mesero_service.crear_mesero_en_catalogo("Luis")
        mesero_service.crear_mesero_en_catalogo("Marta")

        nombres = [m.nombre for m in mesero_service.catalogo_completo()]
        assert set(nombres) == {"Luis", "Marta"}


def test_crear_mesero_en_catalogo_no_duplica_por_nombre(app):
    with app.app_context():
        m1 = mesero_service.crear_mesero_en_catalogo("Luis")
        m2 = mesero_service.crear_mesero_en_catalogo("Luis")
        assert m1.id == m2.id
        assert len(mesero_service.catalogo_completo()) == 1


def test_activar_mesero_del_catalogo_le_da_el_siguiente_orden(app):
    """
    Caso real: la host activa del catálogo en el orden en que van
    llegando ese día. El orden_turno se asigna automáticamente.
    """
    with app.app_context():
        luis = mesero_service.crear_mesero_en_catalogo("Luis")
        marta = mesero_service.crear_mesero_en_catalogo("Marta")

        t1 = mesero_service.activar_mesero_en_turno(marta.id)  # llegó primero hoy
        t2 = mesero_service.activar_mesero_en_turno(luis.id)   # llegó segundo hoy

        assert t1.orden_turno == 1
        assert t2.orden_turno == 2

        activos = mesero_service.meseros_del_turno_actual()
        assert [a.mesero.nombre for a in activos] == ["Marta", "Luis"]


def test_activar_mesero_ya_activo_lanza_error(app):
    with app.app_context():
        luis = mesero_service.crear_mesero_en_catalogo("Luis")
        mesero_service.activar_mesero_en_turno(luis.id)

        with pytest.raises(mesero_service.MeseroYaActivoError):
            mesero_service.activar_mesero_en_turno(luis.id)


def test_agregar_y_activar_mesero_nuevo_lo_crea_en_catalogo(app):
    """
    Caso real: llega un mesero que nunca había trabajado. Se crea en
    el catálogo (para futuros turnos) y se activa de inmediato hoy.
    """
    with app.app_context():
        turno = mesero_service.agregar_y_activar_mesero("Sofia")

        assert turno.activo is True
        assert turno.orden_turno == 1

        # Debe quedar en el catálogo para usarse en futuros turnos
        nombres_catalogo = [m.nombre for m in mesero_service.catalogo_completo()]
        assert "Sofia" in nombres_catalogo


def test_desactivar_mesero_que_no_esta_en_turno_lanza_error(app):
    with app.app_context():
        luis = mesero_service.crear_mesero_en_catalogo("Luis")
        with pytest.raises(mesero_service.MeseroNoEnTurnoError):
            mesero_service.desactivar_mesero_del_turno(luis.id)


def test_iniciar_turno_nuevo_vacia_la_lista_de_hoy_pero_no_el_catalogo(app_con_datos):
    """
    Caso real: al empezar un día nuevo, la lista de quién está activo
    se vacía por completo (la host la vuelve a armar desde cero), pero
    el catálogo de nombres permanece intacto.
    """
    with app_con_datos.app_context():
        assert len(mesero_service.meseros_del_turno_actual()) == 3

        mesero_service.iniciar_turno_nuevo()

        assert mesero_service.meseros_del_turno_actual() == []
        # El catálogo (Ana, Juan, Pedro) sigue disponible para activarse
        assert len(mesero_service.catalogo_completo()) == 3


def test_iniciar_turno_nuevo_resetea_el_puntero_del_ciclo(app_con_datos):
    with app_con_datos.app_context():
        mesero_service.asignar_siguiente_mesero()  # avanza el puntero

        mesero_service.iniciar_turno_nuevo()

        turno = mesero_service.obtener_turno_actual()
        assert turno.mesero_index == 0


def test_flujo_completo_dia_distinto_con_orden_distinto(app):
    """
    Simula el caso real descrito por el negocio: un día llegan Ana,
    Juan, Pedro en ese orden; otro día llegan en orden distinto y con
    un mesero nuevo. El ciclo debe reflejar el orden de CADA día.
    """
    with app.app_context():
        ana = mesero_service.crear_mesero_en_catalogo("Ana")
        juan = mesero_service.crear_mesero_en_catalogo("Juan")
        pedro = mesero_service.crear_mesero_en_catalogo("Pedro")

        # Día 1: Ana, Juan, Pedro
        mesero_service.activar_mesero_en_turno(ana.id)
        mesero_service.activar_mesero_en_turno(juan.id)
        mesero_service.activar_mesero_en_turno(pedro.id)

        dia1 = [mesero_service.asignar_siguiente_mesero().nombre for _ in range(3)]
        assert dia1 == ["Ana", "Juan", "Pedro"]

        # Cierre de día
        mesero_service.iniciar_turno_nuevo()

        # Día 2: llega Pedro primero, luego Ana, luego un mesero nuevo (Sofia)
        mesero_service.activar_mesero_en_turno(pedro.id)
        mesero_service.activar_mesero_en_turno(ana.id)
        mesero_service.agregar_y_activar_mesero("Sofia")

        dia2 = [mesero_service.asignar_siguiente_mesero().nombre for _ in range(3)]
        assert dia2 == ["Pedro", "Ana", "Sofia"]
        # Juan no llegó el día 2, no debe aparecer
        assert "Juan" not in dia2

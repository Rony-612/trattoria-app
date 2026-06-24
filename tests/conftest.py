import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from app import create_app
from app.extensions import db
from app.models import Mesero, MeseroTurno, Mesa, MesaEstado, TurnoActual


class TestConfig:
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = "test"
    MINUTOS_ALERTA_MESA = 60


@pytest.fixture()
def app():
    """
    App de Flask con BD SQLite en memoria, recreada desde cero en
    cada test (evita que un test contamine a otro).
    """
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Cliente de pruebas HTTP para los tests de la API (Fase 3)."""
    return app.test_client()


@pytest.fixture()
def app_con_datos(app):
    """
    Igual que app, pero con 3 meseros activos, mesas de prueba
    (algunas normales, algunas de balcón) y el puntero de turno
    inicializado. Es el escenario base para la mayoría de los tests.
    """
    with app.app_context():
        ana = Mesero(nombre="Ana")
        juan = Mesero(nombre="Juan")
        pedro = Mesero(nombre="Pedro")
        db.session.add_all([ana, juan, pedro])
        db.session.flush()

        db.session.add(MeseroTurno(mesero_id=ana.id, orden_turno=1, activo=True))
        db.session.add(MeseroTurno(mesero_id=juan.id, orden_turno=2, activo=True))
        db.session.add(MeseroTurno(mesero_id=pedro.id, orden_turno=3, activo=True))

        mesas_normales = [
            Mesa(numero=31, pos_x=0, pos_y=0, capacidad=4, es_balcon=False),
            Mesa(numero=32, pos_x=0, pos_y=0, capacidad=4, es_balcon=False),
            Mesa(numero=33, pos_x=0, pos_y=0, capacidad=4, es_balcon=False),
        ]
        mesas_balcon = [
            Mesa(numero=20, pos_x=0, pos_y=0, capacidad=3, es_balcon=True),
            Mesa(numero=23, pos_x=0, pos_y=0, capacidad=3, es_balcon=True),
        ]
        for m in mesas_normales + mesas_balcon:
            db.session.add(m)
        db.session.flush()

        for m in mesas_normales + mesas_balcon:
            db.session.add(MesaEstado(mesa_id=m.id, estado="libre"))

        db.session.add(TurnoActual(id=1, mesero_index=0))
        db.session.commit()

        yield app


@pytest.fixture()
def client_con_datos(app_con_datos):
    """Cliente de pruebas HTTP, sobre la app ya poblada con datos base."""
    return app_con_datos.test_client()

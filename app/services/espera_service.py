"""
Lógica de negocio de la sala de espera (gente SIN mesa todavía).

Regla del negocio: cola FIFO pura. Se atiende primero a quien llegó
antes. No existen prioridades especiales aquí.

El balcón NO se resuelve contra esta cola directamente: primero se
resuelve contra la fila de candidatos a cambio (ver candidato_balcon_
service.py), que es gente ya sentada en una mesa normal. Esta cola
general solo entra en juego si esa fila de candidatos está vacía.
"""

from app.extensions import db
from app.models import Espera


def agregar_a_espera(nombre_grupo: str, num_personas: int) -> Espera:
    """Agrega un grupo nuevo al final de la cola de espera."""
    grupo = Espera(nombre_grupo=nombre_grupo, num_personas=num_personas)
    db.session.add(grupo)
    db.session.commit()
    return grupo


def cola_espera_general() -> list[Espera]:
    """Cola FIFO completa de grupos esperando, en orden de llegada."""
    return (
        Espera.query.filter_by(atendido=False)
        .order_by(Espera.hora_llegada)
        .all()
    )


def siguiente_en_espera() -> Espera | None:
    """
    El siguiente grupo a sentar cuando se libera CUALQUIER mesa
    (normal o, en su defecto, balcón si no hay candidatos en la fila
    de cambio). Es FIFO puro: el primero de toda la cola.
    """
    return (
        Espera.query.filter_by(atendido=False)
        .order_by(Espera.hora_llegada)
        .first()
    )


def obtener_o_error(espera_id: int) -> Espera:
    """Devuelve el grupo de espera o lanza ValueError si no existe."""
    grupo = db.session.get(Espera, espera_id)
    if grupo is None:
        raise ValueError(f"Grupo de espera {espera_id} no existe.")
    return grupo


def marcar_atendido(espera_id: int) -> None:
    """Saca a un grupo de la cola de espera porque ya fue sentado."""
    grupo = obtener_o_error(espera_id)
    grupo.atendido = True
    db.session.commit()

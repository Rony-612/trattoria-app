"""
Lógica de negocio de la fila de candidatos a cambio de balcón.

Reglas del negocio:
- Cuando la host sienta a un grupo en una mesa NORMAL (no balcón),
  ese grupo entra automáticamente a esta fila, SIEMPRE Y CUANDO su
  num_personas <= 5 (si son más, nunca calificarían, así que no se
  registran).
- El orden de la fila es el orden en que se sentaron (FIFO por
  entrada_en), totalmente independiente de la cola de espera de gente
  sin mesa.
- Cuando se libera una mesa de balcón, se ofrece al primero de esta
  fila. Si acepta, se cambia y sale de la fila. Si rechaza, sale de
  la fila igual (se queda en su mesa actual) y se ofrece al siguiente.
- Si la mesa de origen se libera antes de que le toque turno de
  balcón (el grupo se fue), debe salir de la fila también.
"""

from app.extensions import db
from app.models import CandidatoBalcon, Mesa

CAPACIDAD_MAXIMA_BALCON = 5


def registrar_candidato_si_aplica(mesa_id: int, num_personas: int) -> CandidatoBalcon | None:
    """
    Se llama automáticamente al ocupar una mesa normal. Si la mesa es
    de balcón, o si el grupo tiene más de 5 personas, no se registra
    nada (nunca calificaría para el cambio).
    """
    mesa = db.session.get(Mesa, mesa_id)
    if mesa is None:
        raise ValueError(f"Mesa {mesa_id} no existe.")

    if mesa.es_balcon:
        return None
    if num_personas > CAPACIDAD_MAXIMA_BALCON:
        return None

    candidato = CandidatoBalcon(mesa_id=mesa_id, activo=True)
    db.session.add(candidato)
    db.session.commit()
    return candidato


def fila_candidatos() -> list[CandidatoBalcon]:
    """Fila completa de candidatos activos, en orden de llegada (FIFO)."""
    return (
        CandidatoBalcon.query.filter_by(activo=True)
        .order_by(CandidatoBalcon.entrada_en)
        .all()
    )


def siguiente_candidato() -> CandidatoBalcon | None:
    """El primero de la fila, a quien se le debe ofrecer el balcón."""
    return (
        CandidatoBalcon.query.filter_by(activo=True)
        .order_by(CandidatoBalcon.entrada_en)
        .first()
    )


def salir_de_fila(mesa_id: int) -> None:
    """
    Saca a la mesa de la fila de candidatos, sin importar la razón
    (aceptó el cambio, rechazó la oferta, o se desocupó la mesa antes
    de que le tocara turno). Si no estaba en la fila, no hace nada.
    """
    candidato = CandidatoBalcon.query.filter_by(mesa_id=mesa_id, activo=True).first()
    if candidato is not None:
        candidato.activo = False
        db.session.commit()


def rechazar_oferta_balcon(candidato_id: int) -> CandidatoBalcon | None:
    """
    El grupo de candidato_id rechazó el cambio a balcón: se queda en
    su mesa actual y sale de la fila. Devuelve el siguiente candidato
    (si hay) para que la UI le haga la oferta a él.
    """
    candidato = db.session.get(CandidatoBalcon, candidato_id)
    if candidato is None:
        raise ValueError(f"Candidato {candidato_id} no existe.")
    candidato.activo = False
    db.session.commit()
    return siguiente_candidato()

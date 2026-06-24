"""
Endpoints de la fila de candidatos a cambio de balcón.

Recordatorio de la regla de negocio (ver candidato_balcon_service.py
para el detalle completo): el registro a esta fila es AUTOMÁTICO al
ocupar una mesa normal con <=5 personas (lo hace mesa_service, no hay
endpoint para "agregar" un candidato a mano). Esta API solo expone:
  - consultar la fila
  - resolver un rechazo de la oferta (el aceptar se resuelve con
    POST /api/mesa/<mesa_origen_id>/cambiar-a-balcon)
"""

from flask import jsonify

from app.routes import api_bp
from app.routes._helpers import emitir_y_responder, manejar_errores_negocio
from app.services import candidato_balcon_service


@api_bp.route("/candidatos-balcon", methods=["GET"])
def listar_candidatos_balcon():
    """Fila completa de candidatos a cambio de balcón, en orden FIFO."""
    return (
        jsonify([c.to_dict() for c in candidato_balcon_service.fila_candidatos()]),
        200,
    )


@api_bp.route("/candidatos-balcon/siguiente", methods=["GET"])
def siguiente_candidato_balcon():
    """
    El primero de la fila — a quien le toca recibir la oferta del
    balcón cuando se libera uno. Devuelve null si la fila está vacía
    (en ese caso, la sugerencia de mesa_service cae a la cola de
    espera general).
    """
    candidato = candidato_balcon_service.siguiente_candidato()
    return jsonify(candidato.to_dict() if candidato else None), 200


@api_bp.route("/candidatos-balcon/<int:candidato_id>/rechazar", methods=["POST"])
@manejar_errores_negocio
def rechazar_oferta_balcon(candidato_id):
    """
    El grupo de candidato_id rechazó la oferta de cambiarse a balcón:
    sale de la fila y se queda en su mesa actual (esta ruta NO toca
    el estado de ninguna mesa, solo la fila).

    Devuelve el siguiente candidato (si hay alguno) para que la UI le
    haga la oferta a él automáticamente.
    """
    siguiente = candidato_balcon_service.rechazar_oferta_balcon(candidato_id)
    return emitir_y_responder(
        {"siguiente_candidato": siguiente.to_dict() if siguiente else None}, 200
    )

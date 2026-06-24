"""
Endpoints de la cola de espera general (gente SIN mesa todavía).

FIFO puro, sin prioridades — ver espera_service.py para la regla de
negocio completa.
"""

from flask import jsonify, request

from app.routes import api_bp
from app.routes._helpers import (
    cuerpo_json_requerido,
    emitir_y_responder,
    manejar_errores_negocio,
)
from app.services import espera_service


@api_bp.route("/espera", methods=["GET"])
def listar_espera():
    """Cola de espera completa, en orden FIFO de llegada."""
    return jsonify([e.to_dict() for e in espera_service.cola_espera_general()]), 200


@api_bp.route("/espera", methods=["POST"])
@manejar_errores_negocio
def agregar_a_espera():
    """
    Agrega un grupo nuevo al final de la cola de espera.

    Body JSON: nombre_grupo (str, requerido), num_personas (int, requerido).
    """
    data, error = cuerpo_json_requerido(request, ["nombre_grupo", "num_personas"])
    if error:
        return error

    grupo = espera_service.agregar_a_espera(
        nombre_grupo=data["nombre_grupo"], num_personas=data["num_personas"]
    )
    return emitir_y_responder(grupo.to_dict(), 201)


@api_bp.route("/espera/<int:espera_id>/atendido", methods=["POST"])
@manejar_errores_negocio
def marcar_atendido(espera_id):
    """
    Saca a un grupo de la cola de espera sin sentarlo en ninguna mesa
    (ej. se cansó de esperar y se fue). Para sentarlo normalmente, se
    usa /api/mesa/<id>/ocupar con espera_id en el body, que ya marca
    esto automáticamente.
    """
    espera_service.marcar_atendido(espera_id)
    return emitir_y_responder({"espera_id": espera_id, "atendido": True}, 200)

"""Endpoints para unir/separar mesas físicas en grupos de 2 o más."""

from flask import jsonify, request

from app.routes import api_bp
from app.routes._helpers import (
    cuerpo_json_requerido,
    emitir_y_responder,
    manejar_errores_negocio,
)
from app.serializers import grupo_mesas_unidas_a_dict
from app.services import mesa_unida_service


@api_bp.route("/mesas-unidas", methods=["GET"])
def listar_mesas_unidas():
    """Todos los grupos de mesas unidas activos en este momento."""
    return (
        jsonify(
            [grupo_mesas_unidas_a_dict(g) for g in mesa_unida_service.grupos_activos()]
        ),
        200,
    )


@api_bp.route("/mesas-unidas/unir", methods=["POST"])
@manejar_errores_negocio
def unir_mesas():
    """
    Une 2 o más mesas en un solo grupo.

    Body JSON: mesa_ids (list[int], requerido, mínimo 2 elementos).

    Si alguna de las mesas ya está en un grupo activo, ese grupo se
    extiende con las mesas nuevas en vez de crear uno duplicado (así
    se puede agregar una mesa más a una unión existente).
    No cambia el estado de las mesas; eso se hace por separado al
    ocupar/sentar al grupo.
    """
    data, error = cuerpo_json_requerido(request, ["mesa_ids"])
    if error:
        return error

    mesa_ids = data["mesa_ids"]
    if not isinstance(mesa_ids, list) or len(mesa_ids) < 2:
        return jsonify({"error": "mesa_ids debe ser una lista con al menos 2 mesas."}), 400

    grupo = mesa_unida_service.unir_mesas(mesa_ids)
    return emitir_y_responder(grupo_mesas_unidas_a_dict(grupo), 201)


@api_bp.route("/mesas-unidas/separar", methods=["POST"])
@manejar_errores_negocio
def separar_mesa():
    """
    Saca una mesa de su grupo de unión (las demás del grupo siguen
    unidas entre sí). Si el grupo queda con menos de 2 mesas, se
    disuelve por completo.

    Body JSON: mesa_id (int, requerido).
    """
    data, error = cuerpo_json_requerido(request, ["mesa_id"])
    if error:
        return error

    encontrada = mesa_unida_service.separar_mesa(data["mesa_id"])
    if not encontrada:
        return jsonify({"error": "Esa mesa no está en ningún grupo de unión."}), 404
    return emitir_y_responder({"separada": True}, 200)


@api_bp.route("/mesas-unidas/<int:grupo_id>/disolver", methods=["POST"])
@manejar_errores_negocio
def disolver_grupo(grupo_id):
    """Disuelve un grupo completo de una sola vez (todas sus mesas quedan sin unión)."""
    encontrado = mesa_unida_service.disolver_grupo(grupo_id)
    if not encontrado:
        return jsonify({"error": "Ese grupo no existe o ya no está activo."}), 404
    return emitir_y_responder({"disuelto": True}, 200)

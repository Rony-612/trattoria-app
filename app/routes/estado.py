"""GET /api/estado — snapshot completo del turno."""

from flask import jsonify

from app.routes import api_bp
from app.serializers import estado_completo


@api_bp.route("/estado", methods=["GET"])
def obtener_estado():
    """
    Devuelve el snapshot completo: mesas (con su estado vivo),
    meseros, cola de espera, fila de candidatos a balcón y mesas
    unidas. Es el único GET que el frontend necesita para pintar
    todo el croquis; también es el mismo payload que se reenvía por
    SocketIO en el evento 'estado_actualizado'.

    Útil además como respaldo si el cliente prefiere polling en vez
    de (o además de) SocketIO.
    """
    return jsonify(estado_completo()), 200

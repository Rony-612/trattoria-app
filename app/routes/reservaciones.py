"""
Endpoints de reservaciones del día.
"""
from flask import jsonify, request
from app.extensions import db
from app.routes import api_bp
from app.routes._helpers import cuerpo_json_requerido, manejar_errores_negocio
from app.models.reservacion import Reservacion


@api_bp.route("/reservaciones", methods=["GET"])
def listar_reservaciones():
    """Lista reservaciones activas del día (no canceladas ni atendidas)."""
    reservas = Reservacion.query.filter_by(atendida=False, cancelada=False)\
        .order_by(Reservacion.hora_reserva).all()
    return jsonify([r.to_dict() for r in reservas]), 200


@api_bp.route("/reservaciones", methods=["POST"])
@manejar_errores_negocio
def crear_reservacion():
    """Crea una reservación nueva."""
    data, error = cuerpo_json_requerido(request, ["nombre", "num_personas", "hora_reserva"])
    if error:
        return error

    reserva = Reservacion(
        nombre=data["nombre"].strip(),
        telefono=data.get("telefono", "").strip(),
        num_personas=int(data["num_personas"]),
        hora_reserva=data["hora_reserva"],
    )
    db.session.add(reserva)
    db.session.commit()
    return jsonify(reserva.to_dict()), 201


@api_bp.route("/reservaciones/<int:res_id>/cancelar", methods=["POST"])
@manejar_errores_negocio
def cancelar_reservacion(res_id):
    """Cancela una reservación."""
    reserva = db.session.get(Reservacion, res_id)
    if not reserva:
        return jsonify({"error": "Reservación no encontrada"}), 404
    reserva.cancelada = True
    db.session.commit()
    return jsonify(reserva.to_dict()), 200


@api_bp.route("/reservaciones/<int:res_id>/atendida", methods=["POST"])
@manejar_errores_negocio
def marcar_atendida(res_id):
    """Marca reservación como atendida (cliente ya fue sentado)."""
    reserva = db.session.get(Reservacion, res_id)
    if not reserva:
        return jsonify({"error": "Reservación no encontrada"}), 404
    reserva.atendida = True
    db.session.commit()
    return jsonify(reserva.to_dict()), 200

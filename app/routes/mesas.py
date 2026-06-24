"""
Endpoints sobre una mesa individual: ocupar, liberar, reservar,
cancelar reserva y confirmar cambio a balcón.

Todas estas operaciones cambian el estado visible del croquis, así
que todas terminan en emitir_y_responder() para que el resto de
dispositivos conectados (otros celulares de la host, si hubiera más
de uno) se actualicen en tiempo real.
"""

from flask import jsonify, request
from app.extensions import db

from app.routes import api_bp
from app.routes._helpers import (
    cuerpo_json_requerido,
    emitir_y_responder,
    manejar_errores_negocio,
)
from app.serializers import mesa_a_dict
from app.services import mesa_service
from app.models import Mesa


def _mesa_o_404(mesa_id: int):
    mesa = db.session.get(Mesa, mesa_id)
    if mesa is None:
        return None, (jsonify({"error": f"Mesa {mesa_id} no existe."}), 404)
    return mesa, None


@api_bp.route("/mesa/<int:mesa_id>/ocupar", methods=["POST"])
@manejar_errores_negocio
def ocupar_mesa(mesa_id):
    """
    Sienta a un grupo en una mesa libre.

    Body JSON:
      cliente_nombre (str, requerido)
      num_personas (int, requerido)
      mesero_id (int, opcional) — si se omite, se asigna automático
        el siguiente del ciclo FIFO.
      espera_id (int, opcional) — si este grupo venía de la cola de
        espera, lo marca como atendido ahí.

    Si la mesa es normal (no balcón) y num_personas <= 5, el grupo
    entra automáticamente a la fila de candidatos a cambio de balcón
    (esto lo hace mesa_service, no esta vista).
    """
    data, error = cuerpo_json_requerido(request, ["cliente_nombre", "num_personas"])
    if error:
        return error

    estado = mesa_service.ocupar_mesa(
        mesa_id=mesa_id,
        cliente_nombre=data["cliente_nombre"],
        num_personas=data["num_personas"],
        mesero_id=data.get("mesero_id"),
        espera_id=data.get("espera_id"),
    )
    mesa = db.session.get(Mesa, mesa_id)
    return emitir_y_responder(mesa_a_dict(mesa), 200)


@api_bp.route("/mesa/<int:mesa_id>/liberar", methods=["POST"])
@manejar_errores_negocio
def liberar_mesa(mesa_id):
    """
    Libera una mesa ocupada. Guarda el servicio en el historial
    (a menos que se mande descartar_historial=true, ej. error de
    captura).

    Devuelve, además del estado de la mesa, la sugerencia de a quién
    ofrecérsela a continuación (candidato a balcón o cola de espera,
    según corresponda) para que la host decida desde la UI — esta
    ruta NO sienta a nadie automáticamente.
    """
    data = request.get_json(silent=True) or {}
    descartar = bool(data.get("descartar_historial", False))

    sugerencia = mesa_service.liberar_mesa(mesa_id, descartar_historial=descartar)
    mesa = db.session.get(Mesa, mesa_id)
    return emitir_y_responder(
        {"mesa": mesa_a_dict(mesa), "sugerencia": sugerencia}, 200
    )


@api_bp.route("/mesa/<int:mesa_id>/reservar", methods=["POST"])
@manejar_errores_negocio
def reservar_mesa(mesa_id):
    """
    Marca una mesa libre como reservada (sin mesero ni hora de
    ocupación todavía; eso se define cuando el cliente llega y se le
    ocupa formalmente con /ocupar).

    Body JSON: cliente_nombre (str), num_personas (int).
    """
    data, error = cuerpo_json_requerido(request, ["cliente_nombre", "num_personas"])
    if error:
        return error

    mesa_service.reservar_mesa(
        mesa_id=mesa_id,
        cliente_nombre=data["cliente_nombre"],
        num_personas=data["num_personas"],
    )
    mesa = db.session.get(Mesa, mesa_id)
    return emitir_y_responder(mesa_a_dict(mesa), 200)


@api_bp.route("/mesa/<int:mesa_id>/cancelar-reserva", methods=["POST"])
@manejar_errores_negocio
def cancelar_reserva(mesa_id):
    """Regresa una mesa reservada a libre (el cliente no llegó, etc.)."""
    mesa_service.cancelar_reserva(mesa_id)
    mesa = db.session.get(Mesa, mesa_id)
    return emitir_y_responder(mesa_a_dict(mesa), 200)


@api_bp.route("/mesa/<int:mesa_id>/confirmar-llegada", methods=["POST"])
@manejar_errores_negocio
def confirmar_llegada(mesa_id):
    """
    El cliente de una mesa RESERVADA llegó: la pasa a 'ocupada' sin
    volver a pedir nombre/num_personas (ya se capturaron al reservar).

    Body JSON: mesero_id (int, opcional) — si se omite, se asigna el
    siguiente del ciclo FIFO.
    """
    data = request.get_json(silent=True) or {}
    mesa_service.confirmar_llegada_reserva(mesa_id, mesero_id=data.get("mesero_id"))
    mesa = db.session.get(Mesa, mesa_id)
    return emitir_y_responder(mesa_a_dict(mesa), 200)


@api_bp.route("/mesa/<int:mesa_id>/cambiar-a-balcon", methods=["POST"])
@manejar_errores_negocio
def cambiar_a_balcon(mesa_id):
    """
    Confirma que el grupo sentado en `mesa_id` (mesa normal, en la
    fila de candidatos) ACEPTÓ cambiarse a una mesa de balcón.

    Body JSON: mesa_balcon_id (int, requerido) — la mesa de balcón
    libre a la que se mueve el grupo.

    `mesa_id` en la URL es la mesa de ORIGEN (normal); esto es a
    propósito para que la ruta se lea como "esta mesa se cambia a
    balcón", en paralelo con /ocupar, /liberar, /reservar.
    """
    data, error = cuerpo_json_requerido(request, ["mesa_balcon_id"])
    if error:
        return error

    resultado = mesa_service.cambiar_a_balcon(
        mesa_origen_id=mesa_id, mesa_balcon_id=data["mesa_balcon_id"]
    )
    return emitir_y_responder(resultado, 200)

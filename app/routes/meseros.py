"""
Endpoints de meseros: catálogo permanente + activación por turno.

Flujo real de la host al iniciar un día:
1. GET /meseros/catalogo -> ve a todos los que han trabajado alguna vez
2. Por cada uno que llegó hoy, en el orden en que van llegando:
   POST /meseros/turno/activar {mesero_id}
3. Si llega alguien nuevo que no está en el catálogo:
   POST /meseros/turno/agregar {nombre}
4. Si alguien se va a media turno:
   POST /meseros/turno/<mesero_id>/desactivar
5. Al cerrar el día (opcional, antes de abrir uno nuevo):
   POST /meseros/turno/reiniciar
"""

from flask import jsonify, request

from app.routes import api_bp
from app.routes._helpers import (
    emitir_y_responder,
    manejar_errores_negocio,
    cuerpo_json_requerido,
)
from app.services import mesero_service


@api_bp.route("/meseros/catalogo", methods=["GET"])
def listar_catalogo():
    """
    Todos los meseros que han trabajado alguna vez en el restaurante,
    por nombre. Para que la host elija de aquí a quién activar hoy.
    """
    meseros = mesero_service.catalogo_completo()
    return jsonify([m.to_dict() for m in meseros]), 200


@api_bp.route("/meseros/turno", methods=["GET"])
def listar_turno_actual():
    """
    Meseros activos e inactivos del turno de HOY, en el orden en que
    fueron llegando. Esto es lo que la host ve en el panel de gestión
    del día (incluye a quienes se retiraron a media turno, marcados
    activo=false, para que se vea que llegaron pero ya no están).
    """
    turnos = mesero_service.meseros_del_turno_actual()
    return jsonify([t.to_dict() for t in turnos]), 200


@api_bp.route("/meseros/turno/activar", methods=["POST"])
@manejar_errores_negocio
def activar_mesero_en_turno():
    """
    Activa para el turno de hoy a un mesero que YA está en el
    catálogo. Se le asigna automáticamente el siguiente lugar en el
    orden de llegada de hoy (la host no escribe el número, solo elige
    el nombre en el orden en que van llegando).

    Body: {"mesero_id": 3}
    """
    data, error = cuerpo_json_requerido(request, ["mesero_id"])
    if error:
        return error

    turno = mesero_service.activar_mesero_en_turno(data["mesero_id"])
    return emitir_y_responder(turno.to_dict(), 201)


@api_bp.route("/meseros/turno/agregar", methods=["POST"])
@manejar_errores_negocio
def agregar_y_activar_mesero():
    """
    Para un mesero que NO está en el catálogo todavía: lo crea ahí
    (para poder usarlo en futuros turnos) y lo activa de inmediato en
    el turno de hoy, en el siguiente lugar del orden de llegada.

    Body: {"nombre": "Luis"}
    """
    data, error = cuerpo_json_requerido(request, ["nombre"])
    if error:
        return error

    turno = mesero_service.agregar_y_activar_mesero(data["nombre"].strip())
    return emitir_y_responder(turno.to_dict(), 201)


@api_bp.route("/meseros/turno/<int:mesero_id>/desactivar", methods=["POST"])
@manejar_errores_negocio
def desactivar_mesero_del_turno(mesero_id):
    """
    El mesero se retira a media turno (o se activó por error). Sigue
    apareciendo en la lista de hoy pero ya no recibe mesas nuevas del
    ciclo FIFO.
    """
    mesero_service.desactivar_mesero_del_turno(mesero_id)
    return emitir_y_responder({"mesero_id": mesero_id, "activo": False}, 200)


@api_bp.route("/meseros/turno/reiniciar", methods=["POST"])
@manejar_errores_negocio
def reiniciar_turno():
    """
    Vacía completamente la lista de meseros activos de hoy, para
    arrancar un turno/día nuevo desde cero. El catálogo permanente NO
    se borra. Pensado para usarse al cerrar el día o antes de abrir
    el siguiente.
    """
    mesero_service.iniciar_turno_nuevo()
    return emitir_y_responder({"reiniciado": True}, 200)


@api_bp.route("/meseros/siguiente", methods=["GET"])
def vista_previa_siguiente_mesero():
    """
    Quién recibiría la siguiente mesa SIN avanzar el puntero del
    ciclo. Útil para mostrar en la UI "le toca a Juan" antes de que
    la host confirme sentando al grupo.
    """
    mesero = mesero_service.vista_previa_siguiente_mesero()
    return jsonify(mesero.to_dict() if mesero else None), 200

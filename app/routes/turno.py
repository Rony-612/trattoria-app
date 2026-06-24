"""
Endpoint de cierre de turno: el botón "Cerrar día" de la host.

Maneja MesasOcupadasError aparte (no con el decorador genérico
manejar_errores_negocio) porque necesita devolver el detalle
estructurado de qué mesas están ocupadas, no solo un mensaje de texto,
para que el frontend pueda mostrar la lista exacta y ofrecer el botón
de "cerrar igual" (forzar=true).
"""

from flask import jsonify, request

from app.routes import api_bp
from app.routes._helpers import emitir_y_responder
from app.services import turno_service


@api_bp.route("/turno/cerrar", methods=["POST"])
def cerrar_turno():
    """
    Cierra el turno actual: resetea mesas reservadas a libres, vacía
    la lista de meseros activos de hoy, y resetea el ciclo FIFO.

    Body JSON opcional: {"forzar": true}

    Si hay mesas OCUPADAS y no se manda forzar=true, responde 409 con
    el detalle de cuáles son, sin cerrar nada. Si se manda forzar=true,
    esas mesas se liberan igual (con su historial registrado, cortado
    a la hora del cierre).
    """
    data = request.get_json(silent=True) or {}
    forzar = bool(data.get("forzar", False))

    try:
        resultado = turno_service.cerrar_turno(forzar=forzar)
    except turno_service.MesasOcupadasError as exc:
        return (
            jsonify(
                {
                    "error": str(exc),
                    "mesas_ocupadas": exc.mesas_ocupadas,
                    "se_puede_forzar": True,
                }
            ),
            409,
        )

    return emitir_y_responder(resultado, 200)

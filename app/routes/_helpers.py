"""
Helpers compartidos por todas las rutas de la API.

Centraliza dos cosas que se repetirían en cada endpoint:
  1. Convertir excepciones de los servicios en respuestas JSON con el
     código HTTP correcto, en vez de un try/except idéntico copiado
     en cada vista.
  2. Reemitir el estado completo por SocketIO después de cualquier
     operación que cambie algo (ocupar, liberar, etc.), así la host
     nunca tiene que refrescar manualmente desde otro dispositivo.
"""

from functools import wraps

from flask import jsonify

from app.services.mesa_service import MesaNoExisteError, MesaNoDisponibleError
from app.services.mesero_service import (
    SinMeserosActivosError,
    MeseroYaActivoError,
    MeseroNoEnTurnoError,
)
from app.services.mesa_unida_service import (
    MesaNoExisteError as MesaUnidaNoExisteError,
    UnionInvalidaError,
)

# Mapa de excepción de negocio -> código HTTP. 404 para "no existe",
# 409 (conflicto) para "existe pero no se puede hacer esta operación
# en su estado actual", 400 para entrada inválida del cliente.
_MAPA_ERRORES = {
    MesaNoExisteError: 404,
    MesaUnidaNoExisteError: 404,
    ValueError: 404,  # los *_service usan ValueError para "id no existe"
    MesaNoDisponibleError: 409,
    SinMeserosActivosError: 409,
    MeseroYaActivoError: 409,
    MeseroNoEnTurnoError: 404,
    UnionInvalidaError: 400,
}


def manejar_errores_negocio(vista):
    """
    Decorador para rutas: atrapa las excepciones conocidas de la capa
    de servicios y las convierte en JSON {"error": "..."} con el
    código HTTP adecuado, en vez de un 500 genérico.
    """

    @wraps(vista)
    def envoltura(*args, **kwargs):
        try:
            return vista(*args, **kwargs)
        except tuple(_MAPA_ERRORES.keys()) as exc:
            codigo = _MAPA_ERRORES[type(exc)]
            return jsonify({"error": str(exc)}), codigo

    return envoltura


def emitir_y_responder(payload: dict, codigo: int = 200):
    """
    Reemite el estado completo por SocketIO (para todos los demás
    clientes conectados) y devuelve `payload` como respuesta HTTP al
    cliente que hizo la petición.
    """
    from app.sockets import emitir_estado_actualizado

    emitir_estado_actualizado()
    return jsonify(payload), codigo


def cuerpo_json_requerido(request, campos_requeridos: list[str]) -> tuple[dict | None, tuple | None]:
    """
    Lee el JSON del request y valida que estén todos los campos
    requeridos. Devuelve (data, None) si todo bien, o
    (None, (response, codigo)) si falta algo o el body no es JSON
    válido, para que la vista pueda hacer:

        data, error = cuerpo_json_requerido(request, ["x", "y"])
        if error:
            return error
    """
    data = request.get_json(silent=True)
    if data is None:
        return None, (jsonify({"error": "Se esperaba un body JSON."}), 400)

    faltantes = [c for c in campos_requeridos if c not in data or data[c] in (None, "")]
    if faltantes:
        return None, (
            jsonify({"error": f"Faltan campos requeridos: {', '.join(faltantes)}"}),
            400,
        )
    return data, None

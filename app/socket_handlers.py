"""
Manejadores de eventos SocketIO.

Por ahora solo maneja la conexión: cuando un celular se conecta (abre
la app o recarga), le manda el snapshot completo del turno de
inmediato, sin que tenga que esperar al siguiente cambio de alguien
más para ver algo en pantalla.

El resto de la comunicación es unidireccional servidor->cliente: las
mutaciones (ocupar, liberar, etc.) siempre se hacen por HTTP normal
(app/routes/), y es _esas_ rutas las que disparan el evento
'estado_actualizado' hacia TODOS los clientes (ver app/sockets.py).
No se reciben mutaciones por evento de socket a propósito, para tener
un solo camino de escritura (HTTP) y no duplicar la validación de
negocio en dos protocolos distintos.
"""

from flask import current_app

from app.serializers import estado_completo
from app.sockets import socketio


@socketio.on("connect")
def manejar_conexion():
    with current_app.app_context():
        socketio.emit("estado_actualizado", estado_completo())

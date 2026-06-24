"""
Instancia única de Flask-SocketIO, registrada contra la app en
app/__init__.py (mismo patrón que app/extensions.py con db).

Se separa de extensions.py a propósito: SocketIO necesita la app de
Flask completa (no solo init_app) para algunas configuraciones, y
mantenerlo aparte deja claro qué es "datos" (db) vs "tiempo real"
(socketio) al leer el código.
"""

from flask_socketio import SocketIO

# async_mode="threading" evita depender de eventlet/gevent (no están
# en requirements.txt); suficiente para el volumen de un turno real
# de restaurante servido desde un celular.
socketio = SocketIO(cors_allowed_origins="*", async_mode="threading")


def emitir_estado_actualizado(app=None):
    """
    Reemite el snapshot completo del turno a todos los clientes
    conectados. Se llama después de CUALQUIER operación que cambie
    el estado visible (ocupar, liberar, reservar, unir mesas, etc.).

    Reconstruir el estado completo (en vez de mandar solo el diff) es
    deliberado: con ~22 mesas el payload es pequeño, y así el frontend
    nunca puede quedar desincronizado por perderse un evento.
    """
    from app.serializers import estado_completo

    socketio.emit("estado_actualizado", estado_completo())

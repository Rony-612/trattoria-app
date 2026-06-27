"""
Punto de entrada para correr el servidor en desarrollo.

Importante: se usa socketio.run() en vez de app.run() — es lo que
arranca el servidor con soporte para WebSockets/SocketIO. Si se usa
`flask run` o `app.run()` normal, SocketIO seguirá funcionando pero
caerá a polling de larga duración en vez de WebSocket real (Flask-
SocketIO hace ese fallback automático, pero es menos eficiente).

Uso:
    python run.py
    -> abre el servidor en http://0.0.0.0:5000 (accesible desde el
       celular de la host si está en la misma red Wi-Fi que la
       computadora, usando la IP local de la computadora en vez de
       0.0.0.0).
"""

import os
from app import create_app
from app.sockets import socketio

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    socketio.run(app, host="0.0.0.0", port=port, debug=False, allow_unsafe_werkzeug=True)

import os

from flask import Flask

from app.config import Config, INSTANCE_DIR
from app.extensions import db
from app.sockets import socketio


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Asegura que /instance exista antes de que SQLite intente crear el archivo .db
    os.makedirs(INSTANCE_DIR, exist_ok=True)

    db.init_app(app)
    socketio.init_app(app)

    with app.app_context():
        # Importa los modelos para que queden registrados en los metadatos
        # de SQLAlchemy antes de cualquier create_all()
        from app import models  # noqa: F401

    # Fase 3: API HTTP + eventos SocketIO en tiempo real
    from app.routes import api_bp

    app.register_blueprint(api_bp)

    # Fase 4: frontend (croquis interactivo)
    from app.views import vistas_bp

    app.register_blueprint(vistas_bp)

    # Registra los manejadores de eventos SocketIO (conexión, etc.)
    from app import socket_handlers  # noqa: F401

    return app

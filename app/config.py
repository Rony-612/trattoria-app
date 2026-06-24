import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(os.path.dirname(BASE_DIR), "instance")


class Config:
    # SQLite vive en /instance/restaurante.db, fuera del código fuente.
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(
        INSTANCE_DIR, "restaurante.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-key-cambiar-en-produccion")

    # Umbral en minutos para marcar una mesa como "lleva mucho tiempo ocupada"
    # (idea extra mencionada en el análisis, configurable aquí)
    MINUTOS_ALERTA_MESA = 60

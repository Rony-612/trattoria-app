from flask import Blueprint

api_bp = Blueprint("api", __name__, url_prefix="/api")

# Importa los submódulos para que sus rutas queden registradas en
# api_bp antes de que app/__init__.py haga el register_blueprint.
from app.routes import estado  # noqa: E402,F401
from app.routes import mesas  # noqa: E402,F401
from app.routes import espera  # noqa: E402,F401
from app.routes import balcon  # noqa: E402,F401
from app.routes import meseros  # noqa: E402,F401
from app.routes import mesas_unidas  # noqa: E402,F401
from app.routes import reportes  # noqa: E402,F401
from app.routes import turno  # noqa: E402,F401
from app.routes import reservaciones  # noqa: E402,F401

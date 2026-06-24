"""
Blueprint de vistas del frontend (Fase 4): sirve la página del
croquis interactivo. Separado de api_bp (que vive en /api) para no
mezclar rutas de datos con rutas de UI.
"""

from flask import Blueprint, render_template

vistas_bp = Blueprint("vistas", __name__)


@vistas_bp.route("/")
def croquis():
    """Página principal: el croquis interactivo de la Trattoria."""
    return render_template("croquis.html")

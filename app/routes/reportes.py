"""
Endpoints de reportes, derivados de HistorialServicio.

Son todos GET de solo lectura (no cambian estado), así que no usan
emitir_y_responder ni necesitan reemitir nada por SocketIO.

Filtros opcionales por query string:
  ?desde=2026-06-22T00:00:00&hasta=2026-06-22T23:59:59

Si no se pasan, se usa todo el historial acumulado.
"""

from datetime import datetime

from flask import jsonify, request

from app.routes import api_bp
from app.services import reporte_service


def _parsear_fecha(valor: str | None) -> datetime | None:
    if not valor:
        return None
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        return None


@api_bp.route("/reportes/resumen", methods=["GET"])
def resumen():
    """
    Métricas agregadas: total de servicios, duración promedio,
    tiempo de espera promedio, % que venía de la cola, total de
    personas atendidas.
    """
    desde = _parsear_fecha(request.args.get("desde"))
    hasta = _parsear_fecha(request.args.get("hasta"))
    return jsonify(reporte_service.resumen_general(desde, hasta)), 200


@api_bp.route("/reportes/meseros", methods=["GET"])
def ranking_meseros():
    """Ranking de meseros por número de servicios completados."""
    desde = _parsear_fecha(request.args.get("desde"))
    hasta = _parsear_fecha(request.args.get("hasta"))
    return jsonify(reporte_service.ranking_meseros(desde, hasta)), 200


@api_bp.route("/reportes/mesas", methods=["GET"])
def ranking_mesas():
    """Ranking de mesas por número de veces ocupada."""
    desde = _parsear_fecha(request.args.get("desde"))
    hasta = _parsear_fecha(request.args.get("hasta"))
    return jsonify(reporte_service.ranking_mesas(desde, hasta)), 200


@api_bp.route("/reportes/completo", methods=["GET"])
def reporte_completo():
    """Los tres anteriores juntos, para pintar la pantalla de reportes en un solo GET."""
    desde = _parsear_fecha(request.args.get("desde"))
    hasta = _parsear_fecha(request.args.get("hasta"))
    return jsonify(reporte_service.reporte_completo(desde, hasta)), 200

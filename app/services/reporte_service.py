"""
Reportes y métricas derivadas de HistorialServicio.

Todas las consultas excluyen los registros marcados descartado=True
(servicios capturados por error, ej. la host ocupó/liberó una mesa
por accidente) — esos no deben contaminar los promedios.

Las funciones aceptan un rango de fechas opcional (desde, hasta) para
poder pedir "el reporte de hoy" o "el reporte de los últimos 7 días"
con la misma lógica. Si no se pasa ningún rango, se usa TODO el
historial acumulado (útil para reportes generales, no solo del día).
"""

from datetime import datetime

from app.extensions import db
from app.models import HistorialServicio, Mesa, Mesero


def _query_base(desde: datetime | None = None, hasta: datetime | None = None, fecha_turno: str | None = None):
    q = HistorialServicio.query.filter_by(descartado=False)
    if fecha_turno is not None:
        q = q.filter(HistorialServicio.fecha_turno == fecha_turno)
    else:
        if desde is not None:
            q = q.filter(HistorialServicio.hora_inicio >= desde)
        if hasta is not None:
            q = q.filter(HistorialServicio.hora_inicio <= hasta)
    return q


def resumen_general(desde: datetime | None = None, hasta: datetime | None = None, fecha_turno: str | None = None) -> dict:
    """
    Métricas agregadas de todo el periodo solicitado:
    - total de servicios completados
    - duración promedio de servicio (minutos)
    - tiempo de espera promedio de quienes venían de la cola (minutos)
    - porcentaje de grupos que venían de la cola de espera vs. que se
      sentaron directo
    - total de personas atendidas
    """
    q = _query_base(desde, hasta, fecha_turno)
    registros = q.all()

    total_servicios = len(registros)
    if total_servicios == 0:
        return {
            "total_servicios": 0,
            "duracion_promedio_minutos": None,
            "tiempo_espera_promedio_minutos": None,
            "pct_venian_de_espera": None,
            "total_personas_atendidas": 0,
        }

    duraciones = [r.duracion_minutos for r in registros if r.duracion_minutos is not None]
    esperas = [
        r.tiempo_espera_minutos
        for r in registros
        if r.venia_de_espera and r.tiempo_espera_minutos is not None
    ]
    venian_de_espera = sum(1 for r in registros if r.venia_de_espera)
    total_personas = sum(r.num_personas or 0 for r in registros)

    return {
        "total_servicios": total_servicios,
        "duracion_promedio_minutos": (
            round(sum(duraciones) / len(duraciones), 1) if duraciones else None
        ),
        "tiempo_espera_promedio_minutos": (
            round(sum(esperas) / len(esperas), 1) if esperas else None
        ),
        "pct_venian_de_espera": round(100 * venian_de_espera / total_servicios, 1),
        "total_personas_atendidas": total_personas,
    }


def ranking_meseros(desde: datetime | None = None, hasta: datetime | None = None, fecha_turno: str | None = None) -> list[dict]:
    """
    Por cada mesero: cuántos servicios completó y su duración promedio,
    ordenado de más a menos servicios. Solo incluye meseros con al
    menos un servicio en el periodo (no llena con ceros a todo el
    catálogo).
    """
    q = _query_base(desde, hasta)
    registros = q.filter(HistorialServicio.mesero_id.isnot(None)).all()

    por_mesero: dict[int, list[HistorialServicio]] = {}
    for r in registros:
        por_mesero.setdefault(r.mesero_id, []).append(r)

    resultado = []
    for mesero_id, regs in por_mesero.items():
        mesero = db.session.get(Mesero, mesero_id)
        duraciones = [r.duracion_minutos for r in regs if r.duracion_minutos is not None]
        resultado.append(
            {
                "mesero_id": mesero_id,
                "nombre": mesero.nombre if mesero else "(desconocido)",
                "total_servicios": len(regs),
                "duracion_promedio_minutos": (
                    round(sum(duraciones) / len(duraciones), 1) if duraciones else None
                ),
                "total_personas_atendidas": sum(r.num_personas or 0 for r in regs),
            }
        )

    resultado.sort(key=lambda r: r["total_servicios"], reverse=True)
    return resultado


def ranking_mesas(desde: datetime | None = None, hasta: datetime | None = None, fecha_turno: str | None = None) -> list[dict]:
    """
    Todas las mesas con sus servicios detallados (num_personas, hora_inicio, hora_fin).
    Incluye mesas sin servicios también.
    """
    q = _query_base(desde, hasta, fecha_turno)
    registros = q.all()

    por_mesa: dict[int, list[HistorialServicio]] = {}
    for r in registros:
        por_mesa.setdefault(r.mesa_id, []).append(r)

    todas_las_mesas = Mesa.query.order_by(Mesa.numero).all()

    resultado = []
    for mesa in todas_las_mesas:
        regs = por_mesa.get(mesa.id, [])
        duraciones = [r.duracion_minutos for r in regs if r.duracion_minutos is not None]
        servicios_detalle = []
        for r in sorted(regs, key=lambda x: x.hora_inicio, reverse=True):
            servicios_detalle.append({
                "num_personas": r.num_personas,
                "hora_inicio": r.hora_inicio.strftime("%H:%M"),
                "hora_fin": r.hora_fin.strftime("%H:%M"),
                "duracion_minutos": r.duracion_minutos,
            })
        resultado.append({
            "mesa_id": mesa.id,
            "mesa_numero": mesa.numero,
            "total_servicios": len(regs),
            "duracion_promedio_minutos": (
                round(sum(duraciones) / len(duraciones), 1) if duraciones else None
            ),
            "servicios": servicios_detalle,
        })

    resultado.sort(key=lambda r: r["total_servicios"], reverse=True)
    return resultado


def reporte_completo(desde: datetime | None = None, hasta: datetime | None = None, fecha_turno: str | None = None) -> dict:
    """Junta las tres vistas en un solo payload, para un solo GET desde el frontend."""
    return {
        "resumen": resumen_general(desde, hasta, fecha_turno),
        "ranking_meseros": ranking_meseros(desde, hasta, fecha_turno),
        "ranking_mesas": ranking_mesas(desde, hasta, fecha_turno),
    }

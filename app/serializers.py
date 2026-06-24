"""
Serializadores centralizados: convierten modelos a dicts listos para
JSON. Se concentran aquí (en vez de repetir en cada ruta) para que el
formato de /api/estado sea siempre consistente, sin importar qué
endpoint lo dispare.
"""

from app.services import mesa_unida_service


def mesa_a_dict(mesa) -> dict:
    """
    Mesa física + su estado vivo, combinados en un solo dict listo
    para el croquis SVG del frontend.
    """
    base = {
        "id": mesa.id,
        "numero": mesa.numero,
        "pos_x": mesa.pos_x,
        "pos_y": mesa.pos_y,
        "capacidad": mesa.capacidad,
        "es_balcon": mesa.es_balcon,
    }
    if mesa.estado is not None:
        base.update(mesa.estado.to_dict())
    else:
        # Defensivo: no debería pasar si el seed corrió bien, pero evita
        # que el croquis truene si a alguna mesa le falta su MesaEstado.
        base.update(
            {
                "estado": "libre",
                "cliente_nombre": None,
                "num_personas": None,
                "mesero_id": None,
                "mesero_nombre": None,
                "hora_ocupacion": None,
                "minutos_transcurridos": None,
            }
        )
    return base


def grupo_mesas_unidas_a_dict(grupo) -> dict:
    return grupo.to_dict()


def estado_completo() -> dict:
    """
    Snapshot completo del turno: todas las mesas, meseros activos del
    turno de hoy, cola de espera, fila de candidatos a balcón y mesas
    unidas. Es lo que devuelve GET /api/estado y lo que se reenvía por
    SocketIO cada vez que algo cambia, para que el frontend nunca
    tenga que pedir pedazos sueltos.

    Nota: "meseros" aquí es la lista del TURNO actual (MeseroTurno,
    incluye activos e inactivos de hoy), no el catálogo completo de
    todos los que han trabajado alguna vez. El catálogo se consulta
    aparte en GET /api/meseros/catalogo, solo cuando la host abre el
    panel de gestión de meseros.
    """
    from app.models import Mesa
    from app.services import espera_service, candidato_balcon_service, mesero_service
    from flask import current_app

    mesas = Mesa.query.order_by(Mesa.numero).all()
    meseros_turno = mesero_service.meseros_del_turno_actual()

    return {
        "mesas": [mesa_a_dict(m) for m in mesas],
        "meseros": [m.to_dict() for m in meseros_turno],
        "cola_espera": [e.to_dict() for e in espera_service.cola_espera_general()],
        "candidatos_balcon": [
            c.to_dict() for c in candidato_balcon_service.fila_candidatos()
        ],
        "mesas_unidas": [
            grupo_mesas_unidas_a_dict(g) for g in mesa_unida_service.grupos_activos()
        ],
        # Umbral de minutos para que el frontend marque una mesa como
        # "lleva mucho tiempo ocupada". Viene de la config del backend
        # para que cambiarlo no requiera tocar el JS.
        "minutos_alerta_mesa": current_app.config.get("MINUTOS_ALERTA_MESA", 60),
    }

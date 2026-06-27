"""
Lógica de negocio de mesas: ocupar, liberar, y la orquestación que
ocurre automáticamente cuando una mesa se libera.

Esta es la pieza central que conecta los sistemas:
  Mesero (FIFO de meseros) <-> Mesa (estado) <-> Espera (sin mesa)
                                              <-> CandidatoBalcon (con mesa normal, candidato a cambio)

Regla clave del balcón (asignación es siempre manual por la host,
nunca automática):
  - Al ocupar una mesa NORMAL, el grupo entra automático a la fila de
    candidatos a balcón si num_personas <= 5.
  - Al liberarse una mesa de BALCÓN, se sugiere primero al primero de
    esa fila de candidatos. Solo si la fila está vacía, se sugiere a
    la cola de espera general (gente sin mesa).
  - Al liberarse una mesa NORMAL, se sugiere directo a la cola de
    espera general (el balcón no participa en mesas normales).
"""

from app.extensions import db
from app.models import Mesa, MesaEstado, HistorialServicio
from app.services.mesero_service import asignar_siguiente_mesero
from app.services import espera_service
from app.services import candidato_balcon_service
from app.services import mesa_unida_service
from app.utils import ahora_utc


class MesaNoExisteError(Exception):
    pass


class MesaNoDisponibleError(Exception):
    """La mesa ya está ocupada o reservada y no se puede ocupar de nuevo."""


def _obtener_mesa_o_error(mesa_id: int) -> Mesa:
    mesa = db.session.get(Mesa, mesa_id)
    if mesa is None:
        raise MesaNoExisteError(f"Mesa {mesa_id} no existe.")
    return mesa


def _cantidad_meseros(num_personas: int) -> int:
    """1 mesero por cada 6 personas completas. Mínimo 1."""
    return max(1, num_personas // 6) if num_personas >= 12 else 1


def ocupar_mesa(
    mesa_id: int,
    cliente_nombre: str,
    num_personas: int,
    mesero_id: int | None = None,
    espera_id: int | None = None,
) -> MesaEstado:
    """
    Ocupa una mesa libre asignando tantos meseros como indique
    _cantidad_meseros(num_personas). Si mesero_id es None (caso normal),
    se toman del ciclo FIFO los que sean necesarios y el puntero avanza
    tantos lugares como meseros se asignaron. Si mesero_id viene dado
    (override manual del frontend), se usa ese como principal y el
    puntero avanza 1.
    """
    from app.services.mesero_service import (
        obtener_turno_actual, _meseros_activos_ordenados
    )

    mesa = _obtener_mesa_o_error(mesa_id)
    estado = mesa.estado

    if estado.estado != "libre":
        raise MesaNoDisponibleError(
            f"Mesa {mesa.numero} no está libre (estado actual: {estado.estado})."
        )

    cantidad = _cantidad_meseros(num_personas)
    activos = _meseros_activos_ordenados()

    if mesero_id is None:
        # Asignar automáticamente `cantidad` meseros consecutivos del FIFO
        if not activos:
            raise Exception("No hay meseros activos en este turno.")
        turno = obtener_turno_actual()
        inicio = turno.mesero_index % len(activos)
        ids_asignados = [
            activos[(inicio + i) % len(activos)].mesero_id
            for i in range(min(cantidad, len(activos)))
        ]
        turno.mesero_index = (inicio + len(ids_asignados)) % len(activos)
        db.session.commit()
        mesero_id = ids_asignados[0]
        meseros_extra = ids_asignados[1:]
    else:
        # Override manual: avanzar el puntero `cantidad` lugares desde el mesero elegido
        meseros_extra = []
        if activos:
            turno = obtener_turno_actual()
            ids = [m.mesero_id for m in activos]
            inicio = ids.index(mesero_id) if mesero_id in ids else turno.mesero_index
            turno.mesero_index = (inicio + cantidad) % len(activos)
            db.session.commit()

    estado.estado = "ocupada"
    estado.cliente_nombre = cliente_nombre
    estado.num_personas = num_personas
    estado.mesero_id = mesero_id
    estado.meseros_extra_ids = ",".join(str(i) for i in meseros_extra) if meseros_extra else None
    estado.hora_ocupacion = ahora_utc()

    if espera_id is not None:
        grupo_espera = espera_service.obtener_o_error(espera_id)
        estado.venia_de_espera = True
        estado.tiempo_espera_minutos_origen = int(
            (ahora_utc() - grupo_espera.hora_llegada).total_seconds() // 60
        )
        espera_service.marcar_atendido(espera_id)
    else:
        estado.venia_de_espera = False
        estado.tiempo_espera_minutos_origen = None

    # Si esta mesa está unida a otra(s), se sentaron juntas precisamente
    # para eso: todas las mesas del grupo se ocupan a la vez, con el
    # mismo cliente y mesero (comparten el servicio).
    for otra_id in mesa_unida_service.grupo_de_mesa(mesa_id):
        if otra_id == mesa_id:
            continue
        otra_estado = _obtener_mesa_o_error(otra_id).estado
        if otra_estado.estado == "libre":
            otra_estado.estado = "ocupada"
            otra_estado.cliente_nombre = cliente_nombre
            otra_estado.num_personas = num_personas
            otra_estado.mesero_id = mesero_id
            otra_estado.meseros_extra_ids = estado.meseros_extra_ids
            otra_estado.hora_ocupacion = estado.hora_ocupacion
            otra_estado.venia_de_espera = estado.venia_de_espera
            otra_estado.tiempo_espera_minutos_origen = estado.tiempo_espera_minutos_origen

    db.session.commit()

    # Entra automáticamente a la fila de candidatos a balcón si aplica
    # (mesa normal y <=5 personas). Si es mesa de balcón o no califica,
    # esta función no hace nada.
    candidato_balcon_service.registrar_candidato_si_aplica(mesa_id, num_personas)

    return estado


def liberar_mesa(mesa_id: int, descartar_historial: bool = False) -> dict:
    """
    Libera una mesa ocupada:
      1. Guarda el registro en HistorialServicio (a menos que se marque
         para descartar, ej. error de captura).
      2. Resetea el estado de la mesa a 'libre'.
      3. Si la mesa estaba en la fila de candidatos a balcón, sale de
         ahí (ya no hay grupo qué cambiar).
      4. Dispara la lógica de "¿quién sigue?" según si la mesa es de
         balcón o normal, y devuelve esa sugerencia para que la UI la
         muestre (la host confirma sentando al grupo en otro endpoint;
         esta función NO sienta automáticamente a nadie).

    Devuelve un dict con la sugerencia de a quién ofrecer la mesa, y
    el tipo de fuente de esa sugerencia ('candidato_balcon' o 'espera'),
    o None si no hay nadie esperando/candidato.
    """
    mesa = _obtener_mesa_o_error(mesa_id)
    estado = mesa.estado

    if estado.estado != "ocupada":
        raise MesaNoDisponibleError(
            f"Mesa {mesa.numero} no está ocupada (estado actual: {estado.estado})."
        )

    if not descartar_historial and estado.hora_ocupacion is not None:
        hora_fin = ahora_utc()
        duracion = int((hora_fin - estado.hora_ocupacion).total_seconds() // 60)
        db.session.add(
            HistorialServicio(
                mesa_id=mesa.id,
                mesero_id=estado.mesero_id,
                num_personas=estado.num_personas,
                hora_inicio=estado.hora_ocupacion,
                hora_fin=hora_fin,
                duracion_minutos=duracion,
                venia_de_espera=estado.venia_de_espera,
                tiempo_espera_minutos=estado.tiempo_espera_minutos_origen,
                descartado=False,
                fecha_turno=hora_fin.strftime("%Y-%m-%d"),
            )
        )

    # Reset del estado de la mesa a libre
    estado.estado = "libre"
    estado.cliente_nombre = None
    estado.num_personas = None
    estado.mesero_id = None
    estado.meseros_extra_ids = None
    estado.hora_ocupacion = None
    estado.venia_de_espera = False
    estado.tiempo_espera_minutos_origen = None

    # Si esta mesa está unida a otra(s) y se ocuparon juntas, se
    # liberan juntas también (no tiene sentido que una quede ocupada
    # con el mismo grupo que ya se fue de la otra).
    for otra_id in mesa_unida_service.grupo_de_mesa(mesa_id):
        if otra_id == mesa_id:
            continue
        otra_estado = _obtener_mesa_o_error(otra_id).estado
        if otra_estado.estado == "ocupada":
            otra_estado.estado = "libre"
            otra_estado.cliente_nombre = None
            otra_estado.num_personas = None
            otra_estado.mesero_id = None
            otra_estado.meseros_extra_ids = None
            otra_estado.hora_ocupacion = None
            otra_estado.venia_de_espera = False
            otra_estado.tiempo_espera_minutos_origen = None
            candidato_balcon_service.salir_de_fila(otra_id)

    db.session.commit()

    # Si esta mesa estaba en la fila de candidatos a balcón (su grupo
    # se fue antes de que le tocara turno), la sacamos de ahí.
    candidato_balcon_service.salir_de_fila(mesa.id)

    # --- Lógica de "¿quién sigue?" ---
    if mesa.es_balcon:
        candidato = candidato_balcon_service.siguiente_candidato()
        if candidato is not None:
            return {
                "mesa_id": mesa.id,
                "fuente": "candidato_balcon",
                "sugerencia": candidato.to_dict(),
            }
        # Nadie en la fila de cambio: cae a la cola de espera general
        siguiente = espera_service.siguiente_en_espera()
        if siguiente is None:
            return {"mesa_id": mesa.id, "fuente": None, "sugerencia": None}
        return {
            "mesa_id": mesa.id,
            "fuente": "espera",
            "sugerencia": siguiente.to_dict(),
        }

    # Mesa normal: el balcón no participa, se ofrece directo a la
    # cola de espera general.
    siguiente = espera_service.siguiente_en_espera()
    if siguiente is None:
        return {"mesa_id": mesa.id, "fuente": None, "sugerencia": None}
    return {
        "mesa_id": mesa.id,
        "fuente": "espera",
        "sugerencia": siguiente.to_dict(),
    }


def cambiar_a_balcon(mesa_origen_id: int, mesa_balcon_id: int) -> dict:
    """
    Confirma que el grupo de mesa_origen_id (una mesa normal, candidata
    a cambio) ACEPTÓ cambiarse a mesa_balcon_id (que debe estar libre).

    Mueve todos los datos del grupo (cliente, num_personas, mesero,
    hora_ocupacion) a la mesa de balcón, libera la mesa de origen
    (sin contarla en historial, fue solo un cambio de mesa, no un
    servicio terminado) y saca al grupo de la fila de candidatos.
    """
    mesa_origen = _obtener_mesa_o_error(mesa_origen_id)
    mesa_balcon = _obtener_mesa_o_error(mesa_balcon_id)

    if mesa_origen.estado.estado != "ocupada":
        raise MesaNoDisponibleError(f"Mesa {mesa_origen.numero} no está ocupada.")
    if mesa_balcon.estado.estado != "libre":
        raise MesaNoDisponibleError(f"Mesa {mesa_balcon.numero} no está libre.")
    if not mesa_balcon.es_balcon:
        raise MesaNoDisponibleError(f"Mesa {mesa_balcon.numero} no es de balcón.")

    origen_estado = mesa_origen.estado
    balcon_estado = mesa_balcon.estado

    # Copia los datos del grupo a la mesa de balcón (conserva
    # hora_ocupacion original: el tiempo de servicio sigue corriendo
    # desde que se sentó, no se reinicia por el cambio de mesa)
    balcon_estado.estado = "ocupada"
    balcon_estado.cliente_nombre = origen_estado.cliente_nombre
    balcon_estado.num_personas = origen_estado.num_personas
    balcon_estado.mesero_id = origen_estado.mesero_id
    balcon_estado.hora_ocupacion = origen_estado.hora_ocupacion
    balcon_estado.venia_de_espera = origen_estado.venia_de_espera
    balcon_estado.tiempo_espera_minutos_origen = origen_estado.tiempo_espera_minutos_origen

    # Libera la mesa de origen SIN registrar historial (no es un
    # servicio terminado, es el mismo grupo que se movió de lugar)
    origen_estado.estado = "libre"
    origen_estado.cliente_nombre = None
    origen_estado.num_personas = None
    origen_estado.mesero_id = None
    origen_estado.meseros_extra_ids = None
    origen_estado.hora_ocupacion = None
    origen_estado.venia_de_espera = False
    origen_estado.tiempo_espera_minutos_origen = None

    db.session.commit()

    # El grupo ya se cambió: sale de la fila de candidatos
    candidato_balcon_service.salir_de_fila(mesa_origen_id)

    return {
        "mesa_origen_id": mesa_origen_id,
        "mesa_balcon_id": mesa_balcon_id,
        "estado_balcon": balcon_estado.to_dict(),
    }


def reservar_mesa(mesa_id: int, cliente_nombre: str, num_personas: int) -> MesaEstado:
    """Marca una mesa como reservada (sin mesero ni hora_ocupacion todavía)."""
    mesa = _obtener_mesa_o_error(mesa_id)
    estado = mesa.estado

    if estado.estado != "libre":
        raise MesaNoDisponibleError(
            f"Mesa {mesa.numero} no está libre (estado actual: {estado.estado})."
        )

    estado.estado = "reservada"
    estado.cliente_nombre = cliente_nombre
    estado.num_personas = num_personas
    db.session.commit()
    return estado


def cancelar_reserva(mesa_id: int) -> MesaEstado:
    """Regresa una mesa reservada a libre (el cliente no llegó, etc.)."""
    mesa = _obtener_mesa_o_error(mesa_id)
    estado = mesa.estado

    if estado.estado != "reservada":
        raise MesaNoDisponibleError(
            f"Mesa {mesa.numero} no está reservada (estado actual: {estado.estado})."
        )

    estado.estado = "libre"
    estado.cliente_nombre = None
    estado.num_personas = None
    db.session.commit()
    return estado


def confirmar_llegada_reserva(mesa_id: int, mesero_id: int | None = None) -> MesaEstado:
    """
    El cliente de una reserva llegó: pasa la mesa de 'reservada' a
    'ocupada', conservando el nombre y num_personas ya capturados al
    reservar (no se vuelven a pedir).

    Existe separado de ocupar_mesa porque esa función exige que la
    mesa esté 'libre'; una reserva ya tiene estado 'reservada', así
    que necesita su propia transición.
    """
    mesa = _obtener_mesa_o_error(mesa_id)
    estado = mesa.estado

    if estado.estado != "reservada":
        raise MesaNoDisponibleError(
            f"Mesa {mesa.numero} no está reservada (estado actual: {estado.estado})."
        )

    if mesero_id is None:
        mesero = asignar_siguiente_mesero()
        mesero_id = mesero.id

    estado.estado = "ocupada"
    estado.mesero_id = mesero_id
    estado.hora_ocupacion = ahora_utc()
    db.session.commit()

    candidato_balcon_service.registrar_candidato_si_aplica(mesa_id, estado.num_personas)

    return estado

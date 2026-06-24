"""
Lógica de negocio de meseros: catálogo permanente + activación por
turno + ciclo FIFO circular.

Modelo:
- Mesero: catálogo permanente (solo nombre). Nunca se vacía solo.
- MeseroTurno: quién está activo HOY y en qué orden llegó. Se vacía
  al iniciar un turno nuevo. orden_turno se asigna automáticamente
  como "el siguiente número disponible hoy", según el orden en que
  la host va activando meseros (del catálogo o nuevos).

El ciclo FIFO de asignación de mesas opera sobre MeseroTurno.activo,
ordenado por MeseroTurno.orden_turno — exactamente igual que antes,
solo que ahora ese orden es específico del día, no fijo para siempre.
"""

from app.extensions import db
from app.models import Mesero, MeseroTurno, TurnoActual


class SinMeserosActivosError(Exception):
    """No hay ningún mesero activo en el turno; no se puede asignar nadie."""


class MeseroYaActivoError(Exception):
    """Ese mesero ya está activo en el turno de hoy."""


class MeseroNoEnTurnoError(Exception):
    """Ese mesero no está en la lista de activos del turno actual."""


# ---------------------------------------------------------------------
# Catálogo permanente (Mesero)
# ---------------------------------------------------------------------

def catalogo_completo() -> list[Mesero]:
    """Todos los meseros que han trabajado alguna vez, por nombre."""
    return Mesero.query.order_by(Mesero.nombre).all()


def crear_mesero_en_catalogo(nombre: str) -> Mesero:
    """
    Agrega un mesero nuevo al catálogo permanente (uno que nunca ha
    trabajado antes). No lo activa en el turno de hoy automáticamente;
    para eso se usa activar_mesero_en_turno() después, o
    agregar_y_activar_mesero() para hacer ambas cosas de una vez.
    """
    existente = Mesero.query.filter_by(nombre=nombre).first()
    if existente:
        return existente
    mesero = Mesero(nombre=nombre)
    db.session.add(mesero)
    db.session.commit()
    return mesero


# ---------------------------------------------------------------------
# Estado del turno actual (MeseroTurno)
# ---------------------------------------------------------------------

def _siguiente_orden_turno() -> int:
    """El próximo número de orden disponible hoy (1, 2, 3...)."""
    maximo = db.session.query(db.func.max(MeseroTurno.orden_turno)).scalar()
    return (maximo or 0) + 1


def meseros_del_turno_actual() -> list[MeseroTurno]:
    """
    Todos los meseros que están en la lista de hoy (activos e
    inactivos), ordenados por orden de llegada. Es lo que la host ve
    en el panel de gestión: quién ya está, en qué orden, y quién se
    retiró a media turno.
    """
    return MeseroTurno.query.order_by(MeseroTurno.orden_turno).all()


def _meseros_activos_ordenados() -> list[MeseroTurno]:
    """Lista de meseros activos HOY, ordenada por orden de llegada."""
    return (
        MeseroTurno.query.filter_by(activo=True)
        .order_by(MeseroTurno.orden_turno)
        .all()
    )


def activar_mesero_en_turno(mesero_id: int) -> MeseroTurno:
    """
    Activa a un mesero del catálogo para el turno de hoy. Se le asigna
    automáticamente el siguiente número de orden disponible (según el
    orden en que la host lo está activando, no algo que ella escriba
    a mano).

    Si el mesero ya estaba activo hoy, lanza error (evita duplicados
    por doble clic accidental). Si ya había estado y se había
    desactivado, se reactiva con el orden EXISTENTE de hoy (no se le
    asigna uno nuevo al final).
    """
    mesero = db.session.get(Mesero, mesero_id)
    if mesero is None:
        raise ValueError(f"Mesero {mesero_id} no existe en el catálogo.")

    existente = MeseroTurno.query.filter_by(mesero_id=mesero_id).first()
    if existente is not None:
        if existente.activo:
            raise MeseroYaActivoError(f"{mesero.nombre} ya está activo hoy.")
        # Se había retirado a media turno y vuelve: reactivar con su
        # mismo lugar en el orden de hoy.
        existente.activo = True
        db.session.commit()
        return existente

    turno = MeseroTurno(
        mesero_id=mesero_id,
        orden_turno=_siguiente_orden_turno(),
        activo=True,
    )
    db.session.add(turno)
    db.session.commit()
    return turno


def agregar_y_activar_mesero(nombre: str) -> MeseroTurno:
    """
    Para el caso de un mesero que no está en el catálogo: lo crea ahí
    (para futuros turnos) y lo activa de inmediato en el turno de hoy,
    con el siguiente orden disponible.
    """
    mesero = crear_mesero_en_catalogo(nombre)
    return activar_mesero_en_turno(mesero.id)


def desactivar_mesero_del_turno(mesero_id: int) -> None:
    """
    El mesero se va a media turno (o la host se equivocó al activarlo).
    No lo borra de la lista de hoy ni renumera a los demás; el ciclo
    FIFO simplemente lo salta porque el filtro es activo=True.
    """
    turno = MeseroTurno.query.filter_by(mesero_id=mesero_id).first()
    if turno is None:
        raise MeseroNoEnTurnoError(
            "Ese mesero no está en la lista de activos de hoy."
        )
    turno.activo = False
    db.session.commit()


def iniciar_turno_nuevo() -> None:
    """
    Vacía completamente la lista de meseros activos de hoy (para
    arrancar un turno/día nuevo desde cero). El catálogo permanente
    de Mesero NO se toca — solo se borra quién estaba activo y en
    qué orden. También resetea el puntero del ciclo FIFO a 0.
    """
    MeseroTurno.query.delete()
    turno = obtener_turno_actual()
    turno.mesero_index = 0
    db.session.commit()


# ---------------------------------------------------------------------
# Ciclo FIFO (igual que antes, pero operando sobre MeseroTurno)
# ---------------------------------------------------------------------

def obtener_turno_actual() -> TurnoActual:
    """
    Devuelve la fila singleton de TurnoActual, creándola si por alguna
    razón no existiera todavía (defensivo; el seed ya la crea).
    """
    turno = db.session.get(TurnoActual, 1)
    if turno is None:
        turno = TurnoActual(id=1, mesero_index=0)
        db.session.add(turno)
        db.session.commit()
    return turno


def asignar_siguiente_mesero() -> Mesero:
    """
    Devuelve el siguiente mesero (del catálogo) en el ciclo FIFO del
    turno de hoy, y AVANZA el puntero para la siguiente llamada.
    """
    activos = _meseros_activos_ordenados()
    if not activos:
        raise SinMeserosActivosError("No hay meseros activos en este turno.")

    turno = obtener_turno_actual()

    indice = turno.mesero_index % len(activos)
    mesero_turno = activos[indice]

    turno.mesero_index = (indice + 1) % len(activos)
    db.session.commit()

    return mesero_turno.mesero


def vista_previa_siguiente_mesero() -> Mesero | None:
    """
    Igual que asignar_siguiente_mesero() pero SIN avanzar el puntero.
    Útil para mostrar en la UI "le toca a Juan" antes de confirmar
    la asignación real.
    """
    activos = _meseros_activos_ordenados()
    if not activos:
        return None
    turno = obtener_turno_actual()
    indice = turno.mesero_index % len(activos)
    return activos[indice].mesero

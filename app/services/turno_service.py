"""
Cierre de turno: un solo botón que prepara todo para el día siguiente.

Decisión de diseño importante: si quedan mesas OCUPADAS al momento de
cerrar, no se fuerza su liberación silenciosamente (eso perdería el
registro de cuándo se sentaron sin guardar su servicio en el
historial, y dejaría a un grupo "fantasma" que en la vida real sigue
ahí cenando). En su lugar:

  - Por defecto, cerrar_turno() se NIEGA si hay mesas ocupadas y
    devuelve cuáles son, para que la host las libere primero (cada
    una con su historial correcto) o decida a propósito ignorarlas.
  - Si la host confirma con forzar=True, las mesas ocupadas se liberan
    igual, registrando su historial con la hora de cierre como
    hora_fin (no se pierde el dato, solo se corta ahí).

Mesas RESERVADAS (sin nadie sentado aún) sí se resetean a libres sin
preguntar: una reserva que no llegó no tiene servicio que registrar.
"""

from app.extensions import db
from app.models import Mesa
from app.services import mesero_service, mesa_service


class MesasOcupadasError(Exception):
    """Hay mesas ocupadas y no se forzó el cierre; se debe resolver antes."""

    def __init__(self, mesas_ocupadas: list[dict]):
        self.mesas_ocupadas = mesas_ocupadas
        super().__init__(
            f"Hay {len(mesas_ocupadas)} mesa(s) ocupada(s). "
            "Libéralas primero o cierra con forzar=True."
        )


def _mesas_ocupadas_info() -> list[dict]:
    mesas = Mesa.query.all()
    return [
        {
            "mesa_id": m.id,
            "mesa_numero": m.numero,
            "cliente_nombre": m.estado.cliente_nombre,
            "minutos_transcurridos": m.estado.to_dict()["minutos_transcurridos"],
        }
        for m in mesas
        if m.estado.estado == "ocupada"
    ]


def cerrar_turno(forzar: bool = False) -> dict:
    """
    Cierra el turno actual:
      1. Si hay mesas ocupadas y forzar=False -> lanza MesasOcupadasError
         con el detalle de cuáles son, sin tocar nada.
      2. Si forzar=True, libera esas mesas registrando su historial
         (con la hora de cierre como hora_fin).
      3. Resetea mesas reservadas a libres (sin historial, no llegó nadie).
      4. Vacía la lista de meseros activos de hoy (MeseroTurno) y
         resetea el puntero del ciclo FIFO.

    No toca la cola de espera ni la fila de candidatos a balcón
    deliberadamente: si quedó gente esperando al cerrar, es información
    que la host probablemente quiera revisar, no borrar en silencio.
    """
    ocupadas = _mesas_ocupadas_info()

    if ocupadas and not forzar:
        raise MesasOcupadasError(ocupadas)

    mesas_liberadas_forzosamente = []
    if ocupadas and forzar:
        for info in ocupadas:
            mesa_service.liberar_mesa(info["mesa_id"])
            mesas_liberadas_forzosamente.append(info)

    mesas_reservadas_canceladas = []
    for mesa in Mesa.query.all():
        if mesa.estado.estado == "reservada":
            mesas_reservadas_canceladas.append(
                {"mesa_id": mesa.id, "mesa_numero": mesa.numero}
            )
            mesa_service.cancelar_reserva(mesa.id)

    mesero_service.iniciar_turno_nuevo()

    return {
        "cerrado": True,
        "mesas_liberadas_forzosamente": mesas_liberadas_forzosamente,
        "mesas_reservadas_canceladas": mesas_reservadas_canceladas,
    }

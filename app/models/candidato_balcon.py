from app.extensions import db
from app.utils import ahora_utc


class CandidatoBalcon(db.Model):
    """
    Fila FIFO de mesas NORMALES (no balcón) que son candidatas a
    cambiarse a una mesa de balcón cuando una se libere.

    Reglas del negocio:
    - Todo grupo sentado en una mesa normal entra AUTOMÁTICAMENTE a
      esta fila en el momento en que se sienta, siempre y cuando su
      num_personas <= 5 (si son más, nunca calificarían para balcón,
      así que ni se registran aquí).
    - El orden de la fila es el orden en que se sentaron (entrada_en),
      no tiene relación con la cola de espera de gente sin mesa.
    - Cuando se libera un balcón, se ofrece al primero de esta fila.
      Si acepta, sale de la fila y se cambia de mesa.
      Si rechaza, sale de la fila igual (se queda en su mesa actual)
      y se ofrece al siguiente.
    - Si la mesa de origen (mesa_id) se libera/desocupa antes de que le
      toque su turno de balcón, debe salir de esta fila (ya no hay
      grupo qué cambiar) — esto se gestiona desde mesa_service al
      liberar la mesa.

    'activo=False' significa que ya salió de la fila (se cambió, lo
    rechazó, o se fue del restaurante).
    """

    __tablename__ = "candidatos_balcon"

    id = db.Column(db.Integer, primary_key=True)
    mesa_id = db.Column(db.Integer, db.ForeignKey("mesas.id"), nullable=False)
    entrada_en = db.Column(db.DateTime, nullable=False, default=ahora_utc)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    mesa = db.relationship("Mesa")

    def to_dict(self):
        estado = self.mesa.estado
        return {
            "id": self.id,
            "mesa_id": self.mesa_id,
            "mesa_numero": self.mesa.numero,
            "cliente_nombre": estado.cliente_nombre if estado else None,
            "num_personas": estado.num_personas if estado else None,
            "entrada_en": self.entrada_en.isoformat(),
        }

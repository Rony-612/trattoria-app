from app.extensions import db
from app.utils import ahora_utc


class Reservacion(db.Model):
    """
    Reservaciones del día: nombre, teléfono y hora agendada.
    Viven independientes de las mesas hasta que el cliente llega
    y la host selecciona la mesa manualmente (flujo igual que la espera).
    """

    __tablename__ = "reservaciones"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    telefono = db.Column(db.String(30))
    num_personas = db.Column(db.Integer, nullable=False)
    hora_reserva = db.Column(db.String(5), nullable=False)  # "HH:MM"
    hora_creacion = db.Column(db.DateTime, nullable=False, default=ahora_utc)
    atendida = db.Column(db.Boolean, nullable=False, default=False)
    cancelada = db.Column(db.Boolean, nullable=False, default=False)

    def to_dict(self):
        return {
            "id": self.id,
            "nombre": self.nombre,
            "telefono": self.telefono or "",
            "num_personas": self.num_personas,
            "hora_reserva": self.hora_reserva,
            "atendida": self.atendida,
            "cancelada": self.cancelada,
        }

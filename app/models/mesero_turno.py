from app.extensions import db
from app.utils import ahora_utc


class MeseroTurno(db.Model):
    """
    Lista de meseros activos en el TURNO ACTUAL, y el orden en que
    llegaron ese día (que define su posición en el ciclo FIFO).

    Esta tabla se VACÍA al iniciar un turno nuevo (ver
    turno_service.iniciar_turno_nuevo()) — no recuerda nada del día
    anterior. La host arma la lista desde cero cada día, eligiendo del
    catálogo de Mesero a quién activar, en el orden en que van llegando.

    orden_turno se asigna automáticamente como "el siguiente número
    disponible hoy" (1, 2, 3...) según el orden en que la host los va
    activando — no lo escribe la host a mano.

    activo=False significa que el mesero llegó hoy pero se fue a media
    turno (se retiró); el ciclo FIFO lo salta sin renumerar a los demás.
    """

    __tablename__ = "mesero_turno"

    id = db.Column(db.Integer, primary_key=True)
    mesero_id = db.Column(
        db.Integer, db.ForeignKey("meseros.id"), nullable=False, unique=True
    )
    orden_turno = db.Column(db.Integer, nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)
    hora_activacion = db.Column(db.DateTime, nullable=False, default=ahora_utc)

    mesero = db.relationship("Mesero")

    def to_dict(self):
        return {
            "id": self.id,
            "mesero_id": self.mesero_id,
            "nombre": self.mesero.nombre,
            "orden_turno": self.orden_turno,
            "activo": self.activo,
            "hora_activacion": self.hora_activacion.isoformat(),
        }

from app.extensions import db
from app.utils import ahora_utc


class Espera(db.Model):
    """
    Cola de espera FIFO pura, para grupos SIN mesa todavía.
    El orden de atención es estrictamente por hora_llegada; no existen
    prioridades especiales.

    Esto NO tiene relación con el balcón: el balcón se resuelve primero
    contra la fila de candidatos a cambio (ver modelo CandidatoBalcon),
    que es gente que YA está sentada en una mesa normal. Solo si esa
    fila está vacía, se ofrece la mesa de balcón a esta cola general.

    'atendido=False' significa que el grupo sigue esperando.
    """

    __tablename__ = "espera"

    id = db.Column(db.Integer, primary_key=True)
    nombre_grupo = db.Column(db.String(120), nullable=False)
    num_personas = db.Column(db.Integer, nullable=False)
    hora_llegada = db.Column(db.DateTime, nullable=False, default=ahora_utc)
    atendido = db.Column(db.Boolean, nullable=False, default=False)

    def to_dict(self):
        delta = ahora_utc() - self.hora_llegada
        return {
            "id": self.id,
            "nombre_grupo": self.nombre_grupo,
            "num_personas": self.num_personas,
            "hora_llegada": self.hora_llegada.isoformat(),
            "minutos_esperando": int(delta.total_seconds() // 60),
        }

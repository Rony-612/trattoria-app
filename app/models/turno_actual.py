from app.extensions import db


class TurnoActual(db.Model):
    """
    Singleton (siempre id=1) que guarda el puntero de a quién le toca
    la siguiente mesa en el ciclo FIFO de meseros.

    No es una cola que se consume: es un índice circular. Cuando se
    asigna una mesa, se avanza mesero_index y al llegar al final
    vuelve a 0.
    """

    __tablename__ = "turno_actual"

    id = db.Column(db.Integer, primary_key=True, default=1)
    mesero_index = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (db.CheckConstraint("id = 1", name="solo_una_fila"),)

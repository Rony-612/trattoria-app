from app.extensions import db


class Mesero(db.Model):
    """
    Catálogo PERMANENTE de meseros que han trabajado en el restaurante.
    No se borra nunca (salvo borrado manual explícito); simplemente
    queda disponible para que la host lo active en cualquier turno
    futuro.

    NO tiene orden_turno ni activo aquí: ese estado es por TURNO, no
    por mesero (un mesero puede llegar primero un día y tercero otro
    día, o no llegar en absoluto). Ver MeseroTurno para eso.
    """

    __tablename__ = "meseros"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(80), nullable=False, unique=True)

    def __repr__(self):
        return f"<Mesero {self.nombre}>"

    def to_dict(self):
        return {
            "id": self.id,
            "nombre": self.nombre,
        }

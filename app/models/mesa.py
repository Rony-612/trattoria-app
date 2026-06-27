from app.extensions import db
from app.utils import ahora_utc


class Mesa(db.Model):
    """
    Datos FÍSICOS de la mesa: número, posición en el croquis, capacidad
    y si está ubicada en el balcón. Esto no cambia entre turnos.

    Se separa de MesaEstado a propósito: así se puede resetear el estado
    de todo el restaurante al iniciar un turno nuevo sin tocar la geometría
    del croquis (coordenadas x, y).
    """

    __tablename__ = "mesas"

    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.Integer, nullable=False, unique=True)
    pos_x = db.Column(db.Integer, nullable=False)
    pos_y = db.Column(db.Integer, nullable=False)
    capacidad = db.Column(db.Integer, nullable=False)
    es_balcon = db.Column(db.Boolean, nullable=False, default=False)

    estado = db.relationship(
        "MesaEstado", back_populates="mesa", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Mesa {self.numero}>"


class MesaEstado(db.Model):
    """
    Estado VIVO de una mesa durante el turno actual.
    Esta tabla se actualiza constantemente (cada vez que se ocupa,
    libera o reserva una mesa) y es la que se resetea al cerrar turno.
    """

    __tablename__ = "mesa_estado"

    mesa_id = db.Column(db.Integer, db.ForeignKey("mesas.id"), primary_key=True)
    estado = db.Column(
        db.String(20), nullable=False, default="libre"
    )  # 'libre' | 'ocupada' | 'reservada'
    cliente_nombre = db.Column(db.String(120))
    num_personas = db.Column(db.Integer)
    mesero_id = db.Column(db.Integer, db.ForeignKey("meseros.id"))
    hora_ocupacion = db.Column(db.DateTime)

    # Datos transitorios capturados al ocupar (si el grupo venía de la
    # cola de espera), usados por mesa_service.liberar_mesa() para
    # llenar HistorialServicio.venia_de_espera/tiempo_espera_minutos
    # correctamente. Se limpian junto con el resto del estado al
    # liberar la mesa.
    venia_de_espera = db.Column(db.Boolean, nullable=False, default=False)
    tiempo_espera_minutos_origen = db.Column(db.Integer)
    # IDs adicionales separados por coma, ej. "3,5" — el mesero principal sigue en mesero_id
    meseros_extra_ids = db.Column(db.String(200), nullable=True)

    mesa = db.relationship("Mesa", back_populates="estado")
    mesero = db.relationship("Mesero")

    def _todos_meseros(self):
        """Lista de objetos Mesero: el principal + los extras."""
        from app.models.mesero import Mesero as MeseroModel
        result = []
        if self.mesero:
            result.append(self.mesero)
        if self.meseros_extra_ids:
            from app.extensions import db as _db
            for mid in self.meseros_extra_ids.split(","):
                mid = mid.strip()
                if mid:
                    m = _db.session.get(MeseroModel, int(mid))
                    if m:
                        result.append(m)
        return result

    def to_dict(self):
        minutos_transcurridos = None
        if self.hora_ocupacion:
            delta = ahora_utc() - self.hora_ocupacion
            minutos_transcurridos = int(delta.total_seconds() // 60)

        todos = self._todos_meseros()
        return {
            "estado": self.estado,
            "cliente_nombre": self.cliente_nombre,
            "num_personas": self.num_personas,
            "mesero_id": self.mesero_id,
            "mesero_nombre": self.mesero.nombre if self.mesero else None,
            "meseros": [{"id": m.id, "nombre": m.nombre} for m in todos],
            "hora_ocupacion": (
                self.hora_ocupacion.isoformat() if self.hora_ocupacion else None
            ),
            "minutos_transcurridos": minutos_transcurridos,
        }

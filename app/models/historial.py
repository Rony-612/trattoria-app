from app.extensions import db


class HistorialServicio(db.Model):
    """
    Registro histórico de cada servicio completado (mesa ocupada -> liberada).
    Esto NO se resetea al cerrar turno; es la base para reportes y análisis
    (tiempo promedio por mesa, mesero con más servicios, tiempo de espera
    promedio, etc.).

    'descartado' permite anular un registro capturado por error sin
    borrarlo físicamente (idea extra: evita basura en reportes).
    """

    __tablename__ = "historial_servicios"

    id = db.Column(db.Integer, primary_key=True)
    mesa_id = db.Column(db.Integer, db.ForeignKey("mesas.id"), nullable=False)
    mesero_id = db.Column(db.Integer, db.ForeignKey("meseros.id"))
    num_personas = db.Column(db.Integer)
    hora_inicio = db.Column(db.DateTime, nullable=False)
    hora_fin = db.Column(db.DateTime, nullable=False)
    duracion_minutos = db.Column(db.Integer, nullable=False)
    venia_de_espera = db.Column(db.Boolean, nullable=False, default=False)
    tiempo_espera_minutos = db.Column(db.Integer)
    descartado = db.Column(db.Boolean, nullable=False, default=False)

    mesa = db.relationship("Mesa")
    mesero = db.relationship("Mesero")

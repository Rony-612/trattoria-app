from datetime import date as date_type
from app.extensions import db
from app.utils import ahora_utc


class HistorialServicio(db.Model):
    """
    Registro histórico de cada servicio completado (mesa ocupada -> liberada).
    fecha_turno marca el día del turno al que pertenece el servicio,
    permitiendo filtrar por día en los reportes sin borrar nada.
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
    fecha_turno = db.Column(db.String(10), nullable=True)  # "YYYY-MM-DD"

    mesa = db.relationship("Mesa")
    mesero = db.relationship("Mesero")

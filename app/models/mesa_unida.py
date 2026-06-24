from app.extensions import db
from app.utils import ahora_utc


class GrupoMesasUnidas(db.Model):
    """
    Un grupo de 2 o más mesas físicamente unidas (ej. 31+32+33 para
    una mesa grande). Reemplaza el modelo anterior de pares sueltos:
    ahora la unión es una entidad de grupo explícita, lo que permite
    unir 3+ mesas en una sola operación y tener varios grupos activos
    a la vez sin ambigüedad.

    Cuando se disuelve el grupo, se marca activo=False en lugar de
    borrarlo, para conservar el historial de qué mesas se han unido.
    """

    __tablename__ = "grupos_mesas_unidas"

    id = db.Column(db.Integer, primary_key=True)
    activo = db.Column(db.Boolean, nullable=False, default=True)
    creado_en = db.Column(db.DateTime, nullable=False, default=ahora_utc)

    mesas = db.relationship(
        "MesaEnGrupo", back_populates="grupo", cascade="all, delete-orphan"
    )

    def ids_mesas(self) -> list[int]:
        return [m.mesa_id for m in self.mesas]

    def to_dict(self):
        return {
            "id": self.id,
            "mesa_ids": self.ids_mesas(),
            "creado_en": self.creado_en.isoformat(),
        }


class MesaEnGrupo(db.Model):
    """Fila puente: qué mesa pertenece a qué grupo de mesas unidas."""

    __tablename__ = "mesas_en_grupo"

    id = db.Column(db.Integer, primary_key=True)
    grupo_id = db.Column(
        db.Integer, db.ForeignKey("grupos_mesas_unidas.id"), nullable=False
    )
    mesa_id = db.Column(db.Integer, db.ForeignKey("mesas.id"), nullable=False)

    grupo = db.relationship("GrupoMesasUnidas", back_populates="mesas")
    mesa = db.relationship("Mesa")

    __table_args__ = (
        db.UniqueConstraint("grupo_id", "mesa_id", name="una_mesa_una_vez_por_grupo"),
    )

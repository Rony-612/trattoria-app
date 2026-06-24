"""
Lógica de negocio para unir/separar mesas físicas en grupos de 2 o
más (ej. 31+32+33 como una sola mesa grande).

Es una relación de grupo explícita, no una entidad de "mesa
compuesta" con su propio estado: cuando las mesas de un grupo se
ocupan, TODAS se marcan como ocupadas (ver mesa_service.py); el
grupo solo guarda QUÉ mesas están físicamente juntas.

Pueden existir varios grupos activos a la vez (ej. 31+32 unidas, y
por separado 24+25 unidas), siempre que ninguna mesa esté en más de
un grupo activo simultáneamente.
"""

from app.extensions import db
from app.models import Mesa, GrupoMesasUnidas, MesaEnGrupo


class MesaNoExisteError(Exception):
    pass


class UnionInvalidaError(Exception):
    pass


def _grupo_activo_de_mesa(mesa_id: int) -> GrupoMesasUnidas | None:
    fila = (
        MesaEnGrupo.query.join(GrupoMesasUnidas)
        .filter(MesaEnGrupo.mesa_id == mesa_id, GrupoMesasUnidas.activo == True)  # noqa: E712
        .first()
    )
    return fila.grupo if fila else None


def unir_mesas(mesa_ids: list[int]) -> GrupoMesasUnidas:
    """
    Une 2 o más mesas en un solo grupo.

    - Si alguna de las mesas ya pertenece a un grupo activo, ese
      grupo existente se EXTIENDE con las mesas nuevas (en vez de
      crear un segundo grupo que se solaparía); así "unir 33 a la
      unión de 31+32" simplemente agrega 33 al mismo grupo.
    - Si ninguna pertenece a un grupo todavía, se crea uno nuevo.
    - Una mesa no puede estar en dos grupos activos distintos al
      mismo tiempo (eso sería ambiguo): si dos de las mesas pedidas
      ya están en grupos activos DIFERENTES, es un error explícito —
      la host debe separar primero.
    """
    mesa_ids = list(dict.fromkeys(mesa_ids))  # quita duplicados, conserva orden
    if len(mesa_ids) < 2:
        raise UnionInvalidaError("Se necesitan al menos 2 mesas para formar un grupo.")

    mesas = {m.id: m for m in Mesa.query.filter(Mesa.id.in_(mesa_ids)).all()}
    faltantes = [mid for mid in mesa_ids if mid not in mesas]
    if faltantes:
        raise MesaNoExisteError(f"No existen las mesas: {faltantes}.")

    grupos_por_mesa = {
        m.id: _grupo_activo_de_mesa(m.id) for m in mesas.values()
    }
    grupos_encontrados = [g for g in grupos_por_mesa.values() if g is not None]
    grupos_unicos = {g.id: g for g in grupos_encontrados}.values()

    if len(grupos_unicos) > 1:
        raise UnionInvalidaError(
            "Algunas de estas mesas ya están en grupos distintos; "
            "sepáralas primero antes de unirlas de otra forma."
        )

    if grupos_unicos:
        grupo = next(iter(grupos_unicos))
        ids_actuales = set(grupo.ids_mesas())
        for mid in mesa_ids:
            if mid not in ids_actuales:
                db.session.add(MesaEnGrupo(grupo_id=grupo.id, mesa_id=mid))
        db.session.commit()
        return grupo

    grupo = GrupoMesasUnidas(activo=True)
    db.session.add(grupo)
    db.session.flush()  # para tener grupo.id
    for mid in mesa_ids:
        db.session.add(MesaEnGrupo(grupo_id=grupo.id, mesa_id=mid))
    db.session.commit()
    return grupo


def separar_mesa(mesa_id: int) -> bool:
    """
    Saca UNA mesa de su grupo activo (las demás del grupo siguen
    unidas entre sí). Si tras sacarla el grupo queda con menos de 2
    mesas, el grupo se disuelve por completo (ya no es una "unión").

    Devuelve True si la mesa estaba en un grupo y se sacó, False si
    no pertenecía a ningún grupo activo.
    """
    grupo = _grupo_activo_de_mesa(mesa_id)
    if grupo is None:
        return False

    fila = MesaEnGrupo.query.filter_by(grupo_id=grupo.id, mesa_id=mesa_id).first()
    db.session.delete(fila)
    db.session.flush()

    if len(grupo.mesas) < 2:
        grupo.activo = False

    db.session.commit()
    return True


def disolver_grupo(grupo_id: int) -> bool:
    """Disuelve un grupo completo de una sola vez (todas sus mesas quedan sin unión)."""
    grupo = db.session.get(GrupoMesasUnidas, grupo_id)
    if grupo is None or not grupo.activo:
        return False
    grupo.activo = False
    db.session.commit()
    return True


def grupos_activos() -> list[GrupoMesasUnidas]:
    """Todos los grupos de mesas unidas activos en este momento."""
    return GrupoMesasUnidas.query.filter_by(activo=True).all()


def grupo_de_mesa(mesa_id: int) -> list[int]:
    """
    Devuelve la lista de IDs de mesa que forman el mismo grupo unido
    que mesa_id (incluyéndola a ella misma). Si no está unida a nada,
    devuelve solo [mesa_id].
    """
    grupo = _grupo_activo_de_mesa(mesa_id)
    if grupo is None:
        return [mesa_id]
    return grupo.ids_mesas()

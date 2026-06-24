from datetime import datetime, timezone


def ahora_utc() -> datetime:
    """
    Hora actual en UTC, naive (sin tzinfo), para guardarse en columnas
    db.DateTime de SQLite. Centralizado aquí para no repetir
    datetime.utcnow() (deprecado) por todo el código.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)

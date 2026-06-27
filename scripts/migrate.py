"""
Migración ligera: crea tablas nuevas sin tocar datos existentes.
Correr desde Railway Console: python scripts/migrate.py
"""
import sqlite3, os

db_path = os.path.join(os.path.dirname(__file__), '..', 'instance', 'restaurante.db')
conn = sqlite3.connect(db_path)

conn.execute("""
    CREATE TABLE IF NOT EXISTS reservaciones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre VARCHAR(120) NOT NULL,
        telefono VARCHAR(30),
        num_personas INTEGER NOT NULL,
        hora_reserva VARCHAR(5) NOT NULL,
        hora_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        atendida BOOLEAN NOT NULL DEFAULT 0,
        cancelada BOOLEAN NOT NULL DEFAULT 0
    )
""")

# Agregar columna meseros_extra_ids si no existe
try:
    conn.execute("ALTER TABLE mesa_estado ADD COLUMN meseros_extra_ids VARCHAR(200)")
    print("Columna meseros_extra_ids agregada.")
except Exception:
    print("Columna meseros_extra_ids ya existe.")

# Agregar fecha_turno al historial si no existe
try:
    conn.execute("ALTER TABLE historial_servicios ADD COLUMN fecha_turno VARCHAR(10)")
    print("Columna fecha_turno agregada.")
except Exception:
    print("Columna fecha_turno ya existe.")

conn.commit()
conn.close()
print("Migración completada.")

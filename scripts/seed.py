"""
Script de seed: crea las tablas (si no existen) y carga datos iniciales
de MESEROS y MESAS.

Estos son datos GENÉRICOS de ejemplo. Edita las listas MESEROS y MESAS
de abajo con tus datos reales (nombres, números de mesa, posición x/y
en el croquis, capacidad y si es balcón).

Uso:
    python scripts/seed.py            -> crea datos solo si la BD está vacía
    python scripts/seed.py --reset    -> borra todo y vuelve a sembrar
"""

import sys
import os

# Permite ejecutar este script desde la raíz del proyecto
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models import Mesero, MeseroTurno, Mesa, MesaEstado, TurnoActual


# ============================================================
# EDITA AQUÍ: datos reales del restaurante
# ============================================================

MESEROS = [
    {"nombre": "Eloy"},
    {"nombre": "Misael"},
    {"nombre": "Mauricio"},
    {"nombre": "Hugo"},
    {"nombre": "Ricardo"},
    {"nombre": "Rolmy"},
]
# Nota: esto siembra el CATÁLOGO permanente de meseros (solo nombres).
# No los activa en ningún turno: eso lo hace la host cada día desde
# el panel de gestión de meseros (o ver ACTIVAR_EN_SEED más abajo si
# quieres que el seed también los active de una vez, útil solo para
# pruebas locales).
ACTIVAR_EN_SEED = False  # ponlo en True solo si quieres probar localmente con todos ya activos

# Coordenadas sobre un lienzo de referencia de 1000x700, mapeadas del
# croquis real de la Trattoria (comanda de papel).
# Distribución:
#   - Pared superior: mesas 29, 30 (balcón)
#   - Esquina sup. derecha: mesa 28 (en diagonal, balcón)
#   - Columna derecha (de arriba a abajo): 27,26,25,24,23,22,21,20
#   - Zona "Sillones" en el centro: mesas 10-15
#   - Zona de escaleras (izquierda): 31,32,34 arriba / 33,35 abajo
MESAS = [
    # --- Esquina superior izquierda, mesa rotada (balcón) ---
    {"numero": 28, "pos_x": 150, "pos_y": 130, "capacidad": 3, "es_balcon": True},

    # --- Fila superior de balcones, de izquierda a derecha ---
    {"numero": 27, "pos_x": 320, "pos_y": 130, "capacidad": 3, "es_balcon": True},
    {"numero": 25, "pos_x": 540, "pos_y": 130, "capacidad": 3, "es_balcon": True},
    {"numero": 23, "pos_x": 760, "pos_y": 130, "capacidad": 3, "es_balcon": True},
    {"numero": 20, "pos_x": 980, "pos_y": 130, "capacidad": 3, "es_balcon": True},

    # --- Mesas normales intercaladas justo debajo de la fila de balcones ---
    {"numero": 24, "pos_x": 650, "pos_y": 230, "capacidad": 3, "es_balcon": False},
    {"numero": 22, "pos_x": 870, "pos_y": 230, "capacidad": 3, "es_balcon": False},
    {"numero": 21, "pos_x": 980, "pos_y": 230, "capacidad": 3, "es_balcon": False},

    # --- Fila intermedia (debajo de 27, 25, y junto a sillones) ---
    {"numero": 34, "pos_x": 240, "pos_y": 320, "capacidad": 4, "es_balcon": False},
    {"numero": 26, "pos_x": 430, "pos_y": 320, "capacidad": 3, "es_balcon": False},
    {"numero": 35, "pos_x": 540, "pos_y": 320, "capacidad": 4, "es_balcon": False},

    # --- Zona "Sillones" (centro-derecha, fila horizontal) ---
    {"numero": 15, "pos_x": 740, "pos_y": 350, "capacidad": 2, "es_balcon": False},
    {"numero": 14, "pos_x": 825, "pos_y": 350, "capacidad": 2, "es_balcon": False},
    {"numero": 13, "pos_x": 910, "pos_y": 350, "capacidad": 2, "es_balcon": False},
    {"numero": 12, "pos_x": 995, "pos_y": 350, "capacidad": 2, "es_balcon": False},
    {"numero": 11, "pos_x": 1080, "pos_y": 350, "capacidad": 2, "es_balcon": False},
    {"numero": 10, "pos_x": 1165, "pos_y": 350, "capacidad": 2, "es_balcon": False},

    # --- Columna izquierda (balcón) ---
    {"numero": 29, "pos_x": 150, "pos_y": 520, "capacidad": 3, "es_balcon": True},
    {"numero": 30, "pos_x": 150, "pos_y": 700, "capacidad": 3, "es_balcon": True},

    # --- Zona central-baja, junto a las escaleras ---
    {"numero": 32, "pos_x": 350, "pos_y": 480, "capacidad": 4, "es_balcon": False},
    {"numero": 31, "pos_x": 350, "pos_y": 640, "capacidad": 4, "es_balcon": False},
    {"numero": 33, "pos_x": 540, "pos_y": 480, "capacidad": 4, "es_balcon": False},
]

# ============================================================
# Fin de la sección editable
# ============================================================


def seed(reset: bool = False):
    app = create_app()

    with app.app_context():
        if reset:
            print("Borrando todas las tablas...")
            db.drop_all()

        print("Creando tablas...")
        db.create_all()

        if Mesero.query.first() is not None and not reset:
            print("Ya hay datos en la BD. Usa --reset si quieres re-sembrar.")
            return

        print(f"Insertando {len(MESEROS)} meseros al catálogo...")
        meseros_creados = []
        for m in MESEROS:
            mesero = Mesero(nombre=m["nombre"])
            db.session.add(mesero)
            meseros_creados.append(mesero)
        db.session.flush()  # para tener mesero.id antes de activarlos

        if ACTIVAR_EN_SEED:
            print("Activando meseros en el turno de hoy (orden = orden de la lista)...")
            for i, mesero in enumerate(meseros_creados, start=1):
                db.session.add(
                    MeseroTurno(mesero_id=mesero.id, orden_turno=i, activo=True)
                )

        print(f"Insertando {len(MESAS)} mesas...")
        for t in MESAS:
            mesa = Mesa(
                numero=t["numero"],
                pos_x=t["pos_x"],
                pos_y=t["pos_y"],
                capacidad=t["capacidad"],
                es_balcon=t["es_balcon"],
            )
            db.session.add(mesa)
            db.session.flush()  # para obtener mesa.id antes del commit

            # Cada mesa nace con su estado en 'libre'
            db.session.add(MesaEstado(mesa_id=mesa.id, estado="libre"))

        # Singleton del ciclo FIFO de meseros, empieza en el índice 0
        if db.session.get(TurnoActual, 1) is None:
            db.session.add(TurnoActual(id=1, mesero_index=0))

        db.session.commit()
        print("Seed completado correctamente.")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)

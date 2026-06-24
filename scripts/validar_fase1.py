"""
Smoke-test manual rápido del catálogo de meseros + activación por
turno. No sustituye a los tests de pytest (ver tests/), es solo para
correr algo a mano y ver el flujo completo impreso en consola.

Uso:
    python scripts/validar_fase1.py
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.services import mesero_service

app = create_app()

with app.app_context():
    print("=== Catálogo completo de meseros ===")
    for m in mesero_service.catalogo_completo():
        print(" ", m.to_dict())

    print("\n=== Meseros activos en el turno actual ===")
    for t in mesero_service.meseros_del_turno_actual():
        print(" ", t.to_dict())

    print("\n=== Simulando: agregar un mesero nuevo que llega hoy ===")
    nuevo = mesero_service.agregar_y_activar_mesero("Mesero de Prueba")
    print("  Activado:", nuevo.to_dict())

    print("\n=== Siguiente del ciclo FIFO (sin avanzar) ===")
    siguiente = mesero_service.vista_previa_siguiente_mesero()
    print("  Le toca a:", siguiente.nombre if siguiente else "(nadie activo)")

    print("\n✅ Smoke-test completado.")

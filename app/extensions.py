from flask_sqlalchemy import SQLAlchemy

# Instancia única de SQLAlchemy, importada por todos los modelos
# y registrada contra la app en app/__init__.py
db = SQLAlchemy()

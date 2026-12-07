r"""Autoriza (UNA sola vez) el buzón Outlook para que el programa lea el PIN de TecnoMega.

Antes: registrar la app en Azure y poner GRAPH_CLIENT_ID en .env (ver README).
  python scripts\06_setup_outlook.py

Te mostrará una URL y un código: ábrela, escribe el código, entra con tu @outlook.com y acepta.
No se guarda la contraseña del correo; solo un permiso de lectura renovable.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.outlook_graph import OutlookError, autorizar_device_code, leer_pin

if __name__ == "__main__":
    try:
        autorizar_device_code()
        pin = leer_pin(max_antiguedad_seg=7 * 24 * 3600)
        print("Prueba de lectura:", f"último PIN encontrado = {pin}" if pin else "no hay PIN reciente (normal si no pediste uno)")
    except OutlookError as e:
        sys.exit(f"ERROR: {e}")

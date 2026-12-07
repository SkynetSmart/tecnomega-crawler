"""Códigos de sucursal/bodega de cada proveedor -> nombres.

Cada proveedor tiene app/schemas/<clave>_branches.json. Mientras una sucursal tenga
"verificado": false, el .md muestra la ciudad más el código (ej. "Cuenca [B02CUE]")
en lugar de inventar un nombre. Códigos que no están en el archivo se muestran tal cual.
"""
import json
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).resolve().parent.parent / "schemas"


@lru_cache(maxsize=None)
def load(clave: str = "tecnomega") -> dict:
    p = _DIR / f"{clave}_branches.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def label(code: str, branches: dict) -> str:
    b = branches.get(code)
    if b and b.get("nombre"):
        return b["nombre"]
    if not b or not b.get("ciudad"):
        return code
    if b.get("verificado"):
        return " ".join(filter(None, [b["ciudad"], b.get("sucursal")]))
    return f'{b["ciudad"]} [{code}]'


def sort_codes(codes, branches: dict) -> list[str]:
    return sorted(codes, key=lambda c: (branches.get(c, {}).get("orden", 99), c))


def matches(code: str, text: str, branches: dict) -> bool:
    """¿El texto del usuario (código, ciudad o sucursal verificada) corresponde a este código?"""
    b = branches.get(code, {})
    t = text.strip().lower()
    hay = [code.lower(), (b.get("ciudad") or "").lower(), (b.get("nombre") or "").lower()]
    if b.get("verificado") and b.get("sucursal"):
        hay.append(f'{b["ciudad"]} {b["sucursal"]}'.lower())
        hay.append(b["sucursal"].lower())
    return any(t == h or (len(t) > 2 and t in h) for h in hay if h)


def quitar_ignoradas(p: dict, branches: dict) -> None:
    """Saca del producto las sucursales marcadas "ignorar": true (p. ej. bodegas demasiado lejanas).
    Si el stock se conocía y solo quedaba en sucursales ignoradas, el producto pasa a "sin stock"."""
    for campo in ("stock", "disponibilidad"):
        datos = p.get(campo) or {}
        if not datos:
            continue
        utiles = {c: v for c, v in datos.items() if not branches.get(c, {}).get("ignorar")}
        if len(utiles) != len(datos):
            p[campo] = utiles
            if not utiles:
                p["disponible"] = False


def any_unverified(codes, branches: dict) -> bool:
    return any(not branches.get(c, {}).get("verificado") for c in codes)

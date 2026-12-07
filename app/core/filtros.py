"""Filtros comunes a todos los proveedores."""
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from app.core import branches as br
from app.core.modelo import hay_stock


@dataclass
class Filtros:
    min_precio: float | None = None
    max_precio: float | None = None
    sucursal: str | None = None
    solo_stock: bool = False
    linea: str | None = None
    coincidencia: float = 0.6      # fracción mínima de palabras de la consulta presentes (1.0 = todas, 0 = no filtra)


def _compacto(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def coincidencia(p: dict, consulta: str) -> float:
    """'SSD M.2 1TB' -> ssd, m2, 1tb: fracción que aparece en nombre/marca/línea (ignora puntos, espacios y tildes)."""
    palabras = [_compacto(w) for w in consulta.split() if _compacto(w)]
    if not palabras:
        return 1.0
    texto = _compacto(" ".join(filter(None, [p.get("nombre"), p.get("marca"), p.get("linea")])))
    return sum(w in texto for w in palabras) / len(palabras)


def contiene_palabras(p: dict, consulta: str) -> bool:
    return coincidencia(p, consulta) == 1.0


def en_linea(p: dict, texto: str) -> bool:
    t = texto.strip().lower()
    return t in (p.get("linea") or "").lower() or t.upper() in [c.upper() for c in p.get("categorias", [])]


def lineas(productos) -> dict:
    return dict(Counter(p.get("linea") or "SIN LÍNEA" for p in productos))


def pasa_basico(p: dict, f: Filtros, consulta: str = "") -> bool:
    """Precio, línea y palabras: no necesitan datos extra del sitio."""
    precio = p["precio_sin_iva"]
    if f.min_precio is not None and precio < f.min_precio:
        return False
    if f.max_precio is not None and precio > f.max_precio:
        return False
    if f.linea and not en_linea(p, f.linea):
        return False
    if f.coincidencia and consulta and coincidencia(p, consulta) < f.coincidencia - 1e-9:
        return False
    return True


def pasa_stock(p: dict, f: Filtros, branches: dict) -> bool:
    if not (f.sucursal or f.solo_stock):
        return True
    if f.sucursal:
        codigos = set(p["stock"]) | set(p.get("disponibilidad") or {})
        relevantes = {c for c in codigos if br.matches(c, f.sucursal, branches)}
        return bool(relevantes) and hay_stock(p, relevantes)
    return hay_stock(p)


def filtrar(productos, f: Filtros, consulta: str = "", branches: dict | None = None) -> list[dict]:
    out = [p for p in productos if pasa_basico(p, f, consulta) and pasa_stock(p, f, branches or {})]
    return sorted(out, key=lambda p: p["precio_sin_iva"])

"""Formato estándar que comparten todos los proveedores.

Producto (dict), mismas claves en todos los sitios:
    proveedor      clave del proveedor ("tecnomega", "benavides", ...)
    sku            código del producto en ese proveedor
    nombre, marca, linea (str | None), categorias (list[str])
    precio_sin_iva float
    stock          {codigo_sucursal: cantidad}           (vacío si el sitio no da cantidades)
    disponibilidad {codigo_sucursal: "Inmediato"/"48 hrs"/...}  (sitios que dan texto en vez de cantidad)
    disponible     bool | None  (sitios que solo dicen "Disponible"/"Sin stock")
    enlace         str | None
    id_sitio       identificador interno del sitio, si hace falta para pedir más datos
"""
from dataclasses import dataclass, field

NO_DISPONIBLE = {"", "reservado", "agotado", "sin stock", "no disponible", "0"}


@dataclass
class Resultado:
    clave: str
    proveedor: str
    productos: list[dict] = field(default_factory=list)   # todo lo leído
    filtrados: list[dict] = field(default_factory=list)   # lo que cumple los filtros
    total_esperado: int | None = None
    paginas: int = 0
    avisos: list[str] = field(default_factory=list)
    error: str | None = None
    segundos: float = 0.0


def producto(**kw) -> dict:
    base = {"proveedor": None, "sku": None, "nombre": None, "marca": None, "linea": None, "categorias": [],
            "precio_sin_iva": None, "stock": {}, "disponibilidad": {}, "disponible": None, "enlace": None, "id_sitio": None}
    base.update(kw)
    return base


def texto_disponible(t: str | None) -> bool:
    return (t or "").strip().lower() not in NO_DISPONIBLE


def hay_stock(p: dict, codigos=None) -> bool:
    """¿Hay stock (en general o en los códigos de sucursal indicados)?"""
    if p["stock"]:
        return any(q > 0 for c, q in p["stock"].items() if codigos is None or c in codigos)
    if p.get("disponibilidad"):
        return any(texto_disponible(t) for c, t in p["disponibilidad"].items() if codigos is None or c in codigos)
    return codigos is None and bool(p.get("disponible"))

"""Lee las tarjetas de producto de la búsqueda de Comercial Benavides (HTML, sin LLM)."""
import html as htmlmod
import re

from app.core.modelo import producto


def _txt(s: str | None) -> str | None:
    if s is None:
        return None
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s))).strip() or None


def precio(texto: str) -> float:
    """'$1.299,50' -> 1299.5"""
    return float(texto.replace("$", "").replace(".", "").replace(",", ".").strip())


def parse_busqueda(html: str, iva: float, precio_incluye_iva: bool) -> list[dict]:
    partes = html.split('product-card')[1:]
    out, vistos = [], set()
    for chunk in partes:
        chunk = chunk.split('<div class="col-lg-4')[0]
        sku = _txt((re.search(r'fa-barcode"></i>(.*?)</small>', chunk, re.S) or [None, None])[1])
        enlace = (re.search(r'href="([^"]+/p/[^"]+)"', chunk) or [None, None])[1]
        nombre = _txt((re.search(r'class="card-title[^"]*">\s*<a[^>]*>(.*?)</a>', chunk, re.S) or [None, None])[1])
        m_precio = re.search(r'class="h4 mb-0[^"]*fw-bold">\s*\$\s*([\d.,]+)', chunk)
        if not (sku and nombre and m_precio) or sku in vistos:
            continue
        vistos.add(sku)
        p = precio(m_precio.group(1))
        if precio_incluye_iva:
            p = round(p / (1 + iva), 2)
        categoria = _txt((re.search(r'href="[^"]+/c/[^"]+"[^>]*>(.*?)</a>', chunk, re.S) or [None, None])[1])
        cat_slug = (re.search(r'href="[^"]+/c/([^"]+)"', chunk) or [None, None])[1]
        marca = _txt((re.search(r'href="[^"]+/marca/[^"]+"[^>]*>(.*?)</a>', chunk, re.S) or [None, None])[1])
        disponible = None
        if re.search(r'fa-check-circle"></i>\s*Disponible', chunk):
            disponible = True
        elif re.search(r'Sin Stock', chunk, re.I):
            disponible = False
        out.append(producto(proveedor="benavides", sku=sku, nombre=nombre, marca=marca, linea=categoria,
                            categorias=[cat_slug] if cat_slug else [], precio_sin_iva=p,
                            disponible=disponible, enlace=enlace))
    return out


def total_resultados(html: str) -> int | None:
    m = re.search(r'(\d+)\s*(?:</[^>]+>\s*)?resultados para', html)
    return int(m.group(1)) if m else None

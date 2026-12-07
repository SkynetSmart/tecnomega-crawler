"""Lee los datos de producto que TecnoMega incrusta como JSON en el HTML (sin LLM)."""
import json
import re

from app.core.modelo import producto

_SKU = re.compile(r'"sku":"([^"]+)"')


def _unescape(html: str) -> str:
    return html.replace('\\"', '"')


def _first(pattern: str, chunk: str, flags: int = 0):
    m = re.search(pattern, chunk, flags)
    return m.group(1) if m else None


def parse_products(html: str, base_url: str) -> list[dict]:
    t = _unescape(html)
    marks = [(m.start(), m.group(1)) for m in _SKU.finditer(t)]
    productos, vistos = [], set()
    for i, (pos, sku) in enumerate(marks):
        if sku in vistos:
            continue
        vistos.add(sku)
        end = min(marks[i + 1][0] if i + 1 < len(marks) else pos + 4000, pos + 4000)
        chunk = t[pos:end]

        nombre = _first(r'"description":"(.*?)","descriptionLarge"', chunk, re.S) or _first(r'"description":"([^"]*)"', chunk)
        pd = _first(r'"priceD":([\d.]+)', chunk)
        if nombre is None or pd is None:
            continue  # bloque que no es un producto completo

        stock_raw = _first(r'"stock":\[(\{[^\]]*\})\]', chunk)
        try:
            stock = {k: int(v) for k, v in json.loads(stock_raw).items()} if stock_raw else {}
        except (ValueError, TypeError):
            stock = {}

        ruta = _first(r'(/product/[^"\'\s?\\]+)\?code=' + re.escape(sku), t)
        if not ruta:
            slug = _first(r'"URL":"([^"]+)"', chunk)
            ruta = f"/product/{slug}" if slug else None
        enlace = f"{base_url}{ruta}?code={sku}" if ruta else None

        cats = _first(r'"categories":\[([^\]]*)\]', chunk) or ""
        productos.append(producto(
            proveedor="tecnomega",
            sku=sku,
            linea=_first(r'"line":"([^"]*)"', chunk),
            categorias=re.findall(r'"([^"]+)"', cats),
            nombre=nombre.replace("\\", ""),
            marca=_first(r'"brand":"([^"]*)"', chunk),
            precio_sin_iva=float(pd),
            stock=stock,
            enlace=enlace,
        ))
    return productos


def count_sku_markers(html: str) -> int:
    return len({m.group(1) for m in _SKU.finditer(_unescape(html))})


def parse_pagination(html: str) -> dict | None:
    m = re.search(r'"totalProds":(\d+),"page":(\d+),"limit":(\d+)', _unescape(html))
    if not m:
        return None
    total, page, limit = map(int, m.groups())
    return {"total": total, "page": page, "limit": limit, "pages": max(1, -(-total // max(limit, 1)))}

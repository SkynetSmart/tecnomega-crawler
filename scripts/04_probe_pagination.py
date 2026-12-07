r"""Diagnóstico de paginación de la búsqueda (no gasta créditos; usa el Edge de la sesión).

  python scripts\04_probe_pagination.py "SSD M.2 1TB"

Prueba varias formas de pedir la página 2 y muestra qué devuelve el sitio en cada una.
Pega en el chat todo lo que imprime.
"""
import asyncio
import re
import sys
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config
from app.core.crawler_client import EdgeCrawler
from app.core.session_check import logged_in
from app.sites.tecnomegastore.parser import count_sku_markers, parse_pagination, parse_products


async def main(query):
    b, q = config.TECNOMEGA_BASE_URL, quote(query, safe="")
    variantes = {
        "A": f"{b}/searchi/1/{q}?page=1",
        "B": f"{b}/searchi/1/{q}?page=2",
        "C": f"{b}/searchi/2/{q}",
        "D": f"{b}/searchi/1/{q}?page=1&limit=100",
        "E": f"{b}/searchi/1/{q}?page=1&limit=50",
    }
    async with EdgeCrawler() as c:
        for k, url in variantes.items():
            html = await c.get_html(url)
            prods = parse_products(html, b)
            t = html.replace('\\"', '"')
            (config.OUTPUT_DIR / f"diag_{k}.html").write_text(html, encoding="utf-8")
            print(f"\n[{k}] {url}")
            print(f"    sesión: {logged_in(html)[0]} | productos leídos: {len(prods)} | marcadores sku: {count_sku_markers(html)}")
            print(f"    paginación declarada: {parse_pagination(html)}")
            print(f"    números 'page' en el HTML: {sorted(set(re.findall(r'\"page\":(\\d+)', t)))}"
                  f" | botones de página: {sorted(set(re.findall(r'ant-pagination-item-(\\d+)', t)))}")
            print(f"    primeros SKUs: {[p['sku'] for p in prods[:4]]}")
            print(f"    últimos SKUs : {[p['sku'] for p in prods[-2:]]}")
    print("\nHTML guardados en output/diag_A..E.html")


if __name__ == "__main__":
    sys.unraisablehook = lambda *_: None
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "SSD M.2 1TB"))

r"""Prueba 3: leer una categoría (SSD M.2) con tu sesión y extraer nombre, precio y stock por sucursal.

Guárdalo en la carpeta scripts\ y ejecútalo con el Edge de la sesión abierto:
  python scripts\03_probe_category.py
  python scripts\03_probe_category.py https://tecnomegastore.ec/category/1/4N030-ssd-m2 "https://otra-url"
"""
import asyncio
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
from app import config
from app.core.edge_browser import launch_edge

DEFAULT_URL = f"{config.TECNOMEGA_BASE_URL}/category/1/4N030-ssd-m2"
PATRON = re.compile(
    r'"sku":"([^"]+)","description":"([^"]+)".{0,400}?"priceD":([\d.]+),"priceW":([\d.]+),"stock":\[(\{[^\]]*\})\]',
    re.S,
)


def extraer(html: str):
    limpio = html.replace('\\"', '"')
    vistos, productos = set(), []
    for sku, desc, pd, pw, stock in PATRON.findall(limpio):
        if sku in vistos:
            continue
        vistos.add(sku)
        productos.append({"sku": sku, "nombre": desc, "precio_sin_iva": float(pd),
                          "precio_con_iva": float(pw), "stock": json.loads(stock)})
    return productos


async def main(urls):
    launch_edge(config.EDGE_DEDICATED_PROFILE, config.EDGE_DEBUG_PORT)
    browser_cfg = BrowserConfig(cdp_url=f"http://127.0.0.1:{config.EDGE_DEBUG_PORT}", headless=False, verbose=False)
    run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, wait_until="domcontentloaded",
                               delay_before_return_html=2.0, page_timeout=60000)
    async with AsyncWebCrawler(config=browser_cfg) as crawler:
        for i, url in enumerate(urls, 1):
            print(f"\n[{i}] {url}")
            r = await crawler.arun(url=url, config=run_cfg)
            if not r.success:
                print("   FALLÓ:", r.error_message)
                continue
            (config.OUTPUT_DIR / f"probe_{i}.html").write_text(r.html or "", encoding="utf-8")
            (config.OUTPUT_DIR / f"probe_{i}.md").write_text(str(r.markdown or ""), encoding="utf-8")
            prods = extraer(r.html or "")
            print(f"   HTML: {len(r.html or '')} caracteres | productos con datos: {len(prods)}")
            for p in prods[:5]:
                print(f"   - {p['sku']} | {p['nombre'][:55]} | ${p['precio_sin_iva']} | stock {p['stock']}")
            print(f"   Guardado: output/probe_{i}.html y .md")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or [DEFAULT_URL]))

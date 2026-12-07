r"""Captura una página de búsqueda de Intcomex para construir el parser.

Uso:
  1. Ejecuta:  python scripts\07_captura_intcomex.py "SSD 1TB"
  2. Se abre Edge con el perfil del programa.
  3. Entra a tu cuenta de Intcomex (pasa el captcha tú mismo).
  4. Cuando veas los resultados de búsqueda, presiona Enter en la consola.
  5. El HTML renderizado se guarda en tests\fixtures\intcomex_busqueda_captura.html.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config
from app.core.edge_browser import launch_edge, cdp_alive
from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig

STORE_URL = "https://myservices.intcomex.com/es/XEC/store/"
FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "intcomex_busqueda_captura.html"


async def main(query: str) -> None:
    profile = config.EDGE_DEDICATED_PROFILE
    port = config.EDGE_DEBUG_PORT

    print(f"Abriendo Edge (perfil: {profile}, puerto: {port})...")
    launch_edge(profile, port, STORE_URL)

    print("\n=== INSTRUCCIONES ===")
    print("1. En el Edge que se abrió, inicia sesión en Intcomex.")
    print("2. Una vez dentro, navega al catálogo/WebStore.")
    print(f"3. Busca: {query}")
    print("4. Cuando veas los resultados en pantalla, vuelve aquí y presiona Enter.")
    input("\n>>> Presiona Enter cuando los resultados estén visibles en Edge... ")

    print("Capturando HTML renderizado...")
    cfg = BrowserConfig(cdp_url=f"http://127.0.0.1:{port}", headless=False, verbose=False)
    run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, wait_until="networkidle", delay_before_return_html=3.0, page_timeout=60000)

    async with AsyncWebCrawler(config=cfg) as crawler:
        # Captura la pestaña activa (la URL actual del usuario)
        tabs = None
        try:
            import urllib.request, json
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=3) as r:
                tabs = json.loads(r.read())
        except Exception:
            pass

        url_actual = None
        if tabs:
            for tab in tabs:
                u = tab.get("url", "")
                if "intcomex" in u and "store" in u.lower():
                    url_actual = u
                    break
            if not url_actual:
                for tab in tabs:
                    u = tab.get("url", "")
                    if "intcomex" in u:
                        url_actual = u
                        break

        if not url_actual:
            url_actual = STORE_URL
            print(f"No se detectó la pestaña de Intcomex; se usa {url_actual}")
        else:
            print(f"Pestaña detectada: {url_actual}")

        result = await crawler.arun(url=url_actual, config=run_cfg)

    if not result.success:
        print(f"ERROR: {result.error_message}")
        return

    html = result.html or ""
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(html, encoding="utf-8")
    print(f"\nHTML guardado ({len(html):,} caracteres): {FIXTURE}")
    print("Listo. Envíame este archivo para que arme el parser.")


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "SSD 1TB"
    asyncio.run(main(q))

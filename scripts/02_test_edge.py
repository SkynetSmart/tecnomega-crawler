"""Prueba 2: abrir TecnoMega en Edge y ver si la sesión se conserva.

Uso:
  python scripts/02_test_edge.py                 # perfil dedicado (recomendado)
  python scripts/02_test_edge.py --modo real     # tu perfil real de Edge (cierra Edge antes)

Qué hace:
  1) Abre Edge (visible) con el perfil elegido.
  2) Conecta Crawl4AI a ese Edge y lee la página principal.
  3) Guarda el resultado en output/ para revisar si aparece tu sesión de proveedor.
  4) Te deja la ventana abierta para que inicies sesión a mano si hace falta.
"""
import argparse
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
from app import config
from app.core.edge_browser import launch_edge


async def leer_pagina(port: int):
    browser_cfg = BrowserConfig(cdp_url=f"http://127.0.0.1:{port}", headless=False, verbose=False)
    run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, wait_until="networkidle",
                               delay_before_return_html=2.0, page_timeout=60000)
    async with AsyncWebCrawler(config=browser_cfg) as crawler:
        return await crawler.arun(url=config.TECNOMEGA_BASE_URL, config=run_cfg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["dedicado", "real"], default=config.BROWSER_MODE)
    args = ap.parse_args()

    perfil = config.EDGE_DEDICATED_PROFILE if args.modo == "dedicado" else config.EDGE_REAL_USER_DATA
    print(f"Modo: {args.modo}\nPerfil: {perfil}")
    if args.modo == "real":
        input("\nCIERRA Edge por completo (revisa también la bandeja del sistema) y presiona Enter...")

    launch_edge(perfil, config.EDGE_DEBUG_PORT, config.TECNOMEGA_BASE_URL)
    print("Edge abierto. Esperando que cargue la página...")

    result = asyncio.run(leer_pagina(config.EDGE_DEBUG_PORT))
    if not result.success:
        sys.exit(f"Falló la lectura: {result.error_message}")

    md = str(result.markdown or "")
    (config.OUTPUT_DIR / "edge_home.md").write_text(md, encoding="utf-8")
    (config.OUTPUT_DIR / "edge_home.html").write_text(result.html or "", encoding="utf-8")
    print(f"\nLeída OK: {len(md)} caracteres de Markdown, {len(result.html or '')} de HTML.")
    print("Guardado en output/edge_home.md y output/edge_home.html")
    print("\nAHORA REVISA LA VENTANA DE EDGE:")
    print("  - ¿Ves tu sesión de proveedor (RUC / Guayaquil Norte)?  -> SESIÓN CONSERVADA")
    print("  - Si NO: inicia sesión a mano (RUC, Validar, agencia, PIN del correo).")
    print("    Luego cierra Edge y ejecuta este script otra vez: si no pide login, la sesión persiste.")


if __name__ == "__main__":
    main()

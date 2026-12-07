"""Prueba 1: ¿funciona tu API key de Crawl4AI Cloud? (gasta ~0.1 a 0.5 créditos)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from app import config


def main():
    if not config.api_key_ok():
        sys.exit("Falta la API key: abre .env y reemplaza PEGA_AQUI_TU_API_KEY.")
    url = f"{config.CRAWL4AI_API_URL}/tools/scrape"
    r = httpx.post(
        url,
        headers={"Authorization": f"Bearer {config.CRAWL4AI_API_KEY}"},
        json={"url": config.TECNOMEGA_BASE_URL, "format": "md"},
        timeout=90,
    )
    print("HTTP:", r.status_code)
    if r.status_code != 200:
        print(r.text[:500])
        sys.exit(1)
    body = r.json()
    data = body.get("data", body)
    md = data.get("markdown", "") or ""
    print("Motor usado:", data.get("engine"))
    print("Créditos gastados:", body.get("usage", {}).get("credits") or data.get("usage"))
    print("Caracteres de Markdown:", len(md))
    out = config.OUTPUT_DIR / "cloud_home_publica.md"
    out.write_text(md, encoding="utf-8")
    print("Guardado en:", out)
    print("\n--- Primeros 600 caracteres ---\n", md[:600])


if __name__ == "__main__":
    main()

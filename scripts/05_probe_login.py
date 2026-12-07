r"""Diagnóstico de login + búsqueda para un proveedor nuevo (HTTP directo, sin navegador).

  python scripts\05_probe_login.py cartimex "ssd"
  python scripts\05_probe_login.py xpc "ssd"
  python scripts\05_probe_login.py sisegusa "camara"

Usa las credenciales del .env (no las imprime). Guarda el HTML de la búsqueda con sesión en
output/probe_<proveedor>.html para analizar dónde están precio y stock.
"""
import asyncio
import re
import sys
from pathlib import Path
from urllib.parse import quote_plus
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config
from app.core.login import LoginError
from app.core.navegador import Navegadores
from app.sites.cartimex import sesion as cartimex
from app.sites.sisegusa import sesion as sisegusa
from app.sites.xpc import sesion as xpc

SITIOS = {
    "cartimex": (cartimex, lambda q: [f"{cartimex.BASE}/catalogo?q={quote_plus(q)}",
                                      f"{cartimex.BASE}/htmx/catalogo/buscar?q={quote_plus(q)}"]),
    "xpc": (xpc, lambda q: [f"{xpc.BASE}/?s={quote_plus(q)}&post_type=product"]),
    "sisegusa": (sisegusa, lambda q: [f"{sisegusa.BASE}/shop?search={quote_plus(q)}"]),
}


async def main(clave: str, consulta: str):
    mod, urls = SITIOS[clave]
    async with Navegadores() as nav:
        c = nav.cliente(clave)
        try:
            await mod.iniciar_sesion(c)
            print("Login: OK")
        except LoginError as e:
            print(f"Login: FALLÓ -> {e}")
        for i, url in enumerate(urls(consulta)):
            r = await c.get(url, headers={"HX-Request": "true"} if "/htmx/" in url else None)
            t = r.text
            out = config.OUTPUT_DIR / f"probe_{clave}{'_' + str(i) if i else ''}.html"
            out.write_text(t, encoding="utf-8")
            print(f"\n{url}\n  HTTP {r.status_code} · {len(t)} caracteres · sesión detectada: {mod.sesion_activa(t)}")
            print(f"  precios con $: {len(re.findall(r'\$\s?\d', t))} · palabra 'stock': {len(re.findall(r'stock', t, re.I))}")
            print(f"  guardado: {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in SITIOS:
        sys.exit(f"Uso: python scripts\\05_probe_login.py <{'|'.join(SITIOS)}> \"consulta\"")
    sys.unraisablehook = lambda *_: None
    asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "ssd"))

"""Acceso a las webs compartido por todos los proveedores.

- cliente(clave): cliente HTTP propio de cada proveedor, con sus cookies guardadas en
  .session/cookies/<clave>.json (así no se inicia sesión en cada consulta). No usa navegador.
- http: cliente HTTP sin sesión (sitios públicos).
- edge_html(url): Edge con la sesión guardada; solo para sitios que aún lo necesitan (TecnoMega).
"""
import asyncio
import json

import httpx

from app import config
from app.core.crawler_client import EdgeCrawler

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0 Safari/537.36 Edg/130.0")
COOKIES_DIR = config.ROOT / ".session" / "cookies"


def _nuevo_cliente() -> httpx.AsyncClient:
    return httpx.AsyncClient(follow_redirects=True, timeout=45,
                             headers={"User-Agent": UA, "Accept-Language": "es-EC,es;q=0.9"})


def cargar_cookies(c: httpx.AsyncClient, clave: str) -> None:
    p = COOKIES_DIR / f"{clave}.json"
    if p.exists():
        for k in json.loads(p.read_text(encoding="utf-8")):
            c.cookies.set(k["name"], k["value"], domain=k["domain"], path=k["path"])


def guardar_cookies(c: httpx.AsyncClient, clave: str) -> None:
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)
    datos = [{"name": k.name, "value": k.value, "domain": k.domain, "path": k.path} for k in c.cookies.jar]
    (COOKIES_DIR / f"{clave}.json").write_text(json.dumps(datos), encoding="utf-8")


class Navegadores:
    def __init__(self):
        self._edge: EdgeCrawler | None = None
        self._lock = asyncio.Lock()
        self.http = _nuevo_cliente()
        self._clientes: dict[str, httpx.AsyncClient] = {}

    def cliente(self, clave: str) -> httpx.AsyncClient:
        if clave not in self._clientes:
            c = _nuevo_cliente()
            cargar_cookies(c, clave)
            self._clientes[clave] = c
        return self._clientes[clave]

    async def edge(self) -> EdgeCrawler:
        async with self._lock:
            if self._edge is None:
                e = EdgeCrawler()
                await e.__aenter__()
                self._edge = e
        return self._edge

    async def edge_html(self, url: str) -> str:
        return await (await self.edge()).get_html(url)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        for clave, c in self._clientes.items():
            guardar_cookies(c, clave)
            await c.aclose()
        await self.http.aclose()
        if self._edge is not None:
            await self._edge.__aexit__(*exc)

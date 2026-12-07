"""TecnoMega Store: búsqueda con la sesión de proveedor en Edge (determinístico, sin LLM)."""
import asyncio
from typing import Awaitable, Callable
from urllib.parse import quote

from app import config
from app.core.modelo import Resultado
from app.core.session_check import SessionExpired, logged_in
from app.sites.base import Proveedor
from app.sites.tecnomegastore.parser import count_sku_markers, parse_pagination, parse_products

SITIO = "TecnoMega"
LIMITE_SITIO = 20  # resultados por página cuando no se pide otro
FetchHtml = Callable[[str], Awaitable[str]]


class TecnoMegaExtractor:
    """Recorre las páginas de la búsqueda. Recibe la función que descarga HTML (Edge o falsa en pruebas)."""

    def __init__(self, fetch_html: FetchHtml, base_url: str | None = None, max_pages: int = 5,
                 por_pagina: int | None = 100, pausa: float = 1.0, log: Callable[[str], None] = print):
        self.fetch_html = fetch_html
        self.base = (base_url or config.TECNOMEGA_BASE_URL).rstrip("/")
        self.max_pages = max_pages
        self.por_pagina = por_pagina  # 20, 50 o 100 => &limit=N (confirmado en la búsqueda)
        self.pausa = pausa
        self.log = log

    # URL de búsqueda confirmada: /searchi/1/<texto>?page=N&limit=N
    def build_url(self, query: str, page: int = 1) -> str:
        url = f"{self.base}/searchi/1/{quote(query.strip(), safe='')}?page={page}"
        return url + (f"&limit={self.por_pagina}" if self.por_pagina else "")

    async def fetch_all(self, query: str) -> dict:
        todos: dict[str, dict] = {}
        avisos, total_esperado, paginas = [], None, 0
        page, pages_total = 1, None
        limite = self.por_pagina or LIMITE_SITIO
        while page <= self.max_pages:
            html = await self.fetch_html(self.build_url(query, page))
            if page == 1:
                ok, _ = logged_in(html)
                if not ok:
                    raise SessionExpired("No se detectó la sesión de proveedor. Inicia sesión en el Edge del programa y reintenta.")
            prods = parse_products(html, self.base)
            pag = parse_pagination(html)
            nuevos = [p for p in prods if p["sku"] not in todos]
            self.log(f"  [{SITIO}] Página {page}: {len(prods)} productos leídos"
                     + (f" (el sitio indica {pag['total']} en total, {pag['pages']} página(s))" if pag else ""))
            if page == 1 and pag and self.por_pagina and pag["limit"] != self.por_pagina:
                avisos.append(f"Se pidieron {self.por_pagina} por página pero el sitio usó {pag['limit']}.")
            if page == 1:
                marcas = count_sku_markers(html)
                if marcas > len(prods):
                    avisos.append(f"Se detectaron {marcas} productos en la página pero solo se pudieron leer {len(prods)}.")
            if page > 1 and pag and pag["page"] != page:
                avisos.append(f"Se pidió la página {page} pero el sitio devolvió la {pag['page']}; la paginación no avanzó.")
                break
            if page > 1 and not nuevos:
                avisos.append(f"La página {page} no trajo productos nuevos; la paginación pudo no avanzar.")
                break
            for p in nuevos:
                todos[p["sku"]] = p
            paginas = page
            if pag:
                total_esperado, pages_total = pag["total"], pag["pages"]
                limite = pag["limit"]
            if not prods or (pages_total is not None and page >= pages_total):
                break
            if pag is None and len(prods) < limite:
                break  # la búsqueda no declara total: una página incompleta es la última
            page += 1
            await asyncio.sleep(self.pausa)
        else:
            avisos.append(f"Se alcanzó el límite de {self.max_pages} páginas; puede haber más resultados (usa --max-paginas).")
        if pages_total and pages_total > self.max_pages:
            avisos.append(f"Hay {pages_total} páginas; se leyeron solo {self.max_pages} (límite).")
        return {"productos": list(todos.values()), "paginas": paginas, "total_esperado": total_esperado, "avisos": avisos}


class TecnoMega(Proveedor):
    clave = "tecnomega"
    nombre = SITIO
    requiere_login = True

    def __init__(self, nav, log=print, max_pages: int = 5, por_pagina: int | None = 100, pausa: float = 1.0):
        super().__init__(nav, log)
        self.ext = TecnoMegaExtractor(nav.edge_html, max_pages=max_pages, por_pagina=por_pagina, pausa=pausa, log=log)

    async def buscar(self, consulta: str) -> Resultado:
        d = await self.ext.fetch_all(consulta)
        return Resultado(self.clave, self.nombre, productos=d["productos"], total_esperado=d["total_esperado"],
                         paginas=d["paginas"], avisos=d["avisos"])

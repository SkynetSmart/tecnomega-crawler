"""Sisegusa: tienda Odoo 18. Búsqueda por HTTP con sesión (sin navegador).

- Búsqueda: GET /shop?search=<texto>&ppg=100  (páginas: /shop/page/N?search=...&ppg=100)
  Cada tarjeta: product_template_id, SKU, nombre, precio (itemprop="price").
- Stock: POST /website_sale/get_combination_info (JSON-RPC) -> free_qty (unidades libres).
- Marca: atributo "Marca" de la página del producto.
  Stock y marca solo se piden para los productos que pasaron los filtros (completar).
"""
import asyncio
import html as htmlmod
import re
from urllib.parse import quote_plus

from app import config
from app.core.modelo import Resultado, producto
from app.sites.base import Proveedor
from app.sites.sisegusa import sesion

POR_PAGINA = 100


def parse_busqueda(html: str, iva: float = 0.15, incluye_iva: bool = False) -> list[dict]:
    out, vistos = [], set()
    for chunk in html.split('itemtype="http://schema.org/Product"')[1:]:
        chunk = chunk.split("</form>")[0]
        tid = re.search(r'name="product_template_id" type="hidden" value="(\d+)"', chunk)
        nombre = re.search(r'itemprop="name"[^>]*content="([^"]*)"', chunk)
        precio = re.search(r'itemprop="price"[^>]*>([\d.]+)<', chunk)
        if not (tid and nombre and precio) or tid.group(1) in vistos:
            continue
        vistos.add(tid.group(1))
        sku = re.search(r"<strong>SKU:</strong>\s*([^<\s]+)", chunk)
        href = re.search(r'itemprop="name"[^>]*href="([^"?]+)', chunk) or re.search(r'href="(/shop/[^"?]+)', chunk)
        p = float(precio.group(1))
        out.append(producto(
            proveedor="sisegusa", sku=sku.group(1) if sku else tid.group(1),
            nombre=htmlmod.unescape(nombre.group(1)).strip(),
            precio_sin_iva=round(p / (1 + iva), 2) if incluye_iva else p,
            id_sitio=tid.group(1),   # product_template_id de Odoo (para pedir stock)
            enlace=f"{sesion.BASE}{href.group(1)}" if href else None))
    return out


def marca(html: str) -> str | None:
    m = re.search(r'data-value_name="([^"]+)" data-attribute_name="Marca"', html)
    return htmlmod.unescape(m.group(1)) if m else None


class Sisegusa(Proveedor):
    clave = "sisegusa"
    nombre = "Sisegusa"
    requiere_login = True

    def __init__(self, nav, log=print, max_pages: int = 3, concurrencia: int = 4):
        super().__init__(nav, log)
        self.c = nav.cliente(self.clave)
        self.max_pages = max_pages
        self.sem = asyncio.Semaphore(concurrencia)

    async def iniciar_sesion(self) -> None:
        await sesion.iniciar_sesion(self.c)

    def _url(self, q: str, page: int) -> str:
        pag = f"/page/{page}" if page > 1 else ""
        return f"{sesion.BASE}/shop{pag}?search={quote_plus(q)}&ppg={POR_PAGINA}"

    async def _get(self, url: str) -> str:
        r = await self.c.get(url)
        r.raise_for_status()
        return r.text

    async def buscar(self, consulta: str) -> Resultado:
        q = consulta.strip()
        incluye = config.SISEGUSA_PRECIO_INCLUYE_IVA
        html = await self.con_sesion(lambda: self._get(self._url(q, 1)), sesion.sesion_activa)
        prods, avisos, page = parse_busqueda(html, config.IVA, incluye), [], 1
        while f"/shop/page/{page + 1}?" in html:
            if page >= self.max_pages:
                avisos.append(f"Se leyeron solo {self.max_pages} páginas de {POR_PAGINA}; puede haber más resultados.")
                break
            page += 1
            html = await self._get(self._url(q, page))
            vistos = {p["id_sitio"] for p in prods}
            prods += [p for p in parse_busqueda(html, config.IVA, incluye) if p["id_sitio"] not in vistos]
        if incluye:
            avisos.append(f"Precio sin IVA calculado restando {config.IVA:.0%} al precio publicado.")
        self.log(f"  [{self.nombre}] {len(prods)} productos leídos")
        return Resultado(self.clave, self.nombre, productos=prods, paginas=page, avisos=avisos)

    async def _detalle(self, p: dict) -> None:
        tid = int(p["id_sitio"])
        async with self.sem:
            r = await self.c.post(f"{sesion.BASE}/website_sale/get_combination_info", json={
                "jsonrpc": "2.0", "method": "call", "id": 1,
                "params": {"product_template_id": tid, "product_id": False, "combination": [], "add_qty": 1,
                           "parent_combination": []}})
            info = (r.json() or {}).get("result") or {}
            if "free_qty" in info:
                q = int(info["free_qty"] or 0)
                p["stock"], p["disponible"] = {"TOTAL": q}, q > 0
            if p.get("enlace"):
                pag = await self.c.get(p["enlace"])
                p["marca"] = marca(pag.text) or p["marca"]

    async def completar(self, productos: list[dict], r: Resultado) -> None:
        res = await asyncio.gather(*(self._detalle(p) for p in productos), return_exceptions=True)
        if any(isinstance(x, Exception) for x in res):
            r.avisos.append("No se pudo leer stock/marca de algunos productos.")

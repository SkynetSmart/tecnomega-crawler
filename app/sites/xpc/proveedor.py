"""XPC: WooCommerce en /clientes/. Búsqueda por HTTP con sesión (sin navegador).

- Búsqueda: GET /clientes/?s=<texto>&post_type=product  (páginas siguientes: /clientes/page/N/?s=...)
  De aquí salen los IDs y el "Precio Distribuidor en Efectivo" (+IVA) que ve el cliente con sesión.
- Detalle: GET /clientes/wp-json/wc/store/v1/products?include=<ids>  (una sola petición)
  -> marca, categoría, SKU y stock (add_to_cart.maximum = unidades disponibles).
"""
import html as htmlmod
import re
from urllib.parse import quote_plus

from app.core.modelo import Resultado, producto
from app.sites.base import Proveedor
from app.sites.xpc import sesion

SIN_LIMITE = 9999   # WooCommerce usa este máximo cuando no controla stock


def precio_es(texto: str) -> float:
    """'1.203,45' -> 1203.45"""
    return float(texto.replace(".", "").replace(",", "."))


def parse_busqueda(html: str) -> list[tuple[str, float | None]]:
    """[(id, precio_sin_iva), ...] en el orden de la página."""
    out, vistos = [], set()
    for m in re.finditer(r'<li class="product type-product post-(\d+)', html):
        pid = m.group(1)
        if pid in vistos:
            continue
        vistos.add(pid)
        fin = html.find("</li>", m.end())
        chunk = html[m.end(): fin if fin > 0 else m.end() + 6000]
        mp = re.search(r'woocommerce-Price-amount amount"><bdi><span[^>]*>&#36;</span>([\d.,]+)', chunk)
        out.append((pid, precio_es(mp.group(1)) if mp else None))
    return out


def total_resultados(html: str) -> int | None:
    m = re.search(r"Mostrando (?:los |todos los )?(\d+) resultados", html) or re.search(r"de (\d+) resultados", html)
    return int(m.group(1)) if m else None


def desde_api(d: dict, precio: float | None) -> dict:
    pr = d.get("prices") or {}
    if precio is None and pr.get("price"):
        precio = int(pr["price"]) / 10 ** int(pr.get("currency_minor_unit", 2))
    maximo = (d.get("add_to_cart") or {}).get("maximum")
    stock = {"TOTAL": int(maximo)} if d.get("is_in_stock") and maximo and int(maximo) < SIN_LIMITE else {}
    if not d.get("is_in_stock"):
        stock = {"TOTAL": 0}
    cats = d.get("categories") or []
    return producto(
        proveedor="xpc", sku=d.get("sku") or str(d["id"]), nombre=htmlmod.unescape(d.get("name") or "").strip(),
        marca=", ".join(b["name"] for b in d.get("brands") or []) or None,
        linea=htmlmod.unescape(cats[0]["name"]) if cats else None, categorias=[c["slug"] for c in cats],
        precio_sin_iva=precio, stock=stock, disponible=bool(d.get("is_in_stock")), enlace=d.get("permalink"))


class XPC(Proveedor):
    clave = "xpc"
    nombre = "XPC"
    requiere_login = True

    def __init__(self, nav, log=print, max_pages: int = 5):
        super().__init__(nav, log)
        self.c = nav.cliente(self.clave)
        self.max_pages = max_pages

    async def iniciar_sesion(self) -> None:
        await sesion.iniciar_sesion(self.c)

    def _url(self, q: str, page: int) -> str:
        pag = f"page/{page}/" if page > 1 else ""
        return f"{sesion.BASE}/{pag}?s={quote_plus(q)}&post_type=product"

    async def _get(self, url: str) -> str:
        r = await self.c.get(url)
        if r.status_code == 404:
            return ""
        r.raise_for_status()
        return r.text

    async def buscar(self, consulta: str) -> Resultado:
        q = consulta.strip()
        html = await self.con_sesion(lambda: self._get(self._url(q, 1)), sesion.sesion_activa)
        total = total_resultados(html)
        filas, avisos, page = parse_busqueda(html), [], 1
        while f"/page/{page + 1}/" in html:
            if page >= self.max_pages:
                avisos.append(f"Se leyeron solo {self.max_pages} páginas; puede haber más resultados.")
                break
            page += 1
            html = await self._get(self._url(q, page))
            filas += [f for f in parse_busqueda(html) if f[0] not in {x[0] for x in filas}]
        precios = dict(filas)
        prods = []
        ids = [pid for pid, _ in filas]
        for i in range(0, len(ids), 100):
            r = await self.c.get(f"{sesion.BASE}/wp-json/wc/store/v1/products",
                                 params={"include": ",".join(ids[i:i + 100]), "per_page": 100})
            r.raise_for_status()
            por_id = {str(d["id"]): d for d in r.json()}
            prods += [desde_api(por_id[pid], precios[pid]) for pid in ids[i:i + 100] if pid in por_id]
        prods = [p for p in prods if p["precio_sin_iva"] is not None]
        self.log(f"  [{self.nombre}] {len(prods)} productos leídos")
        return Resultado(self.clave, self.nombre, productos=prods, total_esperado=total, paginas=page, avisos=avisos)

"""Cartimex: búsqueda por HTTP con sesión (sin navegador).

- Búsqueda: GET /htmx/catalogo/buscar?q=<texto> (fragmento HTML, todos los resultados en una página).
- Cada tarjeta trae sus datos en JSON (atributo data-rv): cod, nom, marca, precio (+IVA),
  disponibilidad por bodega (gye / uio: "Inmediato", "24 hrs", "48 hrs", "Reservado") y agotado.
- Sin sesión el JSON viene con "precio" vacío: así se detecta que hay que volver a iniciar sesión.
"""
import html as htmlmod
import json
import re
from urllib.parse import quote_plus

from app.core.modelo import Resultado, producto, texto_disponible
from app.sites.base import Proveedor
from app.sites.cartimex import sesion

_RV = re.compile(r"data-rv='([^']*)'")


def tarjetas(html: str) -> list[dict]:
    out = []
    for raw in _RV.findall(html):
        try:
            out.append(json.loads(htmlmod.unescape(raw)))
        except ValueError:
            continue
    return out


def con_precios(html: str) -> bool:
    """Sesión válida: hay tarjetas y traen precio (o no hay resultados, que también es válido)."""
    ts = tarjetas(html)
    return not ts or any(t.get("precio") for t in ts)


def parse(html: str, base: str = sesion.BASE) -> list[dict]:
    out, vistos = [], set()
    for d in tarjetas(html):
        cod, precio = d.get("cod"), d.get("precio")
        if not cod or not precio or cod in vistos:
            continue
        vistos.add(cod)
        disp = {k.upper(): (d.get(k) or "").strip() for k in ("gye", "uio") if k in d}
        if d.get("agotado"):
            disp = {k: "Agotado" for k in disp} or {}
        out.append(producto(
            proveedor="cartimex", sku=cod, nombre=re.sub(r"\s+", " ", d.get("nom") or "").strip(),
            marca=d.get("marca") or None, precio_sin_iva=float(precio), disponibilidad=disp,
            disponible=not d.get("agotado") and any(texto_disponible(t) for t in disp.values()),
            enlace=f"{base}/producto/{d['id']}" if d.get("id") else None))
    return out


class Cartimex(Proveedor):
    clave = "cartimex"
    nombre = "Cartimex"
    requiere_login = True

    def __init__(self, nav, log=print):
        super().__init__(nav, log)
        self.c = nav.cliente(self.clave)

    async def iniciar_sesion(self) -> None:
        await sesion.iniciar_sesion(self.c)

    async def buscar(self, consulta: str) -> Resultado:
        url = f"{sesion.BASE}/htmx/catalogo/buscar?q={quote_plus(consulta.strip())}"

        async def pedir():
            r = await self.c.get(url, headers={"HX-Request": "true", "Referer": f"{sesion.BASE}/catalogo"})
            r.raise_for_status()
            return r.text
        html = await self.con_sesion(pedir, con_precios)
        prods = parse(html)
        self.log(f"  [{self.nombre}] {len(prods)} productos leídos")
        return Resultado(self.clave, self.nombre, productos=prods, paginas=1)

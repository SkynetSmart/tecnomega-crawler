"""Intcomex: WebStore (SPA con microfrontends).

Login: manual en Edge (Azure B2C + reCAPTCHA; no automatizable).
Extracción: Edge vía CDP (Crawl4AI) lee el HTML renderizado por JavaScript.
La sesión se mantiene en el perfil dedicado de Edge.

Estructura real del HTML autenticado (capturada 2026-12-04):
  <div class="ecommproductcard" data-product-id="391246">
    <a class="ecommproductcard__linkincard" href="/es/XEC/store/detail/product/...">
    <h3 class="ecommproductcard__title">nombre</h3>
    <p class="ecommproductcard__brand">marca</p>
    precio: <span> dentro de ecommproductcard__pricerow  → "445.19"
    SKU/MPN: ecommtchipcommerce__text dentro de ecommmetaitem (tras label SKU/MPN)
    Stock: multilocationstockinfo → "5 uds. disponibles en Guayaquil"
           tooltip → Quito: 20 uds. / Guayaquil: 20 uds.
  Búsqueda: /es/XEC/store/search/?by=term&value=<query>
  Paginación: ecommpagination → "Mostrando 1 - 20 de 42"
"""
import asyncio
import html as htmlmod
import re
from urllib.parse import quote_plus

from app import config
from app.core.modelo import Resultado, producto
from app.sites.base import Proveedor

SITIO = "Intcomex"
BASE = "https://myservices.intcomex.com"
STORE = f"{BASE}/es/XEC/store"
SEARCH_URL = f"{STORE}/search/?by=term&value="
CARD_CLASS = "ecommproductcard"


def sesion_activa(html: str) -> bool:
    if "window.loggedIn=true" in html or "window.loggedIn = true" in html:
        return True
    if "userbutton__loginbutton" in html:
        return False
    return False


def _limpiar(html: str) -> str:
    return re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.S)


def parse_productos(html: str, incluye_iva: bool = False, iva: float = 0.15) -> list[dict]:
    clean = _limpiar(html)
    productos, vistos = [], set()
    parts = clean.split(f'class="{CARD_CLASS}"')
    for raw in parts[1:]:
        p = _parse_card(raw, incluye_iva, iva)
        if p and p["sku"] not in vistos:
            vistos.add(p["sku"])
            productos.append(p)
    return productos


def parse_paginacion(html: str) -> dict | None:
    m = re.search(r"Mostrando\s+(\d+)\s*-\s*(\d+)\s+de\s+(\d+)", html)
    if m:
        return {"desde": int(m.group(1)), "hasta": int(m.group(2)), "total": int(m.group(3))}
    return None


def _parse_card(card: str, incluye_iva: bool, iva: float) -> dict | None:
    # SKU y MPN: chip texts dentro del área meta
    meta_start = card.find(f"{CARD_CLASS}__meta")
    meta_area = card[meta_start:meta_start + 2000] if meta_start > -1 else ""
    chips = re.findall(r'ecommtchipcommerce__text[^>]*>([^<]+)', meta_area)
    # El primer metaitem es SKU, el segundo MPN
    labels = re.findall(r'ecommmetaitem__label[^>]*>([^<]+)', meta_area)
    sku, mpn = None, None
    chip_idx = 0
    for lbl in labels:
        if chip_idx < len(chips):
            if "SKU" in lbl.upper():
                sku = chips[chip_idx].strip()
            elif "MPN" in lbl.upper():
                mpn = chips[chip_idx].strip()
            chip_idx += 1

    if not sku:
        return None

    nombre_m = re.search(rf'{CARD_CLASS}__title[^>]*>([^<]+)', card)
    nombre = htmlmod.unescape(nombre_m.group(1).strip()) if nombre_m else None

    marca_m = re.search(rf'{CARD_CLASS}__brand[^>]*>([^<]+)', card)
    marca = htmlmod.unescape(marca_m.group(1).strip()) if marca_m else None

    precio = _extraer_precio(card, incluye_iva, iva)
    enlace = _extraer_enlace(card)
    stock = _extraer_stock(card)
    disponible = any(q > 0 for q in stock.values()) if stock else None

    pid = re.search(r'data-product-id="(\d+)"', card)

    p = producto(
        proveedor="intcomex", sku=sku,
        nombre=nombre, marca=marca,
        precio_sin_iva=precio,
        stock=stock, disponible=disponible,
        enlace=enlace,
        id_sitio=pid.group(1) if pid else None,
    )
    if mpn:
        p["linea"] = mpn
    return p


def _extraer_precio(card: str, incluye_iva: bool, iva: float) -> float | None:
    price_start = card.find("pricerow")
    if price_start == -1:
        return None
    chunk = card[price_start:price_start + 300]
    m = re.search(r"([\d,]+\.\d{2})", chunk)
    if not m:
        return None
    p = float(m.group(1).replace(",", ""))
    if p <= 0:
        return None
    return round(p / (1 + iva), 2) if incluye_iva else p


def _extraer_enlace(card: str) -> str | None:
    m = re.search(r'ecommproductcard__linkincard[^>]*href="([^"]+)"', card)
    if m:
        href = m.group(1)
        return BASE + href if href.startswith("/") else href
    return None


def _extraer_stock(card: str) -> dict:
    """Extrae stock por localidad del tooltip multilocationstockinfo."""
    stock = {}
    for m in re.finditer(r"(Quito|Guayaquil|Miami|Bogot[aá]|Lima|Panam[aá]|Santiago):\s*</[^>]+>\s*<[^>]+>(\d+)", card, re.S):
        ciudad = m.group(1)
        qty = int(m.group(2))
        stock[ciudad] = qty

    if not stock:
        m = re.search(r"(\d+)\s*uds\.?\s*(?:&nbsp;|\s)*disponibles?", card)
        if m:
            stock["TOTAL"] = int(m.group(1))

    return stock


class Intcomex(Proveedor):
    clave = "intcomex"
    nombre = SITIO
    requiere_login = True

    def __init__(self, nav, log=print, max_pages: int = 3, pausa: float = 2.0):
        super().__init__(nav, log)
        self.max_pages = max_pages
        self.pausa = pausa

    async def buscar(self, consulta: str) -> Resultado:
        q = consulta.strip()
        avisos = []

        html = await self.nav.edge_html(f"{SEARCH_URL}{quote_plus(q)}")

        if not sesion_activa(html):
            self.log(f"  [{SITIO}] Sesión no detectada. Abre Edge e inicia sesión en Intcomex.")
            return Resultado(self.clave, self.nombre,
                             error="Sesión de Intcomex no activa. Inicia sesión manualmente en Edge y reintenta.")

        incluye = config.INTCOMEX_PRECIO_INCLUYE_IVA
        prods = parse_productos(html, incluye, config.IVA)
        pag = parse_paginacion(html)
        paginas = 1

        self.log(f"  [{SITIO}] Página 1: {len(prods)} productos"
                 + (f" (de {pag['total']} total)" if pag else ""))

        if pag and pag["total"] > pag["hasta"]:
            total_pags = -(-pag["total"] // (pag["hasta"] - pag["desde"] + 1))
            if total_pags > self.max_pages:
                avisos.append(f"Hay ~{total_pags} páginas; se leyó solo la primera.")

        if not prods:
            avisos.append("No se encontraron productos o el parser no reconoció la estructura.")

        return Resultado(self.clave, self.nombre, productos=prods,
                         total_esperado=pag["total"] if pag else None,
                         paginas=paginas, avisos=avisos)

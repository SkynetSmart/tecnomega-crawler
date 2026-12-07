"""Siglo21: API REST (apiweb.siglo21.net) detrás de su tienda React. Sin navegador.

- Login: POST /api/v1/auth/login {"username", "password"} -> {"Access", "Refresh", "ListaPrecioId", ...}
  Lo único que se necesita del login es ListaPrecioId (la lista de precios del cliente); se guarda
  en .session/siglo21.json y se renueva cada SIGLO21_HORAS_LISTA horas.
- Búsqueda: GET /api/v1/productos21stock/retrieveAllDataProducts21stockPriceList/<lista>/1
            ?search=<texto>&page=N&page_size=100   (máximo 100 por página)
  Trae: ItemCode, ItemName, Marca, GrupoWeb, Price (sin IVA), stocks por bodega (Disponible, Descuento %).
"""
import json
import time
from urllib.parse import quote

from app import config
from app.core.login import LoginError, faltan
from app.core.modelo import Resultado, producto
from app.sites.base import Proveedor

API = "https://apiweb.siglo21.net"
WEB = "https://siglo21.net"
CLAVE = "siglo21"
POR_PAGINA = 100
HORAS_LISTA = 12
CACHE = config.ROOT / ".session" / "siglo21.json"


def slug(sku_imagen: str) -> str:
    """Igual que la web: quita # / - _ y espacios."""
    return "".join(ch for ch in (sku_imagen or "") if ch not in "#/-_ \t")


def desde_api(d: dict) -> dict | None:
    stocks = d.get("stocks") or []
    try:
        precio = float(d.get("Price") or (stocks[0]["Price"] if stocks else 0))
    except (TypeError, ValueError):
        return None
    desc = next((float(s["Descuento"]) for s in stocks if s.get("Descuento") not in (None, "", 0, "0")), 0.0)
    if desc > 0:
        precio = precio * (1 - desc / 100)
    if stocks:
        stock = {s["WhsCode"]: int(float(s.get("Disponible", s.get("Stock", 0)) or 0)) for s in stocks}
    else:
        stock = {k: int(float(v or 0)) for k, v in (d.get("stock_por_bodega") or {}).items()}
    s = slug(d.get("SkuImagen") or d.get("ItemCode"))
    return producto(proveedor=CLAVE, sku=d.get("ItemCode"), nombre=(d.get("ItemName") or "").strip(),
                    marca=d.get("Marca") or None, linea=d.get("GrupoWeb") or None,
                    categorias=[c for c in (d.get("Tipo"), d.get("Clase")) if c],
                    precio_sin_iva=round(precio, 2), stock=stock,
                    enlace=f"{WEB}/shop/product-basic/{quote(s)}" if s else None)


class Siglo21(Proveedor):
    clave = CLAVE
    nombre = "Siglo21"
    requiere_login = True

    def __init__(self, nav, log=print, max_pages: int = 3):
        super().__init__(nav, log)
        self.c = nav.cliente(self.clave)
        self.max_pages = max_pages

    async def lista_precio(self) -> int:
        try:
            d = json.loads(CACHE.read_text(encoding="utf-8"))
            if time.time() - d["ts"] < HORAS_LISTA * 3600:
                return int(d["lista"])
        except (OSError, ValueError, KeyError):
            pass
        await self.iniciar_sesion()
        return self._lista

    async def iniciar_sesion(self) -> None:
        usuario, clave = config.credenciales(self.clave)
        faltan(self.clave, usuario=usuario, clave=clave)
        r = await self.c.post(f"{API}/api/v1/auth/login", json={"username": usuario.strip().lower(), "password": clave},
                              headers={"Origin": WEB, "Referer": f"{WEB}/"})
        d = r.json() if "json" in r.headers.get("content-type", "") else {}
        if r.status_code != 200 or not d.get("Access"):
            raise LoginError(f"Siglo21: {d.get('message') or d.get('detail') or 'usuario o contraseña incorrectos'}")
        self._lista = int(d.get("ListaPrecioId") or 1)
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"lista": self._lista, "ts": time.time()}), encoding="utf-8")

    async def buscar(self, consulta: str) -> Resultado:
        lista = await self.lista_precio()
        url = f"{API}/api/v1/productos21stock/retrieveAllDataProducts21stockPriceList/{lista}/1"
        prods, avisos, page, total, paginas = [], [], 1, None, 1
        while True:
            r = await self.c.get(url, params={"search": consulta.strip(), "page": page, "page_size": POR_PAGINA},
                                 headers={"Origin": WEB, "Referer": f"{WEB}/"})
            r.raise_for_status()
            j = r.json()
            total, paginas = j.get("count"), j.get("total_pages") or 1
            prods += [p for p in (desde_api(d) for d in j.get("results") or []) if p]
            if page >= paginas:
                break
            if page >= self.max_pages:
                avisos.append(f"Se leyeron solo {self.max_pages} páginas de {POR_PAGINA}; puede haber más resultados.")
                break
            page += 1
        self.log(f"  [{self.nombre}] {len(prods)} productos leídos")
        return Resultado(self.clave, self.nombre, productos=prods, total_esperado=total, paginas=page, avisos=avisos)

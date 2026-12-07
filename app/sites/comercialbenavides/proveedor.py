"""Comercial Benavides: sitio público (sin login). Búsqueda por HTTP directo, sin abrir Edge.

- Búsqueda: GET /buscar?ss=<texto>  -> máximo 100 resultados, sin paginación.
- Stock por bodega: POST admin/api/internal/webservice_public.php {"action":"producto","codigo":<ref>}
  (limitado por IP: solo se consulta para los productos que ya pasaron los filtros).
"""
import asyncio
import codecs

from app import config
from app.core.modelo import Resultado
from app.sites.base import Proveedor
from app.sites.comercialbenavides.parser import parse_busqueda, total_resultados

TOPE_SITIO = 100


def _cp1252_fallback(e):
    return e.object[e.start:e.end].decode("cp1252", errors="replace"), e.end


codecs.register_error("cp1252_fallback", _cp1252_fallback)


def decodificar(contenido: bytes) -> str:
    """El sitio mezcla UTF-8 con tildes en Latin-1: se respetan ambas."""
    return contenido.decode("utf-8", errors="cp1252_fallback")


class Benavides(Proveedor):
    clave = "benavides"
    nombre = "Comercial Benavides"
    requiere_login = False

    def __init__(self, nav, log=print, concurrencia_stock: int = 3):
        super().__init__(nav, log)
        self.base = config.BENAVIDES_BASE_URL
        self.sem = asyncio.Semaphore(concurrencia_stock)

    async def buscar(self, consulta: str) -> Resultado:
        r = await self.nav.http.get(f"{self.base}/buscar", params={"ss": consulta.strip()})
        r.raise_for_status()
        html = decodificar(r.content)
        prods = parse_busqueda(html, config.IVA, config.BENAVIDES_PRECIO_INCLUYE_IVA)
        total = total_resultados(html)
        self.log(f"  [{self.nombre}] {len(prods)} productos leídos")
        avisos = []
        if config.BENAVIDES_PRECIO_INCLUYE_IVA:
            avisos.append(f"Precio sin IVA calculado restando {config.IVA:.0%} al precio publicado.")
        if (total or len(prods)) >= TOPE_SITIO:
            avisos.append(f"El sitio muestra como máximo {TOPE_SITIO} resultados; puede haber más. Afina la búsqueda.")
        return Resultado(self.clave, self.nombre, productos=prods, total_esperado=total, paginas=1, avisos=avisos)

    async def _stock(self, p: dict) -> str | None:
        async with self.sem:
            r = await self.nav.http.post(f"{self.base}/admin/api/internal/webservice_public.php",
                                         json={"action": "producto", "codigo": p["sku"]},
                                         headers={"Referer": p.get("enlace") or self.base})
        if r.status_code == 429:
            return "limite"
        data = r.json() if r.status_code == 200 else {}
        if data.get("status") == "success":
            filas = (data.get("data") or {}).get("IVExist") or []
            p["stock"] = {f["CodBodega"]: int(f.get("Exist") or 0) for f in filas}
        return None

    async def completar(self, productos: list[dict], r: Resultado) -> None:
        estados = await asyncio.gather(*(self._stock(p) for p in productos), return_exceptions=True)
        if any(e == "limite" for e in estados):
            r.avisos.append("El sitio limitó las consultas de stock por bodega; algunos productos solo muestran disponible/sin stock.")
        elif any(isinstance(e, Exception) for e in estados):
            r.avisos.append("No se pudo leer el stock por bodega de algunos productos.")

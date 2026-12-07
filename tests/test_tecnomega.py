"""Pruebas offline con HTML real guardado (no gastan créditos ni abren Edge).  python -m tests.test_tecnomega"""
import asyncio
import json
import re
from pathlib import Path

from app.core import branches as br
from app.core import filtros as fl
from app.core.buscador import cotizar
from app.core.filtros import Filtros
from app.core.markdown_builder import build_markdown
from app.core.session_check import SessionExpired, logged_in
from app.sites.comercialbenavides.parser import parse_busqueda, precio, total_resultados
from app.sites.comercialbenavides.proveedor import Benavides, decodificar
from app.sites.tecnomegastore.extractor import TecnoMega, TecnoMegaExtractor
from app.sites.tecnomegastore.parser import parse_pagination, parse_products

FIX = Path(__file__).parent / "fixtures"
HTML = (FIX / "categoria_ssd_m2.html").read_text(encoding="utf-8")
BEN = (FIX / "benavides_busqueda_ssd.html").read_text(encoding="utf-8")
BASE = "https://tecnomegastore.ec"
TM = br.load("tecnomega")


def silencio(*_):
    pass


class FakeResp:
    def __init__(self, status=200, text="", data=None):
        self.status_code, self.text, self._data = status, text, data
        self.content = text.encode("utf-8")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self, stock_status=200):
        self.posts, self.stock_status = [], stock_status

    async def get(self, url, params=None):
        return FakeResp(text=BEN)

    async def post(self, url, json=None, headers=None):
        self.posts.append(json["codigo"])
        if self.stock_status != 200:
            return FakeResp(self.stock_status, data={"message": "límite"})
        return FakeResp(data={"status": "success", "data": {"IVExist": [{"CodBodega": "B01PAU", "Exist": 1},
                                                                         {"CodBodega": "B02CUE", "Exist": 0}]}})


class FakeNav:
    def __init__(self, html=HTML, stock_status=200):
        self.html, self.http = html, FakeHttp(stock_status)

    async def edge_html(self, url):
        return self.html


def tm(nav=None, **kw):
    return TecnoMega(nav or FakeNav(), log=silencio, pausa=0, **kw)


def cot(consulta, f, provs):
    rs = asyncio.run(cotizar(consulta, f, provs))
    return rs, build_markdown(consulta, rs, f)


# ---------- TecnoMega ----------

def test_parser():
    prods = parse_products(HTML, BASE)
    assert len(prods) == 11, len(prods)
    p = next(x for x in prods if x["sku"] == "HDDKINSNV3S1000")
    assert p["precio_sin_iva"] == 143.6 and p["stock"]["G1"] == 197 and "/product/" in p["enlace"], p
    assert p["proveedor"] == "tecnomega" and p["marca"], p
    assert parse_pagination(HTML) == {"total": 11, "page": 1, "limit": 20, "pages": 1}
    assert logged_in(HTML) == (True, "USUARIO PRUEBA")
    assert logged_in("<html>publico</html>")[0] is False


def test_flujo_y_filtros():
    assert tm().ext.build_url("SSD M.2 1TB", 2) == f"{BASE}/searchi/1/SSD%20M.2%201TB?page=2&limit=100"
    _, md = cot("SSD M.2 1TB", Filtros(max_precio=150), [tm()])
    assert "$139.50" in md and "$143.60" in md and "$145.80" in md and "$230.70" not in md, md
    assert "sin IVA" in md and "Guayaquil Norte: 197 unidades" in md and "**Proveedor:** TecnoMega" in md
    _, md2 = cot("SSD M.2 1TB", Filtros(200, 240, "G1", True), [tm()])
    assert "Sin resultados" in md2   # los de $230-231 tienen G1 = 0
    rs = asyncio.run(cotizar("x", Filtros(coincidencia=0), [tm()], ask_range=lambda n, a, b: (None, 150.0)))
    assert len(rs[0].filtrados) == 3


def test_una_unidad():
    from app.core.markdown_builder import _unidades
    assert (_unidades(0), _unidades(1), _unidades(7)) == ("Sin stock", "1 unidad", "7 unidades")


def test_limit_en_url():
    e = TecnoMegaExtractor(None, por_pagina=100, pausa=0, log=silencio)
    assert e.build_url("SSD", 1) == f"{BASE}/searchi/1/SSD?page=1&limit=100"


def test_linea_y_categoria():
    prods = parse_products(HTML, BASE)
    k = next(p for p in prods if p["sku"] == "HDDKINSNV3S1000")
    assert k["linea"] == "DISCOS DUROS" and "4N030" in k["categorias"], k
    mezcla = [dict(k, sku="A"), dict(k, sku="B", linea="COMPUTADORES", categorias=["2N002"])]
    assert fl.lineas(mezcla) == {"DISCOS DUROS": 1, "COMPUTADORES": 1}
    assert [p["sku"] for p in fl.filtrar(mezcla, Filtros(linea="discos duros"))] == ["A"]
    assert [p["sku"] for p in fl.filtrar(mezcla, Filtros(linea="2n002"))] == ["B"]


def test_busqueda_sin_total_se_detiene_en_pagina_incompleta():
    """La búsqueda no declara totalProds: 11 productos con limit 20 => una sola lectura."""
    pidio = []
    sin_meta = re.sub(r'totalProds', 'noTotal', HTML)

    async def fetch(url):
        pidio.append(url)
        return sin_meta
    d = asyncio.run(TecnoMegaExtractor(fetch, por_pagina=20, pausa=0, log=silencio).fetch_all("SSD"))
    assert len(pidio) == 1 and len(d["productos"]) == 11 and not d["avisos"], (pidio, d["avisos"])


def test_busqueda_sin_total_pagina_llena_sigue():
    """Páginas llenas (11 con limit 11) => sigue pidiendo; la 3.ª vacía => termina."""
    pidio = []
    p1 = re.sub(r'totalProds', 'noTotal', HTML)
    p2 = _como_pagina(p1, 2)

    async def fetch(url):
        pidio.append(url)
        return p1 if "page=1" in url else p2 if "page=2" in url else "<html></html>"
    d = asyncio.run(TecnoMegaExtractor(fetch, por_pagina=11, pausa=0, log=silencio).fetch_all("SSD"))
    assert len(pidio) == 3 and len(d["productos"]) == 22 and d["paginas"] == 2, (pidio, len(d["productos"]), d["paginas"])


def test_sucursales_verificadas():
    assert br.label("S3", TM) == "Quito Matriz" and br.label("S2", TM) == "Quito Colón" and br.label("S5", TM) == "Quito Sur"
    assert br.label("G1", TM) == "Guayaquil Norte" and br.label("G2", TM) == "Guayaquil Sur"
    assert br.matches("G1", "Guayaquil Norte", TM) and not br.matches("G2", "Guayaquil Norte", TM)
    env = next(p for p in parse_products(HTML, BASE) if p["sku"] == "HDDENV1PENV9452")
    assert {br.label(c, TM) for c, q in env["stock"].items() if q > 0} == {"Quito Matriz", "Quito Colón", "Guayaquil Sur"}


def test_sesion_vencida_no_tumba_la_cotizacion():
    """TecnoMega sin sesión => error en su fila, pero Benavides igual responde."""
    nav = FakeNav(html="<html>sin sesion</html>")
    rs, md = cot("ssd", Filtros(), [tm(nav), Benavides(nav, log=silencio)])
    assert rs[0].error and "sesión" in rs[0].error and not rs[1].error and rs[1].filtrados, rs[0].error
    assert "❌" in md and "Comercial Benavides" in md
    try:
        asyncio.run(tm(nav).ext.fetch_all("x"))
        raise AssertionError("debía fallar")
    except SessionExpired:
        pass


def _con_total(html, total):
    return re.sub(r'(totalProds\\*":)\d+', rf"\g<1>{total}", html)


def _como_pagina(html, n):
    """Simula la página n: otro número de página y SKUs distintos."""
    html = re.sub(r'(\bpage\\*":)\d+', rf"\g<1>{n}", html)
    return re.sub(r'(\bsku\\*":\\*")', rf"\g<1>P{n}", html)


def test_paginacion_con_segunda_pagina():
    """Pág.1 dice 25 productos con limit 20 => 2 páginas; la pág.2 trae SKUs distintos."""
    pidio = []
    p1 = _con_total(HTML, 25)
    p2 = _como_pagina(p1, 2)

    async def fetch(url):
        pidio.append(url)
        return p2 if "page=2" in url else p1
    d = asyncio.run(TecnoMegaExtractor(fetch, pausa=0, log=silencio).fetch_all("SSD"))
    assert len(pidio) == 2 and "page=2" in pidio[1], pidio
    assert len(d["productos"]) == 22 and d["paginas"] == 2 and d["total_esperado"] == 25, (len(d["productos"]), d["avisos"])


def test_pagina_repetida_se_detiene():
    """Si el sitio ignora ?page=2 y devuelve la misma página, se detiene y avisa."""
    pidio = []

    async def fetch(url):
        pidio.append(url)
        return _con_total(HTML, 25)
    d = asyncio.run(TecnoMegaExtractor(fetch, pausa=0, log=silencio).fetch_all("SSD"))
    assert len(pidio) == 2 and len(d["productos"]) == 11 and d["avisos"], d["avisos"]


# ---------- Comercial Benavides ----------

def test_benavides_parser():
    ps = parse_busqueda(BEN, 0.15, precio_incluye_iva=False)
    assert len(ps) == 100 and total_resultados(BEN) == 100
    k = next(p for p in ps if p["sku"] == "30437")
    assert k["nombre"] == "Enclouser M.2 sata SSD UGREEN NGFF 5G" and k["marca"] == "UGREEN", k
    assert k["precio_sin_iva"] == 15.0 and k["disponible"] is True and k["enlace"].endswith("-30437"), k
    assert {p["disponible"] for p in ps} == {True, False}
    con_iva = parse_busqueda(BEN, 0.15, precio_incluye_iva=True)
    assert next(p for p in con_iva if p["sku"] == "30437")["precio_sin_iva"] == 13.04
    assert precio("$1.299,50") == 1299.5


def test_benavides_texto_mixto_utf8_latin1():
    assert decodificar("Cámaras ".encode("utf-8") + "Cámaras".encode("cp1252")) == "Cámaras Cámaras"


def test_benavides_stock_solo_de_filtrados():
    nav = FakeNav()
    rs, md = cot("ssd", Filtros(max_precio=20), [Benavides(nav, log=silencio)])
    r = rs[0]
    assert r.filtrados and len(nav.http.posts) == min(len(r.filtrados), 15), (len(r.filtrados), nav.http.posts)
    assert r.filtrados[0]["stock"] == {"B02CUE": 0}, r.filtrados[0]["stock"]   # Paute (B01PAU) se ignora
    assert "Cuenca Bodega 02: Sin stock" in md and "Paute" not in md and "máximo 100" in md, md


def test_benavides_stock_solo_en_paute_no_cuenta():
    """Las unidades de Paute no cuentan: con --en-stock, un producto que solo tiene stock allí se descarta."""
    rs, _ = cot("ssd", Filtros(max_precio=20, solo_stock=True), [Benavides(FakeNav(), log=silencio)])
    con_datos = [p for p in rs[0].filtrados if p["stock"]]
    assert not con_datos, con_datos   # los consultados tienen B02CUE=0 y solo B01PAU=1
    assert br.label("B03CUE", br.load("benavides")) == "Cuenca Bodega 03"
    assert br.matches("B02CUE", "Cuenca", br.load("benavides")) and br.matches("B03CUE", "cuenca", br.load("benavides"))


def test_benavides_limite_de_consultas():
    nav = FakeNav(stock_status=429)
    rs, md = cot("ssd", Filtros(max_precio=20, solo_stock=True), [Benavides(nav, log=silencio)])
    assert any("limitó" in a for a in rs[0].avisos) and rs[0].filtrados  # cae a disponible/sin stock
    assert all(p["disponible"] for p in rs[0].filtrados)


def test_dos_proveedores_ordenados_por_precio():
    nav = FakeNav()
    rs, md = cot("ssd", Filtros(min_precio=100, max_precio=150), [tm(nav), Benavides(nav, log=silencio)])
    precios = [float(x.replace(",", "")) for x in re.findall(r"Precio \(sin IVA\):\*\* \$([\d,.]+)", md)]
    assert precios == sorted(precios) and len(precios) == sum(len(r.filtrados) for r in rs)
    assert "**Proveedor:** TecnoMega" in md and "**Proveedor:** Comercial Benavides" in md


def test_relevancia_descarta_cables():
    """Benavides devuelve cables para 'ssd m.2 1tb'; con 2 de 3 palabras quedan solo los relevantes."""
    nav = FakeNav()
    rs, _ = cot("ssd m.2 1tb", Filtros(), [Benavides(nav, log=silencio)])
    nombres = [p["nombre"].lower() for p in rs[0].filtrados]
    assert nombres and not any("cable" in n for n in nombres), nombres
    assert any("kingston 1 tb" in n and "m.2" in n for n in nombres), nombres  # no dice "SSD" pero es relevante
    todos, _ = cot("ssd m.2 1tb", Filtros(coincidencia=0), [Benavides(FakeNav(), log=silencio)])
    assert len(todos[0].filtrados) == 100


def test_todas_las_palabras():
    p = {"nombre": "Disco duro solido Kingston 1 TB 2280 NV3 NVMe M.2", "marca": "KINGSTON", "linea": "SSD"}
    assert fl.contiene_palabras(p, "ssd m.2 1tb") and not fl.contiene_palabras(p, "ssd m.2 2tb")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)

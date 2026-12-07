"""Pruebas offline de Cartimex, XPC y Sisegusa con HTML/JSON reales guardados.  python -m tests.test_proveedores"""
import asyncio
import json
import re
from pathlib import Path

from app.core import branches as br
from app.core.buscador import cotizar
from app.core.filtros import Filtros
from app.core.markdown_builder import build_markdown
from app.sites.cartimex.proveedor import Cartimex, con_precios, parse as parse_cartimex
from app.sites.siglo21 import proveedor as s21
from app.sites.siglo21.proveedor import Siglo21, desde_api, slug
from app.sites.sisegusa.proveedor import Sisegusa, marca, parse_busqueda as parse_sisegusa
from app.sites.xpc.proveedor import XPC, parse_busqueda as parse_xpc, precio_es, total_resultados

FIX = Path(__file__).parent / "fixtures"
CART = (FIX / "cartimex_busqueda_ssd.html").read_text(encoding="utf-8")
XPC_HTML = (FIX / "xpc_busqueda_ssd.html").read_text(encoding="utf-8")
XPC_API = json.loads((FIX / "xpc_api_ssd.json").read_text(encoding="utf-8"))
SIS = (FIX / "sisegusa_busqueda_camara.html").read_text(encoding="utf-8")
S21 = json.loads((FIX / "siglo21_api_ssd_1tb.json").read_text(encoding="utf-8"))
CART_SIN_SESION = re.sub(r'(&#34;|")precio(&#34;|"): (&#34;|")[\d.]+(&#34;|")', r'\1precio\2: \3\4', CART)


def silencio(*_):
    pass


class Resp:
    def __init__(self, text="", status=200, data=None):
        self.text, self.status_code, self._data = text, status, data
        self.headers = {"content-type": "application/json" if data is not None else "text/html"}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self._data if self._data is not None else json.loads(self.text)


class Cliente:
    """Responde según un fragmento de la URL. Un valor puede ser lista (respuestas sucesivas) o función."""

    def __init__(self, rutas):
        self.rutas, self.llamadas = rutas, []

    async def get(self, url, params=None, headers=None):
        return self._r("GET", url, params)

    async def post(self, url, json=None, data=None, headers=None):
        return self._r("POST", url, json or data)

    def _r(self, metodo, url, cuerpo):
        self.llamadas.append((metodo, url, cuerpo))
        for frag, resp in self.rutas.items():
            if frag in url:
                if isinstance(resp, list):
                    return resp.pop(0) if len(resp) > 1 else resp[0]
                return resp(url, cuerpo) if callable(resp) else resp
        return Resp("", 404)


class Nav:
    def __init__(self, **clientes):
        self.clientes = clientes

    def cliente(self, clave):
        return self.clientes[clave]


def con_login_falso(prov):
    prov.logins = 0

    async def login():
        prov.logins += 1
    prov.iniciar_sesion = login
    return prov


def cot(consulta, f, provs):
    rs = asyncio.run(cotizar(consulta, f, provs))
    return rs, build_markdown(consulta, rs, f)


# ---------- Cartimex ----------

def test_cartimex_parser():
    ps = parse_cartimex(CART)
    assert len(ps) == 27, len(ps)
    p = next(x for x in ps if x["sku"] == "XT-AIOR7-MT")
    assert p["precio_sin_iva"] == 623.38 and p["marca"] == "XTRATECH", p
    assert p["disponibilidad"] == {"GYE": "Inmediato", "UIO": "Inmediato"} and p["disponible"], p
    assert p["enlace"] == "https://www.cartimex.com/producto/0300004811"
    assert con_precios(CART) and not con_precios(CART_SIN_SESION) and con_precios("<div>sin resultados</div>")
    assert parse_cartimex(CART_SIN_SESION) == []
    assert br.label("GYE", br.load("cartimex")) == "Guayaquil" and br.label("UIO", br.load("cartimex")) == "Quito"


def test_cartimex_vuelve_a_iniciar_sesion():
    c = Cliente({"/htmx/catalogo/buscar": [Resp(CART_SIN_SESION), Resp(CART)]})
    prov = con_login_falso(Cartimex(Nav(cartimex=c), log=silencio))
    rs, md = cot("ssd", Filtros(coincidencia=0), [prov])
    assert prov.logins == 1 and len(rs[0].productos) == 26 and not rs[0].error, (prov.logins, rs[0].error)
    assert "1 producto(s) sin precio publicado" in md   # uno viene con precio 0.00
    assert "Guayaquil: Inmediato" in md and "**Proveedor:** Cartimex" in md


def test_cartimex_disponibilidad_por_ciudad():
    ps = parse_cartimex(CART)
    reservado_uio = [p for p in ps if p["disponibilidad"].get("UIO") == "Reservado"]
    c = Cliente({"/htmx/": Resp(CART)})
    rs, _ = cot("ssd", Filtros(sucursal="Quito", coincidencia=0), [Cartimex(Nav(cartimex=c), log=silencio)])
    skus = {p["sku"] for p in rs[0].filtrados}
    assert all(p["sku"] not in skus for p in reservado_uio)
    assert all(p["disponibilidad"]["UIO"] not in ("Reservado", "Agotado") for p in rs[0].filtrados)


def test_cartimex_login_sin_credenciales_es_error_de_su_fila():
    c = Cliente({"/htmx/": Resp(CART_SIN_SESION), "/login": Resp("")})
    prov = Cartimex(Nav(cartimex=c), log=silencio)

    async def falla():
        from app.core.login import LoginError
        raise LoginError("faltan credenciales en .env: CARTIMEX_CLAVE")
    prov.iniciar_sesion = falla
    rs, md = cot("ssd", Filtros(), [prov])
    assert "CARTIMEX_CLAVE" in rs[0].error and "❌" in md


# ---------- XPC ----------

def _api(url, params):
    ids = params["include"].split(",")
    return Resp(data=[d for d in XPC_API if str(d["id"]) in ids])


def test_xpc_parser():
    filas = parse_xpc(XPC_HTML)
    assert len(filas) == 16 and total_resultados(XPC_HTML) == 16
    assert dict(filas)["321273"] == 1203.45 and precio_es("1.203,45") == 1203.45


def test_xpc_busqueda_y_api():
    c = Cliente({"/wp-json/wc/store/v1/products": _api, "?s=": Resp(XPC_HTML)})
    rs, md = cot("ssd", Filtros(coincidencia=0), [XPC(Nav(xpc=c), log=silencio)])
    ps = rs[0].productos
    assert len(ps) == 16, len(ps)
    netac = next(p for p in ps if p["sku"] == "HDDNETNT01NV1TB")
    api = next(d for d in XPC_API if d["sku"] == "HDDNETNT01NV1TB")
    assert netac["precio_sin_iva"] == 159.56 and netac["marca"] == "Netac" and netac["linea"], netac
    assert netac["stock"] == {"TOTAL": api["add_to_cart"]["maximum"]}, netac
    assert "Stock total:" in md and "**Proveedor:** XPC" in md
    assert sum(1 for m, u, _ in c.llamadas if "wp-json" in u) == 1   # una sola petición a la API


def test_xpc_sesion_vencida():
    sin = XPC_HTML.replace('class="logged-in"', 'class="home"')
    c = Cliente({"/wp-json/": _api, "?s=": [Resp(sin), Resp(XPC_HTML)]})
    prov = con_login_falso(XPC(Nav(xpc=c), log=silencio))
    rs, _ = cot("ssd", Filtros(), [prov])
    assert prov.logins == 1 and rs[0].productos and not rs[0].error


# ---------- Sisegusa ----------

def test_sisegusa_parser():
    ps = parse_sisegusa(SIS)
    assert len(ps) == 30, len(ps)
    p = next(x for x in ps if x["sku"] == "DS-2CD1023G2-LIU")
    assert p["precio_sin_iva"] == 38.76 and p["id_sitio"] == "3729" and "/shop/" in p["enlace"], p
    con_iva = next(x for x in parse_sisegusa(SIS, 0.15, incluye_iva=True) if x["sku"] == "DS-2CD1023G2-LIU")
    assert con_iva["precio_sin_iva"] == 33.7
    assert marca('<input data-value_name="Hikvision" data-attribute_name="Marca"/>') == "Hikvision"


def test_sisegusa_completa_stock_y_marca_solo_de_filtrados():
    def combinacion(url, cuerpo):
        tid = cuerpo["params"]["product_template_id"]
        return Resp(data={"result": {"free_qty": 7.0 if tid == 3729 else 0.0}})
    c = Cliente({"/website_sale/get_combination_info": combinacion,
                 "/shop/page/2": Resp(SIS),
                 "/shop?search=": Resp(SIS),
                 "/shop/": Resp('<input data-value_name="Hikvision" data-attribute_name="Marca"/>')})
    rs, md = cot("camara", Filtros(max_precio=40, coincidencia=0), [Sisegusa(Nav(sisegusa=c), log=silencio)])
    r = rs[0]
    assert len(r.productos) == 30 and r.paginas == 2   # la pág. 2 repetida no duplica
    stock_pedidos = [x for x in c.llamadas if "combination" in x[1]]
    assert len(stock_pedidos) == min(len([p for p in r.productos if p["precio_sin_iva"] <= 40]), 15)
    p = next(x for x in r.filtrados if x["sku"] == "DS-2CD1023G2-LIU")
    assert p["stock"] == {"TOTAL": 7} and p["marca"] == "Hikvision", p
    assert "Stock total: 7 unidades" in md


def test_productos_sin_precio_se_omiten():
    cero = SIS.replace('itemprop="price" style="display:none;">38.76<', 'itemprop="price" style="display:none;">0.0<')
    c = Cliente({"/shop?search=": Resp(cero), "/shop/page/": Resp(cero)})
    rs, md = cot("camara", Filtros(coincidencia=0), [Sisegusa(Nav(sisegusa=c), log=silencio)])
    assert len(rs[0].productos) == 29 and "sin precio publicado" in md


# ---------- Siglo21 ----------

def test_siglo21_desde_api():
    ps = [desde_api(d) for d in S21["results"]]
    assert len(ps) == 13 and all(ps)
    k = next(p for p in ps if p["sku"] == "KINSSDM.2SNV3S/1000G")
    assert k["marca"] == "KINGSTON" and k["linea"] == "ALMACENAMIENTO" and k["precio_sin_iva"] > 0, k
    assert set(k["stock"]) == {"CDTERMIK", "CDBOSQUE", "CDGARZOT", "BODEXTER"}, k["stock"]
    assert k["enlace"] == "https://siglo21.net/shop/product-basic/KINSSDM.2SNV3S1000G"
    assert slug("ADA#SSD/X-1_2 3") == "ADASSDX123"
    con_desc = dict(S21["results"][0], Price="100", stocks=[dict(S21["results"][0]["stocks"][0], Descuento="10")])
    assert desde_api(con_desc)["precio_sin_iva"] == 90.0
    assert br.label("CDBOSQUE", br.load("siglo21")) == "Quito Bodega Bosque"


def test_siglo21_login_y_lista_en_cache(tmp=None):
    import tempfile
    tmpdir = Path(tempfile.mkdtemp())
    original = s21.CACHE
    s21.CACHE = tmpdir / "siglo21.json"
    try:
        c = Cliente({"/auth/login": Resp(data={"Access": "x", "Refresh": "y", "ListaPrecioId": 3}),
                     "PriceList/3/1": Resp(data=S21)})
        prov = Siglo21(Nav(siglo21=c), log=silencio)
        import app.config as cfg
        viejo = cfg.credenciales
        cfg.credenciales = lambda clave: ("Usuario@Correo.com ", "clave")
        try:
            rs, md = cot("ssd 1tb", Filtros(), [prov])
            rs2, _ = cot("ssd 1tb", Filtros(), [Siglo21(Nav(siglo21=c), log=silencio)])
        finally:
            cfg.credenciales = viejo
        logins = [x for x in c.llamadas if "/auth/login" in x[1]]
        assert len(logins) == 1 and logins[0][2]["username"] == "usuario@correo.com", logins   # 2.ª consulta usa la caché
        assert len(rs[0].productos) == 13 and len(rs2[0].productos) == 13 and "Quito (UIO)" in md
    finally:
        s21.CACHE = original


def test_siglo21_login_fallido():
    import tempfile
    original = s21.CACHE
    s21.CACHE = Path(tempfile.mkdtemp()) / "siglo21.json"
    try:
        c = Cliente({"/auth/login": Resp(status=401, data={"detail": "Credenciales inválidas"})})
        import app.config as cfg
        viejo = cfg.credenciales
        cfg.credenciales = lambda clave: ("a@b.com", "mala")
        try:
            rs, md = cot("ssd", Filtros(), [Siglo21(Nav(siglo21=c), log=silencio)])
        finally:
            cfg.credenciales = viejo
        assert "Credenciales inválidas" in rs[0].error and "❌" in md
    finally:
        s21.CACHE = original


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)

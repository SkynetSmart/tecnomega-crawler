"""Pruebas offline del proveedor Intcomex (sin red).  python -m tests.test_intcomex"""
from pathlib import Path

from app.sites.intcomex.proveedor import sesion_activa, parse_productos, parse_paginacion

FIXTURES = Path(__file__).parent / "fixtures"
HTML = (FIXTURES / "intcomex_muestra.html").read_text(encoding="utf-8")


def test_sesion_activa_detecta_loggedIn():
    assert sesion_activa(HTML) is True


def test_sesion_no_activa_sin_login():
    html = '<script>window.loggedIn=false</script><button class="userbutton__loginbutton">Iniciar Sesión</button>'
    assert sesion_activa(html) is False


def test_parser_lee_3_productos():
    prods = parse_productos(HTML)
    assert len(prods) == 3


def test_parser_extrae_sku():
    prods = parse_productos(HTML)
    skus = {p["sku"] for p in prods}
    assert "DH200SDK24" in skus
    assert "DH480KNG24" in skus
    assert "XX000AGO01" in skus


def test_parser_nombre_y_marca():
    prods = parse_productos(HTML)
    sandisk = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert sandisk["proveedor"] == "intcomex"
    assert "SanDisk" in sandisk["nombre"]
    assert sandisk["marca"] == "SanDisk"


def test_parser_mpn_en_linea():
    prods = parse_productos(HTML)
    sandisk = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert sandisk["linea"] == "SDSSDA-2T00-G28"


def test_parser_precio():
    prods = parse_productos(HTML)
    sandisk = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert sandisk["precio_sin_iva"] == 445.19
    kingston = next(p for p in prods if p["sku"] == "DH480KNG24")
    assert kingston["precio_sin_iva"] == 84.84


def test_parser_precio_con_iva():
    prods = parse_productos(HTML, incluye_iva=True, iva=0.15)
    sandisk = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert sandisk["precio_sin_iva"] < 445.19
    assert abs(sandisk["precio_sin_iva"] - round(445.19 / 1.15, 2)) < 0.01


def test_parser_enlace():
    prods = parse_productos(HTML)
    p = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert p["enlace"] is not None
    assert "intcomex.com" in p["enlace"]
    assert "product" in p["enlace"]


def test_parser_stock_por_ciudad():
    prods = parse_productos(HTML)
    sandisk = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert sandisk["stock"]["Quito"] == 20
    assert sandisk["stock"]["Guayaquil"] == 20
    assert sandisk["disponible"] is True


def test_parser_stock_solo_quito():
    prods = parse_productos(HTML)
    kingston = next(p for p in prods if p["sku"] == "DH480KNG24")
    assert kingston["stock"]["Quito"] == 5
    assert kingston["stock"]["Guayaquil"] == 0
    assert kingston["disponible"] is True


def test_parser_sin_stock():
    prods = parse_productos(HTML)
    agotado = next(p for p in prods if p["sku"] == "XX000AGO01")
    assert agotado["disponible"] is False or agotado["stock"].get("TOTAL", 0) == 0


def test_parser_id_sitio():
    prods = parse_productos(HTML)
    sandisk = next(p for p in prods if p["sku"] == "DH200SDK24")
    assert sandisk["id_sitio"] == "391246"


def test_parser_sin_duplicados():
    doble = HTML + HTML
    prods = parse_productos(doble)
    skus = [p["sku"] for p in prods]
    assert len(skus) == len(set(skus))


def test_paginacion():
    pag = parse_paginacion(HTML)
    assert pag is not None
    assert pag["desde"] == 1
    assert pag["hasta"] == 20
    assert pag["total"] == 42


def test_sesion_activa_pagina_real_sin_login():
    """Verifica que el HTML capturado real (sin login) se detecta como no-activo."""
    real = FIXTURES / "intcomex_busqueda_captura.html"
    if real.exists():
        html_real = real.read_text(encoding="utf-8")
        if "loggedIn=true" in html_real:
            assert sesion_activa(html_real) is True
        else:
            assert sesion_activa(html_real) is False


def test_parser_con_html_real():
    """Si hay HTML real capturado con sesión, verifica que el parser extraiga productos."""
    real = FIXTURES / "intcomex_busqueda_captura.html"
    if real.exists():
        html_real = real.read_text(encoding="utf-8")
        if "loggedIn=true" in html_real:
            prods = parse_productos(html_real)
            assert len(prods) > 0, "El HTML real con sesión debería tener productos"
            for p in prods[:5]:
                assert p["sku"], f"Producto sin SKU: {p}"
                assert p["precio_sin_iva"] is not None, f"Producto sin precio: {p['sku']}"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK ", name)

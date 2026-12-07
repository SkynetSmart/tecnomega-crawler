"""Inicio de sesión por HTTP (sin navegador) para sitios con usuario y contraseña."""
import re

import httpx


class LoginError(Exception):
    pass


def campo_oculto(html: str, nombre: str) -> str | None:
    """Valor de <input name="nombre" value="..."> (en cualquier orden de atributos)."""
    for tag in re.findall(r"<input[^>]*>", html):
        if re.search(rf'name="{re.escape(nombre)}"', tag):
            m = re.search(r'value="([^"]*)"', tag)
            return m.group(1) if m else ""
    return None


def mensaje_error(html: str) -> str:
    """Primer mensaje de error visible tras un login fallido (para mostrarlo al usuario)."""
    for pat in (r'class="[^"]*(?:alert-danger|woocommerce-error|text-red-\d+|error)[^"]*"[^>]*>(.*?)</',
                r'role="alert"[^>]*>(.*?)</'):
        for m in re.finditer(pat, html, re.S | re.I):
            txt = re.sub(r"<[^>]+>|\s+", " ", m.group(1)).strip()
            if 3 < len(txt) < 200:
                return txt
    return "credenciales rechazadas o formulario cambiado"


def faltan(proveedor: str, **valores) -> None:
    vacios = [k for k, v in valores.items() if not v]
    if vacios:
        nombres = ", ".join(f"{proveedor.upper()}_{k.upper()}" for k in vacios)
        raise LoginError(f"faltan credenciales en .env: {nombres}")


async def get_ok(c: httpx.AsyncClient, url: str, **kw) -> httpx.Response:
    r = await c.get(url, **kw)
    if r.status_code >= 400:
        raise LoginError(f"{url} respondió {r.status_code}")
    return r

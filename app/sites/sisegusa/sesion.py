"""Sisegusa: tienda Odoo. Login POST /web/login con csrf_token + correo + contraseña."""
import httpx

from app import config
from app.core.login import LoginError, campo_oculto, faltan, get_ok, mensaje_error

BASE = "https://www.sisegusa.com"
CLAVE = "sisegusa"


def sesion_activa(html: str) -> bool:
    # Sin sesión cada producto dice "Iniciar sesión ... ver precio" y el menú ofrece /web/login.
    return "ver precio" not in html and "/web/session/logout" in html


async def iniciar_sesion(c: httpx.AsyncClient) -> None:
    usuario, clave = config.credenciales(CLAVE)
    faltan(CLAVE, usuario=usuario, clave=clave)
    r = await get_ok(c, f"{BASE}/web/login")
    csrf = campo_oculto(r.text, "csrf_token")
    if not csrf:
        raise LoginError("Sisegusa: no se encontró el token del formulario de login")
    r = await c.post(f"{BASE}/web/login", data={
        "csrf_token": csrf, "login": usuario, "password": clave, "type": "password", "redirect": "/shop",
    }, headers={"Referer": f"{BASE}/web/login", "Origin": BASE})
    if r.url.path.startswith("/web/login") or 'name="password"' in r.text:
        raise LoginError(f"Sisegusa: {mensaje_error(r.text)}")

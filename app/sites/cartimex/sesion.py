"""Cartimex: login POST /login con cédula/RUC + email + contraseña (sin captcha ni token)."""
import httpx

from app import config
from app.core.login import LoginError, faltan, get_ok, mensaje_error

BASE = "https://www.cartimex.com"
CLAVE = "cartimex"


def sesion_activa(html: str) -> bool:
    # Sin sesión el sitio muestra el formulario de login o el enlace "/login"; con sesión, la salida.
    t = html.lower()
    return ('href="/logout"' in t or "cerrar sesi" in t) and 'name="cedula"' not in t


async def iniciar_sesion(c: httpx.AsyncClient) -> None:
    email, clave = config.credenciales(CLAVE)
    cedula = config.dato(CLAVE, "cedula")
    faltan(CLAVE, cedula=cedula, usuario=email, clave=clave)
    await get_ok(c, f"{BASE}/login")  # cookies iniciales (Cloudflare / session_uuid)
    r = await c.post(f"{BASE}/login", data={"cedula": cedula, "email": email, "password": clave},
                     headers={"Referer": f"{BASE}/login", "Origin": BASE})
    if r.url.path.rstrip("/") == "/login" or 'name="cedula"' in r.text:
        raise LoginError(f"Cartimex: {mensaje_error(r.text)}")

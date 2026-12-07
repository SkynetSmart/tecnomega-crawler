"""XPC: WordPress + WooCommerce en /clientes/. Login por el formulario de "Mi cuenta" (con nonce)."""
import re

import httpx

from app import config
from app.core.login import LoginError, campo_oculto, faltan, get_ok, mensaje_error

BASE = "https://xpc.com.ec/clientes"
CLAVE = "xpc"
CUENTA = f"{BASE}/mi-cuenta/"


def sesion_activa(html: str) -> bool:
    # WordPress añade la clase "logged-in" al <body> cuando hay sesión.
    return bool(re.search(r'<body[^>]*class="[^"]*\blogged-in\b', html)) or "customer-logout" in html


async def iniciar_sesion(c: httpx.AsyncClient) -> None:
    usuario, clave = config.credenciales(CLAVE)
    faltan(CLAVE, usuario=usuario, clave=clave)
    r = await get_ok(c, CUENTA)
    if sesion_activa(r.text):
        return
    nonce = campo_oculto(r.text, "woocommerce-login-nonce")
    if not nonce:
        raise LoginError("XPC: no se encontró el formulario de login (¿cambió la web?)")
    r = await c.post(CUENTA, data={
        "username": usuario, "password": clave, "rememberme": "forever",
        "woocommerce-login-nonce": nonce, "_wp_http_referer": "/clientes/mi-cuenta/", "login": "Acceder",
    }, headers={"Referer": CUENTA, "Origin": "https://xpc.com.ec"})
    if not sesion_activa(r.text):
        raise LoginError(f"XPC: {mensaje_error(r.text)}")

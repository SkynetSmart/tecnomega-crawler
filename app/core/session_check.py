"""¿La página se leyó con la sesión de proveedor activa?"""
import re

# Menú de usuario del encabezado: punto verde + nombre de la cuenta
_USER = re.compile(r'bg-green-400[^<]*</div></div><span class=\\*"text-xs\\*">([^<\\]+)')


class SessionExpired(Exception):
    pass


def logged_in(html: str) -> tuple[bool, str | None]:
    m = _USER.search(html)
    return (True, m.group(1).strip()) if m else (False, None)

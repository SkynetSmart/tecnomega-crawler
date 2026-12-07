"""Contrato que cumple cada proveedor (una carpeta por sitio en app/sites/)."""
from typing import Awaitable, Callable

from app.core.login import LoginError
from app.core.modelo import Resultado


class Proveedor:
    clave: str = ""            # identificador corto: "tecnomega", "benavides", ...
    nombre: str = ""           # nombre visible en el informe
    requiere_login: bool = False

    def __init__(self, nav, log: Callable[[str], None] = print):
        self.nav = nav          # app.core.navegador.Navegadores (o un falso en las pruebas)
        self.log = log

    async def buscar(self, consulta: str) -> Resultado:
        """Lee los resultados del sitio. Devuelve Resultado con productos en formato estándar."""
        raise NotImplementedError

    async def completar(self, productos: list[dict], r: Resultado) -> None:
        """Opcional: añade datos caros (p. ej. stock por bodega) solo a los productos ya filtrados."""
        return None

    # --- ayuda para sitios con usuario y contraseña ---
    async def iniciar_sesion(self) -> None:
        raise NotImplementedError

    async def con_sesion(self, pedir: Callable[[], Awaitable[str]], activa: Callable[[str], bool]) -> str:
        """Pide la página; si la sesión guardada venció, inicia sesión y la pide otra vez."""
        html = await pedir()
        if activa(html):
            return html
        self.log(f"  [{self.nombre}] iniciando sesión…")
        await self.iniciar_sesion()
        html = await pedir()
        if not activa(html):
            raise LoginError("se inició sesión pero el sitio no muestra precios de cliente")
        return html

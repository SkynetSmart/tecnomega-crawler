"""Consulta a varios proveedores en paralelo y aplica los mismos filtros a todos."""
import asyncio
import time
from typing import Callable

from app.core import branches as br
from app.core import filtros as fl
from app.core.modelo import Resultado

AskRange = Callable[[int, float, float], tuple[float | None, float | None]]
AskLinea = Callable[[dict], str | None]


async def _uno(prov, consulta: str, timeout: float) -> Resultado:
    t0 = time.perf_counter()
    try:
        r = await asyncio.wait_for(prov.buscar(consulta), timeout)
    except asyncio.TimeoutError:
        r = Resultado(prov.clave, prov.nombre, error=f"no respondió en {timeout:.0f} s")
    except Exception as e:  # un proveedor caído no debe tumbar la cotización
        r = Resultado(prov.clave, prov.nombre, error=str(e) or e.__class__.__name__)
    sin_precio = [p for p in r.productos if not p.get("precio_sin_iva") or p["precio_sin_iva"] <= 0]
    if sin_precio:
        r.productos = [p for p in r.productos if p not in sin_precio]
        r.avisos.append(f"{len(sin_precio)} producto(s) sin precio publicado se omitieron.")
    for p in r.productos:
        p["proveedor"] = prov.clave
    r.segundos = time.perf_counter() - t0
    return r


async def cotizar(consulta: str, f: fl.Filtros, proveedores: list, *, timeout: float = 120,
                  ask_range: AskRange | None = None, ask_linea: AskLinea | None = None,
                  umbral: int = 6, max_completar: int = 15) -> list[Resultado]:
    """proveedores: instancias de app.sites.base.Proveedor. Devuelve un Resultado por proveedor."""
    resultados = await asyncio.gather(*(_uno(p, consulta, timeout) for p in proveedores))
    todos = [p for r in resultados for p in r.productos]

    # Preguntas interactivas sobre el conjunto de todos los proveedores
    lns = fl.lineas(todos)
    if ask_linea and f.linea is None and len(lns) > 1:
        f.linea = ask_linea(lns)
    if ask_range and f.min_precio is None and f.max_precio is None:
        base = [p for p in todos if fl.pasa_basico(p, f, consulta)]
        if len(base) > umbral:
            precios = [p["precio_sin_iva"] for p in base]
            f.min_precio, f.max_precio = ask_range(len(base), min(precios), max(precios))

    for prov, r in zip(proveedores, resultados):
        if r.error:
            continue
        basicos = sorted((p for p in r.productos if fl.pasa_basico(p, f, consulta)), key=lambda p: p["precio_sin_iva"])
        try:
            await prov.completar(basicos[:max_completar], r)
        except Exception as e:
            r.avisos.append(f"No se pudo completar el stock por sucursal: {e}")
        branches = br.load(r.clave)
        for p in basicos:
            br.quitar_ignoradas(p, branches)
        r.filtrados = [p for p in basicos if fl.pasa_stock(p, f, branches)]
    return resultados

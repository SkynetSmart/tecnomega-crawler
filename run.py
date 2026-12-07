"""CLI: cotiza en todos los proveedores (o los indicados) y genera un .md.

  python run.py "SSD M.2 1TB"
  python run.py "SSD M.2 1TB" --max-precio 150
  python run.py "SSD M.2 1TB" --proveedores benavides
  python run.py "SSD M.2 1TB" --min-precio 100 --max-precio 250 --sucursal Guayaquil --en-stock
  python run.py "SSD M.2 1TB" --linea "discos duros" --todas-palabras
  python run.py "SSD M.2 1TB" --interactivo
"""
import argparse
import asyncio
import re
import sys
from datetime import datetime

from app import config
from app.core.buscador import cotizar
from app.core.filtros import Filtros
from app.core.markdown_builder import build_markdown
from app.core.navegador import Navegadores
from app.sites.registro import PROVEEDORES
from app.sites.tecnomegastore.extractor import TecnoMega


def preguntar_rango(n, pmin, pmax):
    print(f"\nSe encontraron {n} productos entre ${pmin:,.2f} y ${pmax:,.2f} (sin IVA).")

    def pedir(txt):
        v = input(txt).strip().replace(",", ".").replace("$", "")
        return float(v) if v else None

    try:
        return pedir("¿Desde qué precio? (Enter = sin mínimo): "), pedir("¿Hasta qué precio? (Enter = sin máximo): ")
    except ValueError:
        print("Valor no válido; se muestran todos.")
        return None, None


def preguntar_linea(lineas):
    nombres = sorted(lineas, key=lambda k: -lineas[k])
    print("\nLos resultados mezclan varias líneas de producto:")
    for i, n in enumerate(nombres, 1):
        print(f"  {i}) {n} ({lineas[n]})")
    r = input("¿Cuál línea? Escribe el número (Enter = todas): ").strip()
    return nombres[int(r) - 1] if r.isdigit() and 1 <= int(r) <= len(nombres) else None


async def main(a):
    claves = [c.strip().lower() for c in a.proveedores.split(",")] if a.proveedores else list(PROVEEDORES)
    desconocidos = [c for c in claves if c not in PROVEEDORES]
    if desconocidos:
        sys.exit(f"Proveedor desconocido: {', '.join(desconocidos)}. Disponibles: {', '.join(PROVEEDORES)}")
    f = Filtros(a.min_precio, a.max_precio, a.sucursal, a.en_stock, a.linea,
                1.0 if a.todas_palabras else a.coincidencia)
    async with Navegadores() as nav:
        provs = [TecnoMega(nav, max_pages=a.max_paginas, por_pagina=a.por_pagina) if c == "tecnomega" else PROVEEDORES[c](nav)
                 for c in claves]
        print(f"Consultando: {', '.join(p.nombre for p in provs)}")
        resultados = await cotizar(a.consulta, f, provs,
                                   ask_range=preguntar_rango if a.interactivo else None,
                                   ask_linea=preguntar_linea if a.interactivo else None)
    md = build_markdown(a.consulta, resultados, f)
    slug = re.sub(r"[^a-z0-9]+", "_", a.consulta.lower()).strip("_")[:40]
    out = config.OUTPUT_DIR / f"cotizacion_{slug}_{datetime.now():%Y%m%d_%H%M%S}.md"
    out.write_text(md, encoding="utf-8")
    print()
    for r in resultados:
        estado = f"ERROR: {r.error}" if r.error else f"{len(r.productos)} encontrados, {len(r.filtrados)} cumplen filtros"
        print(f"  {r.proveedor:<22} {estado}  ({r.segundos:.1f} s)")
    print(f"\nListo: {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("consulta")
    ap.add_argument("--proveedores", help=f"separados por coma (por defecto todos: {','.join(PROVEEDORES)})")
    ap.add_argument("--min-precio", type=float)
    ap.add_argument("--max-precio", type=float)
    ap.add_argument("--sucursal", help="código (G1) o ciudad (Guayaquil)")
    ap.add_argument("--linea", help='línea o código de categoría, ej. "discos duros" o 4N030')
    ap.add_argument("--en-stock", action="store_true", help="solo productos con stock")
    ap.add_argument("--todas-palabras", action="store_true", help="el nombre debe contener todas las palabras de la consulta")
    ap.add_argument("--coincidencia", type=float, default=0.6,
                    help="fracción mínima de palabras de la consulta en el nombre (0 = sin filtro; por defecto 0.6)")
    ap.add_argument("--interactivo", action="store_true", help="pregunta la línea si los resultados mezclan varias, y el rango de precio si hay muchos")
    ap.add_argument("--max-paginas", type=int, default=5, help="TecnoMega: máximo de páginas a leer")
    ap.add_argument("--por-pagina", type=int, choices=[20, 50, 100], default=100, help="TecnoMega: resultados por página")
    args = ap.parse_args()
    sys.unraisablehook = lambda *_: None  # oculta el ruido de asyncio al cerrar en Windows
    asyncio.run(main(args))

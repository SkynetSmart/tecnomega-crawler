"""Informe Markdown único para la cotización en varios proveedores."""
from datetime import datetime

from app.core import branches as br
from app.core import filtros as fl
from app.core.modelo import Resultado


def _money(v: float) -> str:
    return f"${v:,.2f}"


def _rango(pmin, pmax) -> str:
    a = _money(pmin) if pmin is not None else "sin mínimo"
    b = _money(pmax) if pmax is not None else "sin máximo"
    return f"{a} – {b}"


def _unidades(q: int) -> str:
    return "Sin stock" if q <= 0 else "1 unidad" if q == 1 else f"{q} unidades"


def _estado(r: Resultado) -> str:
    if r.error:
        return f"❌ {r.error}"
    return f"{len(r.productos)} encontrados · {len(r.filtrados)} cumplen filtros"


def build_markdown(consulta: str, resultados: list[Resultado], f: fl.Filtros) -> str:
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
    L = [f'# Cotización: "{consulta}"',
         f"Consulta: {ahora} · Precios en USD **sin IVA** · Rango: {_rango(f.min_precio, f.max_precio)}"]
    extras = []
    if f.linea:
        extras.append(f"línea: {f.linea}")
    if f.sucursal:
        extras.append(f"sucursal: {f.sucursal}")
    if f.solo_stock:
        extras.append("solo con stock")
    if f.coincidencia >= 1:
        extras.append("todas las palabras")
    if extras:
        L.append("Filtros: " + " · ".join(extras))

    L += ["", "| Proveedor | Resultado | Tiempo |", "|---|---|---|"]
    L += [f"| {r.proveedor} | {_estado(r)} | {r.segundos:.1f} s |" for r in resultados]

    notas = []
    for r in resultados:
        notas += [f"{r.proveedor}: {a}" for a in r.avisos]
        if r.total_esperado is not None and r.total_esperado > len(r.productos):
            notas.append(f"{r.proveedor}: el sitio indica {r.total_esperado} productos, pero solo se pudieron leer {len(r.productos)}.")
        codigos = {c for p in r.filtrados for c in list(p["stock"]) + list(p.get("disponibilidad") or {})}
        if codigos and br.any_unverified(codigos, br.load(r.clave)):
            notas.append(f"{r.proveedor}: nombres de sucursales pendientes de confirmar; se muestra el código.")
    lns = fl.lineas([p for r in resultados for p in r.productos])
    if len(lns) > 1 and not f.linea:
        top = sorted(lns.items(), key=lambda kv: -kv[1])[:8]
        notas.append("Líneas en los resultados: " + " · ".join(f"{k} ({v})" for k, v in top) + ". Usa el filtro de línea para ver solo una.")
    for n in notas:
        L.append(f"\n> ⚠ {n}")
    L.append("")

    nombres = {r.clave: r.proveedor for r in resultados}
    productos = sorted((p for r in resultados for p in r.filtrados), key=lambda p: p["precio_sin_iva"])
    if not productos:
        L.append("_Sin resultados con los filtros indicados._")
        return "\n".join(L) + "\n"

    for i, p in enumerate(productos, 1):
        branches = br.load(p["proveedor"])
        L.append(f"## {i}. {p['nombre']}")
        L.append(f"- **Proveedor:** {nombres.get(p['proveedor'], p['proveedor'])}")
        L.append(f"- **Precio (sin IVA):** {_money(p['precio_sin_iva'])}")
        datos = [f"**SKU:** {p['sku']}"]
        if p.get("marca"):
            datos.append(f"**Marca:** {p['marca']}")
        if p.get("linea"):
            datos.append(f"**Línea:** {p['linea']}")
        L.append("- " + " · ".join(datos))
        L.append("- **Disponibilidad:**")
        for code in br.sort_codes(p["stock"], branches):
            L.append(f"  - {br.label(code, branches)}: {_unidades(p['stock'][code])}")
        disp = p.get("disponibilidad") or {}
        for code in br.sort_codes(disp, branches):
            L.append(f"  - {br.label(code, branches)}: {disp[code] or 'Sin stock'}")
        if not p["stock"] and not disp:
            d = p.get("disponible")
            L.append("  - " + ("Disponible" if d else "Sin stock" if d is False else "Sin datos de stock"))
        if p.get("enlace"):
            L.append(f"- **Enlace:** {p['enlace']}")
        L.append("")
    return "\n".join(L)

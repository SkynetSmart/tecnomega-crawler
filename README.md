# Cotizador multi-proveedor

Busca un producto en todos los proveedores **en paralelo** y genera una sola lista ordenada por precio sin IVA
(proveedor, nombre, marca, SKU, stock por sucursal/bodega, enlace).

Proveedores listos:
- **TecnoMega**: sesión de proveedor vía Edge (pendiente: login autónomo con PIN por Outlook/Graph).
- **Cartimex**, **XPC**, **Sisegusa**, **Siglo21**: login automático por HTTP/API con las credenciales del `.env`; cookies en `.session/cookies/`.
- **Comercial Benavides**: público, HTTP directo.

Pendiente: **Intcomex** (portal myservices.intcomex.com con protección anti-bots Radware; opciones: API oficial o navegador automatizado). ZC Mayoristas: sin credenciales, no se incluye.

Diagnóstico de un proveedor con login: `python scripts\05_probe_login.py <cartimex|xpc|sisegusa> "consulta"`.

## Instalación (una vez)
`setup_windows.bat`, luego `.venv\\Scripts\\activate`. Copiar `.env.example` a `.env` y completar credenciales.
Primera vez con TecnoMega: `python scripts\\02_test_edge.py` e iniciar sesión de proveedor a mano en esa ventana.

## Consultas

    python run.py "SSD M.2 1TB"                                   # todos los proveedores
    python run.py "SSD M.2 1TB" --proveedores benavides            # solo algunos
    python run.py "SSD M.2 1TB" --max-precio 150 --en-stock
    python run.py "SSD M.2 1TB" --sucursal "Guayaquil Norte"
    python run.py "SSD M.2 1TB" --linea "discos duros" --todas-palabras
    python run.py "SSD M.2 1TB" --interactivo

Relevancia: por defecto el producto debe contener al menos el 60 % de las palabras de la consulta
(`--coincidencia 0` lo desactiva, `--todas-palabras` exige todas).

## Estructura
- `app/core/`: común a todos (formato de producto, filtros, búsqueda en paralelo, informe, Edge/HTTP).
- `app/sites/<proveedor>/`: lo propio de cada sitio (cómo buscar, leer datos, iniciar sesión).
- `app/sites/registro.py`: lista de proveedores activos.
- `app/schemas/<proveedor>_branches.json`: nombres de sucursales/bodegas.

Añadir un proveedor = crear su carpeta con una clase que herede de `app.sites.base.Proveedor`
(`buscar()` y opcionalmente `completar()`), y registrarla en `registro.py`.

## Pruebas offline (sin Edge ni internet)
`python -m tests.test_tecnomega` y `python -m tests.test_proveedores`

IMPORTANTE: ejecutar siempre desde la carpeta que contiene `.venv`, `.env` y `.session`.

"""Lista de proveedores disponibles. Para añadir uno: crear su carpeta en app/sites/ y registrarlo aquí."""
from app.sites.cartimex.proveedor import Cartimex
from app.sites.comercialbenavides.proveedor import Benavides
from app.sites.intcomex.proveedor import Intcomex
from app.sites.siglo21.proveedor import Siglo21
from app.sites.sisegusa.proveedor import Sisegusa
from app.sites.tecnomegastore.extractor import TecnoMega
from app.sites.xpc.proveedor import XPC

PROVEEDORES = {c.clave: c for c in (TecnoMega, Cartimex, XPC, Siglo21, Sisegusa, Intcomex, Benavides)}

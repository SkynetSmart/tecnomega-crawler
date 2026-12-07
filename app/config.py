"""Configuración central: todo se lee del archivo .env"""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


CRAWL4AI_API_KEY = os.getenv("CRAWL4AI_API_KEY", "").strip()
CRAWL4AI_API_URL = os.getenv("CRAWL4AI_API_URL", "https://api.crawl4ai.com").rstrip("/")

IVA = float(os.getenv("IVA", "0.15"))

TECNOMEGA_BASE_URL = os.getenv("TECNOMEGA_BASE_URL", "https://tecnomegastore.ec").rstrip("/")

# Lectura del PIN de TecnoMega desde Outlook (Microsoft Graph). Ver app/core/outlook_graph.py
GRAPH_CLIENT_ID = os.getenv("GRAPH_CLIENT_ID", "").strip()
TECNOMEGA_PIN_SENDER = os.getenv("TECNOMEGA_PIN_SENDER", "").strip().lower()
TECNOMEGA_PIN_REGEX = os.getenv("TECNOMEGA_PIN_REGEX", r"(?:c[oó]digo|clave|pin|verificaci[oó]n)\D{0,30}(\d{3,8})")
BENAVIDES_BASE_URL = os.getenv("BENAVIDES_BASE_URL", "https://comercialbenavides.net").rstrip("/")
SISEGUSA_PRECIO_INCLUYE_IVA = os.getenv("SISEGUSA_PRECIO_INCLUYE_IVA", "false").strip().lower() in ("1", "true", "si", "sí")
INTCOMEX_PRECIO_INCLUYE_IVA = os.getenv("INTCOMEX_PRECIO_INCLUYE_IVA", "false").strip().lower() in ("1", "true", "si", "sí")
BENAVIDES_PRECIO_INCLUYE_IVA = os.getenv("BENAVIDES_PRECIO_INCLUYE_IVA", "true").strip().lower() in ("1", "true", "si", "sí")

BROWSER_MODE = os.getenv("BROWSER_MODE", "dedicado").strip().lower()
EDGE_DEBUG_PORT = int(os.getenv("EDGE_DEBUG_PORT", "9222"))

# Perfil dedicado (el que usará el programa en producción)
EDGE_DEDICATED_PROFILE = _path(os.getenv("EDGE_PROFILE_DIR", ".session/edge-profile"))
# Perfil real de Edge en Windows (solo para la prueba "real")
EDGE_REAL_USER_DATA = Path(os.getenv("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "User Data"

OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


def credenciales(clave: str) -> tuple[str, str]:
    """Usuario y contraseña de un proveedor desde .env: <CLAVE>_USUARIO y <CLAVE>_CLAVE (ej. SIGLO21_USUARIO)."""
    k = clave.upper()
    return os.getenv(f"{k}_USUARIO", "").strip(), os.getenv(f"{k}_CLAVE", "").strip()


def dato(clave: str, campo: str) -> str:
    """Otro dato de un proveedor en .env, p. ej. dato("cartimex", "cedula") -> CARTIMEX_CEDULA."""
    return os.getenv(f"{clave.upper()}_{campo.upper()}", "").strip()


def api_key_ok() -> bool:
    return bool(CRAWL4AI_API_KEY) and "PEGA_AQUI" not in CRAWL4AI_API_KEY

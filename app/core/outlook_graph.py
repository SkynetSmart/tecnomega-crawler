"""Lee el PIN de acceso de TecnoMega desde un buzón Outlook, usando Microsoft Graph.

Cuenta personal @outlook.com -> autorización 'device code' UNA sola vez
(scripts/06_setup_outlook.py): abres una URL, escribes un código y aceptas. Se guarda un
refresh token en .session/outlook_token.json y desde ahí el acceso se renueva solo.

NO se guarda la contraseña del correo. En Azure (una vez) se registra una app pública con
el permiso delegado Mail.Read; su Id va en .env como GRAPH_CLIENT_ID.
"""
import json
import re
import time
from datetime import datetime, timezone

import httpx

from app import config

AUTHORITY = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
SCOPE = "openid offline_access Mail.Read"
GRAPH = "https://graph.microsoft.com/v1.0"
TOKEN_PATH = config.ROOT / ".session" / "outlook_token.json"


class OutlookError(Exception):
    pass


def _guardar_refresh(refresh: str) -> None:
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(json.dumps({"refresh": refresh}), encoding="utf-8")


def _leer_refresh() -> str | None:
    try:
        return json.loads(TOKEN_PATH.read_text(encoding="utf-8"))["refresh"]
    except (OSError, ValueError, KeyError):
        return None


def autorizar_device_code(mostrar=print) -> None:
    """Flujo interactivo que se corre UNA vez para autorizar el buzón (no pide contraseña aquí)."""
    if not config.GRAPH_CLIENT_ID:
        raise OutlookError("Falta GRAPH_CLIENT_ID en .env (Id de la app registrada en Azure).")
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{AUTHORITY}/devicecode", data={"client_id": config.GRAPH_CLIENT_ID, "scope": SCOPE})
        if r.status_code != 200:
            raise OutlookError(r.json().get("error_description", "no se pudo iniciar la autorización"))
        d = r.json()
        mostrar("\n" + d["message"] + "\n")  # URL + código para que el usuario autorice
        intervalo = int(d.get("interval", 5))
        fin = time.time() + int(d.get("expires_in", 900))
        while time.time() < fin:
            time.sleep(intervalo)
            t = c.post(f"{AUTHORITY}/token", data={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": config.GRAPH_CLIENT_ID, "device_code": d["device_code"]})
            j = t.json()
            if t.status_code == 200:
                _guardar_refresh(j["refresh_token"])
                mostrar("Autorización guardada. No se volverá a pedir mientras siga vigente.")
                return
            err = j.get("error")
            if err == "authorization_pending":
                continue
            if err == "slow_down":
                intervalo += 5
                continue
            raise OutlookError(j.get("error_description", err or "error"))
        raise OutlookError("Expiró el tiempo para autorizar; vuelve a intentarlo.")


def _access_token() -> str:
    refresh = _leer_refresh()
    if not refresh:
        raise OutlookError("Buzón no autorizado. Corre una vez: python scripts\\06_setup_outlook.py")
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{AUTHORITY}/token", data={
            "grant_type": "refresh_token", "client_id": config.GRAPH_CLIENT_ID,
            "refresh_token": refresh, "scope": SCOPE})
        if r.status_code != 200:
            raise OutlookError("La autorización del buzón expiró o fue revocada; vuelve a correr scripts\\06_setup_outlook.py")
        j = r.json()
        if j.get("refresh_token"):
            _guardar_refresh(j["refresh_token"])
        return j["access_token"]


def _edad_segundos(iso: str | None, ahora: datetime) -> float | None:
    if not iso:
        return None
    try:
        return (ahora - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        return None


def elegir_pin(mensajes: list[dict], sender: str, regex: str, max_antiguedad_seg: int,
               ahora: datetime | None = None) -> str | None:
    """Del listado (ordenado del más nuevo al más viejo) toma el código del remitente esperado.
    Separado de la red para poder probarlo sin conexión."""
    ahora = ahora or datetime.now(timezone.utc)
    for m in mensajes:
        direccion = (m.get("from") or {}).get("emailAddress", {}).get("address", "").lower()
        if sender and sender not in direccion:
            continue
        edad = _edad_segundos(m.get("receivedDateTime"), ahora)
        if edad is not None and edad > max_antiguedad_seg:
            break  # están ordenados: lo que sigue es aún más viejo
        mm = re.search(regex, f"{m.get('subject', '')} {m.get('bodyPreview', '')}", re.IGNORECASE)
        if mm:
            return mm.group(1)
    return None


def leer_pin(max_antiguedad_seg: int = 600) -> str | None:
    """Devuelve el código más reciente que llegó del remitente de TecnoMega, o None si no hay."""
    token = _access_token()
    with httpx.Client(timeout=30, headers={"Authorization": f"Bearer {token}"}) as c:
        r = c.get(f"{GRAPH}/me/messages", params={
            "$top": 10, "$orderby": "receivedDateTime desc",
            "$select": "subject,bodyPreview,from,receivedDateTime"})
        r.raise_for_status()
        mensajes = r.json().get("value", [])
    return elegir_pin(mensajes, config.TECNOMEGA_PIN_SENDER, config.TECNOMEGA_PIN_REGEX, max_antiguedad_seg)

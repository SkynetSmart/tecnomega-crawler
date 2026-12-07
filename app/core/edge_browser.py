"""Lanza Microsoft Edge con puerto de depuración para que Crawl4AI se conecte a él.

Por qué así: el modo 'managed' de Crawl4AI abre el Chromium de Playwright, no Edge.
Lanzando Edge nosotros y conectando por CDP (cdp_url) usamos Edge de verdad.
"""
import os
import subprocess
import time
import urllib.request
from pathlib import Path

EDGE_CANDIDATES = [
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
]


def find_edge() -> Path:
    for p in EDGE_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("No se encontró msedge.exe. Revisa que Edge esté instalado.")


def cdp_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5):
            return True
    except Exception:
        return False


def launch_edge(user_data_dir: Path, port: int, url: str = "about:blank") -> None:
    """Abre Edge visible con el perfil indicado. Si ya hay uno escuchando en el puerto, lo reutiliza."""
    if cdp_alive(port):
        return
    user_data_dir.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [
            str(find_edge()),
            f"--remote-debugging-port={port}",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(40):  # hasta ~20 s
        if cdp_alive(port):
            return
        time.sleep(0.5)
    raise RuntimeError(
        "Edge no abrió el puerto de depuración. Si usas BROWSER_MODE=real, cierra Edge por completo "
        "(también en la bandeja del sistema) y reintenta; si persiste, usa BROWSER_MODE=dedicado."
    )

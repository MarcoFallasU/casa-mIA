"""Lee el archivo .env del proyecto (claves y direcciones que no van al repositorio).

Formato: una línea por variable, CLAVE=valor. Las líneas que empiezan con # se ignoran.
Si una variable ya existe en el sistema, se respeta y no se pisa.
"""
import os
from pathlib import Path


def cargar_env(ruta: Path) -> None:
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, valor = linea.split("=", 1)
        nombre, valor = nombre.strip(), valor.strip().strip('"').strip("'")
        if nombre and nombre not in os.environ:
            os.environ[nombre] = valor


def ajustes_de_la_api(api_url_del_config: str) -> tuple[str, str | None]:
    """A dónde mandar los eventos y con qué clave.

    CASA_API_URL (del .env) manda sobre el api_url del config. Así el config,
    que sí se sube al repositorio, no lleva la dirección de la nube ni la clave.
    """
    url = os.environ.get("CASA_API_URL", "").strip() or api_url_del_config
    clave = os.environ.get("CASA_CLAVE_MOTOR", "").strip() or None
    return url.rstrip("/"), clave

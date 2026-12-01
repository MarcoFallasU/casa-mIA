"""Manda eventos a la API. Si la API no responde, avisa y sigue (no se cae)."""
from datetime import datetime

import requests


def enviar_evento(api_url: str, tipo: str, cantidad: int = 1, origen: str = "camara") -> bool:
    cuerpo = {
        "tipo": tipo,
        "cantidad": cantidad,
        "origen": origen,
        "hora": datetime.now().astimezone().isoformat(),
    }
    try:
        r = requests.post(f"{api_url}/eventos", json=cuerpo, timeout=3)
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        print(f"[aviso] No se pudo mandar el evento a la API: {e}")
        return False

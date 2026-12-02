"""Claves de acceso.

Hay dos claves, y las dos se configuran con variables de entorno:

- CASA_CLAVE_MOTOR: solo el motor puede mandar entradas, salidas, fotos y su
  señal de vida. La manda en el encabezado "X-Clave-Motor".
- CASA_CLAVE_FAMILIA (con CASA_USUARIO, por defecto "familia"): la contraseña
  para ver la página, el número, el historial y las fotos. El navegador la pide
  con su ventanita de usuario y contraseña, y la recuerda.

Si una clave no está configurada, esa parte queda abierta (así funciona en tu
computadora sin pedir nada). En la nube se exigen las dos: con
CASA_EXIGIR_CLAVES=1 la API no arranca si falta alguna.

Rutas sin clave: /vivo (para que Render sepa que la API está encendida).
"""
import base64
import binascii
import os
import re
import secrets

from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

RUTAS_PUBLICAS = {"/vivo"}


def clave_motor() -> str:
    return os.environ.get("CASA_CLAVE_MOTOR", "")


def clave_familia() -> str:
    return os.environ.get("CASA_CLAVE_FAMILIA", "")


def usuario_familia() -> str:
    return os.environ.get("CASA_USUARIO", "familia")


def revisar_configuracion() -> None:
    """En la nube no se puede arrancar sin claves: quedaría todo abierto en internet."""
    if os.environ.get("CASA_EXIGIR_CLAVES") == "1":
        faltan = [n for n, v in (("CASA_CLAVE_MOTOR", clave_motor()), ("CASA_CLAVE_FAMILIA", clave_familia())) if not v]
        if faltan:
            raise RuntimeError(f"Faltan claves obligatorias: {', '.join(faltan)}")


def es_ruta_del_motor(metodo: str, ruta: str) -> bool:
    if metodo == "POST" and ruta in ("/eventos", "/latido"):
        return True
    return metodo == "PUT" and re.fullmatch(r"/eventos/\d+/captura", ruta) is not None


def _iguales(a: str, b: str) -> bool:
    # Compara sin revelar, por el tiempo que tarda, cuántas letras coinciden
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def contrasena_correcta(encabezado: str, usuario: str, clave: str) -> bool:
    """Revisa el encabezado "Authorization: Basic ..." que manda el navegador."""
    tipo, _, valor = encabezado.partition(" ")
    if tipo.lower() != "basic" or not valor:
        return False
    try:
        texto = base64.b64decode(valor, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return False
    u, separador, c = texto.partition(":")
    if not separador:
        return False
    return _iguales(u, usuario) & _iguales(c, clave)


async def proteger(request: Request, call_next):
    ruta, metodo = request.url.path, request.method

    if ruta in RUTAS_PUBLICAS:
        return await call_next(request)

    if es_ruta_del_motor(metodo, ruta):
        clave = clave_motor()
        if clave and not _iguales(request.headers.get("x-clave-motor", ""), clave):
            return JSONResponse({"detail": "Falta la clave del motor o es incorrecta"}, status_code=401)
        return await call_next(request)

    clave = clave_familia()
    if clave and not contrasena_correcta(request.headers.get("authorization", ""), usuario_familia(), clave):
        return PlainTextResponse(
            "Necesitas la contraseña de casa-mIA.",
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="casa-mIA", charset="UTF-8"'},
        )
    return await call_next(request)

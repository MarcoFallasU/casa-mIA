# casa-mIA

Sistema casero que sabe si hay alguien en la casa y cuántas personas hay.
Una laptop vieja hace de servidor, una cámara mira la entrada y una IA cuenta quién entra y quién sale.
La familia consulta el estado desde una app.

El alcance completo está en [docs/scope.md](docs/scope.md).

## Las tres partes

| Parte | Carpeta | Qué hace |
|---|---|---|
| Motor | `motor/` | Mira el video, detecta y sigue personas, y cuenta cuándo cruzan la línea de la puerta. Manda cada entrada o salida a la API. |
| API | `api/` | Guarda el conteo y el historial. Responde consultas. No sabe nada de video. |
| Frontend | `frontend/` | Página web para la familia: solo muestra cuántas personas hay en la casa. No muestra la cámara. Solo habla con la API. |

## Orden de trabajo
1. Modelo de IA (contar entradas y salidas, medido con videos reales)
2. Plan de contingencia (luz, internet, reinicios, fallas)
3. Servidor y app para la familia
4. Despliegue en la laptop

Nada de la app se construye hasta que el modelo cumpla las metas de precisión.

## Otras carpetas
- `datos/`: `etiquetas.csv` con lo que realmente pasó en cada video
- `videos_locales/`: videos de la cámara. Nunca se suben al repositorio
- `docs/`: documentos del proyecto

## La cámara en vivo (go2rtc)

La cámara Nexxt no da video directo en la red de la casa, así que se usa go2rtc como intermediario (ver `docs/scope.md`).
El programa y su configuración viven en `go2rtc/`, que **no se sube al repositorio** porque guarda la cuenta de Tuya.

```powershell
cd go2rtc
.\go2rtc_windows_amd64.exe
```
La página de control queda en http://localhost:1984. La cámara se publica como `rtsp://localhost:8554/puerta`.
En Windows el botón "Save & Restart" no reinicia el programa: después de cambiar la configuración hay que cerrarlo (`Ctrl + C`) y abrirlo otra vez.
Tiene que estar corriendo antes de abrir el motor.

## Cómo correr cada parte

Cada parte tiene su propio entorno de Python en una carpeta `.venv` (se crea una vez y no se sube al repositorio).

### API
```powershell
cd api
.venv\Scripts\python -m pip install -r requirements-dev.txt   # una vez, o cuando cambien las dependencias
.venv\Scripts\python -m uvicorn main:app --reload
```
Queda en http://localhost:8000. La documentación interactiva sale en http://localhost:8000/docs.
Pruebas: `.venv\Scripts\python -m pytest`. Para correrlas también contra Postgres, pon en `CASA_PRUEBAS_POSTGRES` la dirección de una base **de prueba** (se vacía en cada prueba).

En tu computadora la API usa SQLite y no pide claves. En la nube usa Postgres y pide claves: ver "Subir a Render" más abajo.

Qué hace: guarda el conteo en `api/casa.db` (un archivo, no se sube al repositorio), responde `GET /estado` y `GET /eventos`, recibe las entradas y salidas del motor y permite corregir el número a mano. Si el motor deja de mandar su señal de vida (`POST /latido`) por más de 60 segundos, la API guarda un corte en el historial y marca el estado como incierto hasta que alguien corrija el número. Ese tiempo se puede cambiar con la variable `CASA_LATIDO_MAX_S`.

Para que el motor mande sus eventos a la API, abre las dos al mismo tiempo (la API primero) y corre el motor sin `--sin-api`.

Con cada entrada o salida el motor manda también una foto de ese momento, con un recuadro en la persona. Se ve en `http://localhost:8000/eventos/{id}/captura` (el `id` sale en `/eventos`). Se guardan dentro de `api/casa.db`, nunca se suben al repositorio y se borran solas a los 30 días. Para apagarlas, pon `enviar_capturas: false` en `motor/config.yaml`. Ojo: por ahora cualquiera en tu Wi-Fi que conozca la dirección puede verlas.

### Página web
La misma API sirve la página: con la API corriendo, abre http://localhost:8000. Muestra cuántas personas hay en la casa y un aviso si el conteo es dudoso. No muestra la cámara a propósito: así quien abra la página no ve el video de la casa. go2rtc solo lo necesita el motor, no la página.
Se actualiza sola cada 2 segundos. El código está en `frontend/index.html`, un solo archivo.

Para verla desde el celular, en la misma red Wi-Fi, abre la API para toda la red y entra con la dirección de la laptop (por ejemplo `http://192.168.0.15:8000`):
```powershell
.venv\Scripts\python -m uvicorn main:app --host 0.0.0.0
```
Windows puede pedir permiso en el Firewall. Ojo: en tu computadora la API no pide contraseña, así que cualquiera en tu Wi-Fi puede ver el número, las fotos y corregirlo. Para pedir contraseña también aquí, define `CASA_CLAVE_FAMILIA` antes de abrir la API.

### Motor
Primero pon un video en `videos_locales/` y ajusta `fuente` y la `linea` en `motor/config.yaml`.
```powershell
cd motor
.venv\Scripts\python motor.py --sin-api            # solo imprime las entradas y salidas
.venv\Scripts\python motor.py                      # además las manda a la API
.venv\Scripts\python motor.py --ver --sin-api      # abre una ventana para ver lo que ve el motor
.venv\Scripts\python motor.py --ver --sin-api --fuente 0   # lo mismo, con la webcam de la PC
.venv\Scripts\python motor.py --ver --sin-api --fuente ruta\al\video.mp4
```
En la ventana se ven las zonas de la puerta (rosa, amarilla y verde, dibujadas a mano y guardadas en `zonas:` de `motor/config.yaml`) y cada persona detectada con su número. Se cuenta así: quien toca primero la rosa, luego la verde y deja de tocar la rosa es una entrada; al revés, una salida (la regla completa está en `docs/scope.md`, sección 1.3). La consola avisa cuando alguien queda "en proceso" y cuando se cuenta un evento. El modo anterior, con una línea que se cruza, sigue en el config comentado. Con `q` o `Esc` se cierra y con la barra espaciadora se pausa.
Pruebas: `.venv\Scripts\python -m pytest`

El motor lee el archivo `.env` de la raíz del proyecto (copia `.env.example`). Si ahí están `CASA_API_URL` y `CASA_CLAVE_MOTOR`, manda todo a esa API (por ejemplo, la de Render) en vez de a la de `config.yaml`. Al arrancar imprime a qué API está mandando.

## Subir a Render

Se suben **solo la API y la página**. El motor y go2rtc siguen en la casa y le mandan a la API, por internet, cada entrada o salida con su foto. El video nunca sale de la casa.

```
Cámara → go2rtc → Motor   (en la casa)
                    │  entradas, salidas, fotos y señal de vida, con la clave del motor
                    ▼
        API + página en Render  ──►  base de datos en Neon
                    ▲
                    └── tu familia, desde cualquier lugar, con usuario y contraseña
```

**Por qué Neon y no la base de Render:** la base gratuita de Render se borra a los 30 días. La de Neon es gratuita y no se vence.

### Paso a paso (una sola vez)

1. **Sube el proyecto a GitHub** (`git push`). Recomendado: repositorio privado.
2. **Crea la base en Neon** (https://neon.com, cuenta gratuita). Crea un proyecto en una región de Estados Unidos y copia la dirección de conexión ("Connection string"). Empieza con `postgresql://`.
3. **Crea el servicio en Render** (https://render.com, cuenta gratuita): *New* → *Blueprint* → elige tu repositorio. Render lee `render.yaml` y te pide dos datos:
   - `DATABASE_URL`: la dirección de Neon del paso 2.
   - `CASA_CLAVE_FAMILIA`: la contraseña que usará tu familia (el usuario es `familia`).
4. Espera a que diga **Live**. Render te da una dirección como `https://casa-mia.onrender.com` (si el nombre está ocupado, será otra).
5. **Conecta el motor:** en Render, entra al servicio → *Environment* y copia el valor de `CASA_CLAVE_MOTOR` (Render lo inventó). En tu computadora crea el archivo `.env` (copia de `.env.example`) con:
   ```
   CASA_API_URL=https://casa-mia.onrender.com
   CASA_CLAVE_MOTOR=el valor que copiaste
   ```
6. **Reinicia el motor.** Debe decir `API: https://... (con clave del motor)`.
7. **Abre la dirección de Render** en el navegador. Pide usuario (`familia`) y contraseña. Pon el número inicial de personas en `/docs` → `POST /estado/corregir` (la API de la nube empieza en 0 y sin el historial de tu computadora).
8. **Comparte con tu familia** la dirección, el usuario y la contraseña.

### Qué tener en cuenta
- **Render gratis se duerme** si pasa 15 minutos sin recibir nada, y tarda cerca de un minuto en despertar. Mientras el motor esté corriendo no se duerme, porque manda su señal cada 10 segundos. El plan gratuito da unas 750 horas al mes: alcanza para tener este único servicio encendido todo el mes.
- **Neon gratis** da 1 GB y un límite de horas de uso al mes. Por eso la señal de vida del motor se lleva en la memoria de la API y no se escribe en la base cada 10 segundos.
- **Las fotos de la familia quedan guardadas en Neon**, un servicio de terceros, durante 30 días. Si no quieres eso, pon `enviar_capturas: false` en `motor/config.yaml`.
- **Claves:** la API no arranca en Render si falta alguna (`CASA_EXIGIR_CLAVES=1`). Nunca pongas las claves en `config.yaml` ni en el repositorio: van en Render y en tu `.env`.
- Si cambias el código y haces `git push`, Render vuelve a desplegar solo.

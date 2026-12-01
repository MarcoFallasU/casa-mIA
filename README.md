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
| Frontend | `frontend/` | App para la familia. Solo habla con la API. (Todavía sin empezar.) |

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
.venv\Scripts\python -m uvicorn main:app --reload
```
Queda en http://localhost:8000. La documentación interactiva sale en http://localhost:8000/docs.
Pruebas: `.venv\Scripts\python -m pytest`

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
En la ventana: la línea amarilla es la puerta, la franja es la zona de umbral, verde es una persona del lado de adentro, rojo del lado de afuera y gris dentro del umbral. Con `q` o `Esc` se cierra y con la barra espaciadora se pausa.
Pruebas: `.venv\Scripts\python -m pytest`

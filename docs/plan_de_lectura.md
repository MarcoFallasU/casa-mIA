# Plan para entender el código de casa-mIA

Este plan es para entender **cómo funciona el código por dentro**: qué hace cada función, qué guarda cada variable y cómo pasa un dato de una función a la siguiente.
Sigue el recorrido de **un solo evento**: desde que el motor recibe una imagen de la cámara hasta que la página muestra el número nuevo.

Cada etapa dice:
- **Abre:** el archivo y las líneas.
- **Cómo funciona:** qué hace el código, paso por paso.
- **Conceptos de programación:** lo que conviene entender de Python, SQL o JavaScript para leer esas líneas.
- **Ejercicio:** algo que puedes hacer a mano o en la consola para comprobar que lo entendiste.
- **Preguntas que puedes hacerme.**

Pregúntame en el chat por etapa y punto, por ejemplo: *"Etapa 4, punto 3: ¿por qué se borra `_por_confirmar`?"*.

Los números de línea son los de hoy (2 de diciembre de 2026). Si el código cambia, pueden moverse unas líneas: busca el nombre de la función.

## Avance

- [ ] Etapa 0 — El mapa del código: qué archivo usa a cuál (10 min)
- [ ] Etapa 1 — `motor.py`: el arranque (20 min)
- [ ] Etapa 2 — `motor.py`: el ciclo que procesa cada imagen (30 min)
- [ ] Etapa 3 — `zonas.py`: ¿en qué zona están los pies? (15 min)
- [ ] Etapa 4 — `conteo.py`: la regla de conteo como código (40 min)
- [ ] Etapa 5 — `captura.py`: la foto del evento (10 min)
- [ ] Etapa 6 — `cliente_api.py`: la fila, el hilo y los reintentos (40 min)
- [ ] Etapa 7 — `db.py`: las tablas y la conexión (20 min)
- [ ] Etapa 8 — `main.py`: cómo la API recibe un evento y responde (40 min)
- [ ] Etapa 9 — `main.py`: las fotos (20 min)
- [ ] Etapa 10 — `latido.py` y el vigilante: cortes y señal de vida (30 min)
- [ ] Etapa 11 — `index.html`: el JavaScript de la página (15 min)
- [ ] Etapa 12 — Las pruebas: cómo se prueba sin cámara ni API (30 min)
- [ ] Etapa 13 — `visor.py` y `cruce.py` (opcional, 20 min)

---

## Etapa 0 — El mapa del código

**Abre:** las primeras líneas (los `import`) de [motor/motor.py](../motor/motor.py#L14) (líneas 14-24) y de [api/main.py](../api/main.py#L6) (líneas 6-19).

**Cómo funciona:** el proyecto son dos programas que no comparten código. Solo se hablan por la red, con mensajes JSON.

```
MOTOR (motor/)                                   API (api/)                PÁGINA (frontend/)
motor.py ─┬─ zonas.py      (¿en qué zona?)       main.py ─┬─ db.py          index.html
          ├─ conteo.py     (¿entró o salió?)              └─ latido.py
          ├─ captura.py    (la foto)
          ├─ cliente_api.py (hablar con la API) ──HTTP──►  main.py  ◄──HTTP── index.html
          ├─ visor.py      (ventana, opcional)
          └─ cruce.py      (método viejo, apagado)
```

El recorrido de un evento, función por función (es el hilo de todo este plan):

```
modelo.track()                     motor.py:89    YOLO + ByteTrack dan las cajas y los números de cada persona
  └► pies = centro de abajo        motor.py:138
      └► zonas_que_toca()          zonas.py:32    → {"verde"}
          └► conteo.actualizar()   conteo.py:47   → "entrada"
              └► hacer_captura()   captura.py:13  → bytes de un JPEG
                  └► enviador.enviar()  cliente_api.py:41  → a la fila
                      └► (otro hilo) procesar()  cliente_api.py:62  → POST /eventos
                          └► registrar_evento()  main.py:83  → suma 1 en la tabla estado
                              └► (la página) actualizar()  index.html:77  → GET /estado → muestra el número
```

**Ejercicio:** sin leer más, abre cada archivo de la lista y lee solo el texto de arriba (entre `"""`). Ahí cada archivo dice para qué sirve.

**Preguntas que puedes hacerme:** ¿Qué es un `import` y cómo encuentra Python `zonas.py`? ¿Por qué el motor y la API no comparten código?

---

## Etapa 1 — `motor.py`: el arranque

**Abre:** [motor/motor.py](../motor/motor.py#L27), líneas 27 a 97, y [motor/config.yaml](../motor/config.yaml) completo.

**Cómo funciona:**
1. **Leer las opciones** (líneas 57-62). `argparse` convierte lo que escribes en la consola (`--ver --sin-api`) en variables: `args.ver`, `args.sin_api`. Fíjate que `--sin-api` se lee como `args.sin_api`: el guion pasa a guion bajo.
2. **Leer el config** (líneas 27-29 y 64-65). `yaml.safe_load` convierte el archivo `config.yaml` en un diccionario de Python. Desde ahí, `cfg["confianza"]` vale `0.5` y `cfg["zonas"]` es otro diccionario con listas de puntos.
3. **Decidir de dónde sale el video** (`resolver_fuente`, líneas 32-42). Va descartando casos en orden:
   - Un número (`0`) es una webcam.
   - Un texto con `://` es una dirección en vivo (`rtsp://...`).
   - Lo demás es un archivo. Si la ruta no es completa, se busca desde la carpeta del config.
4. **`fps_del_archivo`** (líneas 45-53): abre el video solo para preguntar cuántas imágenes por segundo tiene. En vivo devuelve `None`. Esto importa en la Etapa 2.
5. **Cargar el modelo** (líneas 70-72). El `import` de `ultralytics` está dentro de la función y no arriba del archivo: tarda varios segundos, y así las pruebas, que importan `motor.py` pero no usan YOLO, no tienen que esperar.
6. **Variables que empiezan vacías** (líneas 73-80): `detector`, `zonas`, `conteo`, `visor`, `latidos` y `enviador` empiezan en `None`. Las zonas no se pueden crear todavía porque no se sabe el tamaño de la imagen.
7. **Encender lo que habla con la API** (líneas 82-86), solo si no pusiste `--sin-api`. Cada uno arranca su propio hilo (Etapa 6).
8. **`modelo.track(...)`** (líneas 89-97). No procesa el video todavía: por `stream=True` devuelve un **generador**, que entrega los resultados de una imagen a la vez, a medida que el `for` de la línea 100 se los pide.

**Conceptos de programación:** diccionario (`cfg["fuente"]`), `None`, `isinstance`, `Path` de `pathlib`, import dentro de una función, generador.

**Ejercicio:** abre una consola de Python en `motor/` (`.venv\Scripts\python`) y prueba:
```python
from motor import resolver_fuente
from pathlib import Path
resolver_fuente("0", Path("."))
resolver_fuente("rtsp://localhost:8554/puerta", Path("."))
resolver_fuente("../videos_locales/x.mp4", Path(".").resolve())
```
Antes de dar Enter, adivina qué va a devolver cada uno.

**Preguntas que puedes hacerme:** ¿Qué es un generador y en qué se diferencia de una lista? ¿Qué hace `if __name__ == "__main__":` (línea 174)? ¿Por qué `cfg.get("enviar_capturas", True)` y no `cfg["enviar_capturas"]`?

---

## Etapa 2 — `motor.py`: el ciclo que procesa cada imagen

**Abre:** [motor/motor.py](../motor/motor.py#L99), líneas 99 a 171.

**Cómo funciona:** todo lo de adentro del `for` (línea 100) se repite una vez por cada imagen del video.

1. **Solo la primera vez** (líneas 101-124). La bandera `iniciado` hace que este bloque corra una sola vez. Con la primera imagen ya se sabe el tamaño (`r.orig_shape`, línea 102), así que se crean las zonas en píxeles y el contador. También revisa que el config tenga sentido: con `raise SystemExit(...)` el programa se cierra con un mensaje si hay línea y zonas a la vez, o si no hay ninguna.
2. **Avisar que llegó una imagen** (líneas 126-127): `latidos.cuadro_procesado()` anota la hora. Así el latido sabe que hay video (Etapa 6).
3. **El reloj** (líneas 129-131). `ahora` es el momento en segundos, y se calcula distinto según la fuente:
   - En un archivo: número de imagen ÷ imágenes por segundo. Así, si el video se procesa más rápido o más lento que en la vida real, los 3 segundos de espera del conteo siguen siendo 3 segundos *del video*.
   - En vivo: `time.monotonic()`, un reloj que solo avanza (no salta si cambias la hora de Windows).
4. **Sacar cada persona** (líneas 133-138). `r.boxes.xyxy` son las cajas `[x1, y1, x2, y2]` y `r.boxes.id` los números de seguimiento. `zip` los recorre en pareja. Si en esta imagen no hay nadie con número, `r.boxes.id` es `None` y se salta todo.
5. **Los pies** (línea 138): `x` es el centro de la caja y `y` es el borde de abajo (`y2`). En imágenes, `y` crece hacia abajo.
6. **Preguntar si hubo evento** (líneas 140-147). Solo una de las dos ramas corre: la de la línea (`detector`) o la de zonas (`conteo`). En la de zonas se pregunta `en_proceso` antes y después de actualizar, solo para imprimir el aviso "[en proceso]" la primera vez.
7. **Si hubo evento** (líneas 149-161): `continue` salta a la siguiente persona si no hubo evento. Si hubo, imprime, avisa a la ventana, saca la foto y la deja en la fila. Si la foto falla, el `try/except` (líneas 157-160) hace que el evento se mande igual, sin foto.
8. **Salir ordenado** (líneas 165-171). El `finally` corre siempre: al terminar el video, al cerrar la ventana o si hay un error. Ahí se termina de mandar lo que quedó en la fila.

**Conceptos de programación:** `for ... in enumerate(...)`, bandera booleana, `zip`, desempaquetar (`x1, y1, x2, y2 = caja`), `continue`, `try / except / finally`, f-strings (`f"segundo {n:.1f}"`).

**Ejercicio:** corre `.venv\Scripts\python motor.py --ver --sin-api` con un video. Cada línea que se imprime en la consola sale de una línea concreta de este bloque: encuentra cuál.

**Preguntas que puedes hacerme:** ¿Por qué el tamaño de la imagen solo se sabe con el primer cuadro? ¿Qué pasaría con la espera de 3 segundos si en un archivo se usara el reloj real? ¿Por qué `finally` y no poner el código después del `for`?

---

## Etapa 3 — `zonas.py`: ¿en qué zona están los pies?

**Abre:** [motor/zonas.py](../motor/zonas.py) completo (46 líneas) y [motor/config.yaml](../motor/config.yaml#L19), líneas 19 a 41.

**Cómo funciona:**
1. **`Zona`** (líneas 12-15) es una `dataclass`: una clase que solo guarda datos, un nombre y sus puntos. Python le escribe solo el `__init__`.
2. **`crear_zonas`** (líneas 18-29) recorre el diccionario del config y multiplica cada punto por el ancho y el alto: `0.5` de ancho en una imagen de 1920 píxeles es el píxel 960. Si una zona tiene menos de 3 puntos, lanza un error porque no es un polígono. Los diccionarios de Python mantienen el orden en que se escribieron, así que el orden del YAML se respeta.
3. **`zonas_que_toca`** (líneas 32-38) devuelve un **conjunto** (`set`) con los nombres de todas las zonas que contienen el punto. Puede estar vacío o tener dos nombres. Usa `cv2.pointPolygonTest`, que devuelve un número positivo si el punto está adentro, 0 si está justo en el borde y negativo si está afuera. Por eso el `>= 0`: el borde cuenta como adentro.
4. **`zona_de`** (líneas 41-46) hace lo mismo pero devuelve solo la primera zona. El motor no la usa para contar, solo `visor.py` (para escribir en qué zona está cada persona).
5. El `reshape(-1, 1, 2)` solo acomoda la lista de puntos en la forma que pide OpenCV.

**Conceptos de programación:** `@dataclass`, arreglo de `numpy`, comprensión de conjunto (`{z.nombre for z in zonas if ...}`), `set`, tipos en las firmas (`-> set[str]`).

**Para comprobarlo:** [motor/tests/test_zonas.py](../motor/tests/test_zonas.py).

**Ejercicio:** en la consola de Python:
```python
from zonas import crear_zonas, zonas_que_toca
z = crear_zonas({"a": [[0,0],[0.5,0],[0.5,1],[0,1]], "b": [[0.4,0],[1,0],[1,1],[0.4,1]]}, 100, 100)
zonas_que_toca(z, 10, 50), zonas_que_toca(z, 45, 50), zonas_que_toca(z, 99, 50)
```
El punto del medio cae en las dos zonas: fíjate qué devuelve.

**Preguntas que puedes hacerme:** ¿Por qué el conteo usa `zonas_que_toca` (todas) y no `zona_de` (la primera)? ¿Qué es un `set` y por qué aquí sirve más que una lista?

---

## Etapa 4 — `conteo.py`: la regla de conteo como código

Esta es la etapa más importante. Tómatela con calma.

**Abre:** [motor/conteo.py](../motor/conteo.py) completo (91 líneas).

**Cómo funciona:** `ContadorPorZonas` es una **máquina de estados**: recuerda en qué situación está cada persona y, con cada imagen nueva, decide si cambia de situación.

1. **Lo que recuerda** (líneas 34-39). Son tres diccionarios, y en todos la llave es el número de la persona:
   - `_primera`: en qué zona empezó (`"rosa"` o `"verde"`). Si la persona no está aquí, no está "en proceso".
   - `_por_confirmar`: el evento que espera confirmación y desde cuándo, por ejemplo `("entrada", 12.4)`.
   - `_espera_hasta`: hasta qué segundo se ignora a esa persona.
2. **`actualizar`, paso por paso** (líneas 47-91). Cada `return` es una salida temprana:
   - **Líneas 52-53 (en espera):** si todavía no pasó la espera, devuelve `None` sin mirar nada más. `float("-inf")` es "menos infinito": si la persona no tiene espera, cualquier `ahora` es mayor.
   - **Líneas 59-65 (todavía no en proceso):** anota la primera zona solo si toca **una** de las dos. Si toca las dos a la vez, no puede saber de qué lado venía y espera.
   - **Líneas 67-71 (¿hay evento?):** empezó afuera, ahora toca adentro y ya no afuera: `"entrada"`. Al revés: `"salida"`.
   - **Líneas 73-78 (no hay evento):** si volvió a la zona donde empezó, se borra lo que estaba por confirmarse. Si está en la amarilla o en ninguna, no se toca nada.
   - **Líneas 80-85 (confirmación):** la primera vez que se cumple el evento se anota la hora. Mientras no pasen `confirmar_s` segundos, devuelve `None`. Hoy `confirmar_s` es 0, así que `ahora - pendiente[1] < 0` nunca se cumple y confirma enseguida.
   - **Líneas 87-91 (confirmado):** borra lo pendiente, **cambia la primera zona a la zona donde quedó** (así, si se devuelve, cuenta una salida) y pone la espera.
3. **Dónde lo usa el motor:** [motor/motor.py](../motor/motor.py#L145), línea 145.

**Conceptos de programación:** clase y `self`, atributos que empiezan con `_` (por convención son internos), `dict.get(llave, valor_por_defecto)`, tuplas, `Optional[str]`, máquina de estados.

**Ejercicio (a mano, con papel):** abre [test_conteo_rebote.py](../motor/tests/test_conteo_rebote.py#L56), línea 56, `test_el_caso_entrada_salida_entrada_salida`. Haz una tabla con una fila por paso y estas columnas: `ahora`, zonas que toca, `_primera`, `_espera_hasta`, qué devuelve. Llénala siguiendo `actualizar` línea por línea. Al final te tienen que salir los mismos dos eventos que espera la prueba: entrada en 1.0 y salida en 11.0.

**Práctica:** escribe una prueba nueva en [test_conteo.py](../motor/tests/test_conteo.py) con un recorrido inventado y córrela con `.venv\Scripts\python -m pytest tests/test_conteo.py`. La función `recorrer` (línea 18) te ayuda.

**Preguntas que puedes hacerme:** ¿Por qué después de una entrada la primera zona pasa a ser la verde? ¿Qué pasa con los diccionarios cuando una persona se va del video y no vuelve? ¿Qué pasa si ByteTrack le cambia el número a alguien a media puerta?

---

## Etapa 5 — `captura.py`: la foto del evento

**Abre:** [motor/captura.py](../motor/captura.py) completo (35 líneas).

**Cómo funciona:** `hacer_captura` (línea 13):
1. `frame.copy()` (línea 18): trabaja sobre una copia para no ensuciar la imagen original, que la ventana del visor usa después.
2. Convierte las coordenadas a enteros (línea 19), porque OpenCV dibuja en píxeles enteros.
3. Elige el color (línea 20). Ojo: OpenCV usa los colores en orden **azul, verde, rojo** (BGR), no RGB. Por eso `ROJO = (60, 60, 230)`.
4. Escribe el texto **dos veces** (líneas 24-25): primero grueso y negro, después delgado y de color. Así queda con borde y se lee sobre cualquier fondo.
5. Achica la imagen si mide más de 960 píxeles de ancho, manteniendo la proporción (líneas 27-30).
6. `cv2.imencode` (línea 32) la convierte a JPEG en memoria, sin escribir ningún archivo. Devuelve `bytes`, que es lo que se manda por la red.

**Conceptos de programación:** expresión condicional (`A if condición else B`), generador dentro de una asignación (`(int(v) for v in caja)`), `bytes`, constantes en MAYÚSCULAS.

**Para comprobarlo:** [motor/tests/test_captura.py](../motor/tests/test_captura.py).

**Preguntas que puedes hacerme:** ¿Qué son los `bytes` y por qué no se manda la imagen como texto? ¿Por qué BGR?

---

## Etapa 6 — `cliente_api.py`: la fila, el hilo y los reintentos

**Abre:** [motor/cliente_api.py](../motor/cliente_api.py) completo (152 líneas).

**Cómo funciona — `EnviadorEventos`** (líneas 10-103):
1. **Funciones como parámetros** (líneas 27-29): `post=requests.post`, `put=requests.put`, `dormir=time.sleep`. En uso normal se usan las de verdad. Las pruebas le pasan funciones falsas para no necesitar una API ni esperar de verdad. Mira cómo lo hace [test_enviador.py](../motor/tests/test_enviador.py#L48), línea 48.
2. **`enviar`** (líneas 41-44): solo anota la hora **ahora** y mete el evento en la fila (`queue.Queue`). Vuelve enseguida, así el ciclo del video no se frena.
3. **`iniciar`** (líneas 85-97) crea un **hilo**: una segunda tarea que corre al mismo tiempo que el ciclo del video. Su `bucle` saca eventos de la fila uno por uno. `self._fila.get()` se queda esperando si la fila está vacía.
   - `None` en la fila es la señal de "termina" (líneas 89-90). La pone `detener` (línea 101).
   - `daemon=True`: si el programa principal se cierra, este hilo no lo mantiene abierto.
   - El `try/except` de las líneas 91-94 evita que un error inesperado mate el hilo; si muriera, ningún evento más llegaría a la API.
4. **`procesar`** (líneas 62-83): arma el JSON, hace `POST /eventos`, lee el `id` de la respuesta y, si hay foto, hace `PUT /eventos/{id}/captura`. La foto necesita el `id`, por eso va después.
5. **`_con_reintentos`** (líneas 46-60): recibe "qué hacer" como una función (las `lambda` de las líneas 67 y 76) y la repite. **El orden de los `except` importa:**
   - `ConnectionError` (no se pudo conectar): el mensaje seguro no llegó, así que reintentar no cuenta doble. Duerme y vuelve a probar.
   - Cualquier otro error de `requests` (por ejemplo, se acabó el tiempo esperando la respuesta): la API pudo haberlo recibido, y reintentar contaría a la persona dos veces. Se rinde.
   - `ConnectionError` es un caso particular de `RequestException`. Si el segundo `except` fuera primero, atraparía también las fallas de conexión y nunca se reintentaría.

**Cómo funciona — `Latidos`** (líneas 106-152):
1. `cuadro_procesado` (línea 123) solo anota la hora de la última imagen.
2. `_mandar_si_hay_video` (líneas 127-139): si pasaron más de 15 segundos sin imágenes, no manda nada. Así la API se entera del corte por el silencio.
3. `_fallo_avisado` (líneas 136-138): imprime el aviso una vez, no cada 10 segundos.
4. `self._parar.wait(self.cada_s)` (línea 145) espera 10 segundos, pero se despierta enseguida si alguien llama a `detener`. Con `time.sleep(10)` habría que esperar los 10 segundos completos para cerrar.

**Conceptos de programación:** hilo (`threading.Thread`), cola (`queue.Queue`), función como valor, `lambda`, jerarquía de excepciones, `threading.Event`, `time.monotonic()`.

**Para comprobarlo:** [test_enviador.py](../motor/tests/test_enviador.py) (sobre todo `test_si_la_api_tarda_no_reintenta_para_no_contar_doble`, línea 84) y [test_cliente_api.py](../motor/tests/test_cliente_api.py).

**Ejercicio:** cambia de orden los dos `except` de `_con_reintentos`, corre `.venv\Scripts\python -m pytest tests/test_enviador.py`, mira qué prueba falla y deshaz el cambio.

**Preguntas que puedes hacerme:** ¿Qué pasaría si el motor mandara el evento directamente, sin fila ni hilo? ¿Qué es una `lambda`? ¿Por qué la hora se toma en `enviar` y no en `procesar`?

---

## Etapa 7 — `db.py`: las tablas y la conexión

**Abre:** [api/db.py](../api/db.py) completo (66 líneas).

**Cómo funciona:**
1. **`ruta_db`** (líneas 9-11) lee la variable de entorno `CASA_DB` **cada vez**. Las pruebas la cambian para usar una base vacía (Etapa 12).
2. **`conectar`** (líneas 14-17) abre una conexión nueva en cada llamada. `row_factory = sqlite3.Row` permite leer las columnas por nombre (`fila["personas"]`) en vez de por posición (`fila[1]`).
3. **`iniciar`** (líneas 20-66) crea las cuatro tablas con SQL. `IF NOT EXISTS` hace que se pueda correr cada vez que arranca la API sin borrar nada.

| Tabla | Qué guarda | Línea | Detalle del código |
|---|---|---|---|
| `eventos` | Entradas, salidas, correcciones y cortes | 25 | `AUTOINCREMENT`: cada fila nueva recibe el siguiente `id` |
| `capturas` | La foto de cada evento | 38 | `BLOB`: guarda bytes tal cual. `REFERENCES eventos(id)`: cada foto apunta a un evento |
| `latidos` | Última señal de vida | 45 | La llave es el nombre del componente: una fila por componente |
| `estado` | El número actual | 51 | `CHECK (id = 1)`: la base no deja crear una segunda fila |

4. **`INSERT OR IGNORE`** (líneas 59-60): crea la fila de `estado` en 0 solo si no existe.
5. **Actualizar bases viejas** (líneas 63-66): `PRAGMA table_info` lista las columnas de la tabla. Si falta `fin`, la agrega con `ALTER TABLE`.
6. **`with db.conectar() as con:`** (lo vas a ver en toda la API): al salir del bloque, SQLite guarda los cambios (*commit*) si todo salió bien, o los deshace todos si hubo un error. Así una entrada nunca queda guardada a medias.

**Conceptos de programación:** SQL (`CREATE TABLE`, `INSERT`, `UPDATE`, `SELECT`), llave primaria, variable de entorno (`os.environ`), `with` como bloque que se cierra solo, transacción.

**Ejercicio:** con la API apagada, abre la base y mírala por dentro:
```powershell
cd api
.venv\Scripts\python -c "import sqlite3; c=sqlite3.connect('casa.db'); print(c.execute('SELECT * FROM estado').fetchall()); print(c.execute('SELECT * FROM eventos ORDER BY id DESC LIMIT 5').fetchall())"
```

**Preguntas que puedes hacerme:** ¿Por qué `estado` guarda el número en vez de calcularlo sumando eventos? ¿Qué es una transacción? ¿Qué es una llave primaria?

---

## Etapa 8 — `main.py`: cómo la API recibe un evento y responde

**Abre:** [api/main.py](../api/main.py), líneas 49 a 151.

**Cómo funciona:**
1. **`app = FastAPI(...)`** (línea 49) crea la aplicación. Cada función con `@app.get(...)` o `@app.post(...)` encima queda conectada a una dirección. Esa línea de arriba es un **decorador**: le dice a FastAPI "cuando llegue un POST a `/eventos`, llama a esta función".
2. **Los modelos** (líneas 52-64). `EventoEntrada` hereda de `BaseModel` (de la librería Pydantic) y describe cómo tiene que ser el JSON:
   - `Literal["entrada", "salida"]`: solo acepta esas dos palabras.
   - `Field(1, ge=1)`: vale 1 si no viene, y tiene que ser 1 o más (`ge` = mayor o igual).
   - Si el JSON no cumple, FastAPI responde **422** y la función ni siquiera se llama.
3. **`registrar_evento`** (líneas 82-116), paso por paso:
   - Si el evento no trae hora, usa la de ahora (línea 84).
   - Lee la fila de `estado` (línea 86) y copia los valores a variables.
   - Entrada: suma (línea 94). Salida: si salen más de los que había (línea 96), deja el número en 0, marca la anomalía y pasa el estado a incierto. Si no, resta.
   - Guarda el evento (líneas 107-110) y actualiza `estado` (líneas 111-114). Los `?` del SQL se llenan con la tupla de valores: así un texto raro nunca se confunde con código SQL.
   - Devuelve el `id` del evento nuevo (`cursor.lastrowid`) junto con el estado. El `**` de la línea 116 copia todas las llaves de un diccionario dentro de otro.
   - `status_code=201` (línea 82): el código HTTP de "creado".
4. **`_leer_estado`** (líneas 71-79) convierte la fila en el JSON que ve la página. `hay_alguien` no está guardado: se calcula (`personas > 0`).
5. **`corregir`** (líneas 125-137): guarda un evento `correccion` y pone el número a mano, de nuevo como confiable.
6. **`historial`** (líneas 140-151): `limite` viene de la dirección (`/eventos?limite=10`) y se encierra entre 1 y 500. El `LEFT JOIN` trae cada evento aunque no tenga foto, y `c.evento_id IS NOT NULL` dice si la tiene.

**Conceptos de programación:** decorador, `BaseModel`, `Literal`, códigos HTTP (200, 201, 404, 422), SQL con `?`, `LEFT JOIN`, `**` para combinar diccionarios.

**Práctica sin tocar tus datos reales:** abre una API de prueba con otra base y juega en su página de documentación.
```powershell
cd api
$env:CASA_DB = "prueba.db"; .venv\Scripts\python -m uvicorn main:app --port 8001
```
Abre http://localhost:8001/docs. Manda una salida con 0 personas y mira cómo cambia `/estado`. Manda `"tipo": "hola"` y mira el error 422. Al terminar, cierra con `Ctrl + C` y borra `api\prueba.db`.

**Preguntas que puedes hacerme:** ¿Cómo sabe FastAPI que el cuerpo del POST va en el parámetro `evento`? ¿Por qué `?` en el SQL y no armar el texto con f-strings? ¿Qué pasaría si dos eventos llegaran exactamente al mismo tiempo?

---

## Etapa 9 — `main.py`: las fotos

**Abre:** [api/main.py](../api/main.py#L154), líneas 154 a 203.

**Cómo funciona:**
1. **`subir_captura`** (líneas 169-194) es `async` y recibe la `Request` completa, porque el cuerpo no es JSON sino la imagen en bytes.
   - Revisa el tamaño **dos veces**: primero el que dice el encabezado `content-length` (líneas 175-177), para rechazar sin leer nada, y después el real (líneas 178-180), porque el encabezado puede mentir o no venir.
   - `await request.body()` (línea 178) espera a que llegue toda la imagen sin bloquear las otras peticiones.
   - Revisa que empiece con los bytes `FF D8` (línea 181), con los que empieza todo archivo JPEG. Si no, responde 415.
   - Si el evento no existe, responde 404 (líneas 186-187).
   - `ON CONFLICT ... DO UPDATE` (líneas 188-192): si ya había foto para ese evento, la reemplaza.
   - Con cada foto nueva aprovecha para borrar las de más de 30 días (línea 193).
2. **`ver_captura`** (líneas 197-203) devuelve los bytes tal cual con `media_type="image/jpeg"`, para que el navegador sepa que es una imagen.
3. **`HTTPException`**: cortar la función con un código de error (413 = demasiado grande, 415 = tipo no aceptado, 404 = no existe).

**Conceptos de programación:** `async` y `await`, encabezados HTTP, bytes mágicos de un archivo, *upsert* (insertar o actualizar).

**Para comprobarlo:** [api/tests/test_capturas.py](../api/tests/test_capturas.py).

**Preguntas que puedes hacerme:** ¿Qué diferencia hay entre una función `async def` y una `def` normal en FastAPI? ¿Por qué se borran las fotos viejas al subir una nueva y no con un reloj aparte?

---

## Etapa 10 — `latido.py` y el vigilante: cortes y señal de vida

**Abre:**
- [api/main.py](../api/main.py#L22), líneas 22 a 46 (el vigilante) y 206 a 230 (`/latido` y `/salud`).
- [api/latido.py](../api/latido.py) completo (72 líneas).

**Cómo funciona:**
1. **El ciclo de vida** (main.py, líneas 39-46). `ciclo_de_vida` corre lo de antes del `yield` cuando la API arranca (crea las tablas y lanza el vigilante) y lo de después cuando se apaga (cancela el vigilante).
2. **El vigilante** (líneas 32-36): un ciclo infinito que duerme 5 segundos y llama a `latido.revisar`. `asyncio.to_thread` corre la parte de la base de datos en otro hilo, para que la API siga atendiendo mientras tanto.
3. **`registrar_latido`** (latido.py, líneas 24-36): guarda la hora con un *upsert* (líneas 25-29). Si había un corte abierto (`fin IS NULL`), le pone la hora de fin. El estado **sigue** incierto, pero con otro motivo.
4. **`revisar`** (líneas 39-59), con salidas tempranas:
   - Si el motor nunca dio señal, no hace nada (líneas 42-43).
   - Si la última señal es reciente, no hace nada (líneas 46-47).
   - Si no, abre un corte **solo si no hay uno abierto** (líneas 49-53). Así, revisarlo cada 5 segundos no crea un corte nuevo cada vez.
   - Siempre deja el estado incierto (líneas 55-58), aunque alguien haya corregido el número durante el corte.
5. **`ahora` como parámetro:** ninguna función de `latido.py` lee el reloj por su cuenta: reciben `ahora`. Por eso las pruebas pueden simular que pasaron 10 minutos sin esperar.
6. **`/salud`** (main.py, líneas 214-230): junta el estado de la base, del motor y del disco en un JSON.
7. **La página web** (líneas 233-237): `app.mount("/", ...)` sirve la carpeta `frontend/`. Está al final a propósito: FastAPI revisa las rutas en orden, y si esta fuera primero, `/estado` se buscaría como un archivo.

**Conceptos de programación:** `async def` y `asyncio`, tarea en segundo plano, `@asynccontextmanager` y `yield`, `datetime` y `timedelta`, pasar el reloj como parámetro para poder probar.

**Para comprobarlo:** [api/tests/test_latido.py](../api/tests/test_latido.py).

**Ejercicio:** recorre a mano qué filas cambian en `eventos`, `latidos` y `estado` si el motor deja de mandar latidos a las 20:00:00 y vuelve a las 20:10:00. Después compáralo con `test_al_volver_la_senal_el_corte_se_cierra_y_sigue_incierto` (línea 67).

**Preguntas que puedes hacerme:** ¿Qué es `yield` dentro de `ciclo_de_vida`? ¿Por qué el corte guarda como inicio la hora del último latido y no la hora en que el vigilante se dio cuenta?

---

## Etapa 11 — `index.html`: el JavaScript de la página

**Abre:** [frontend/index.html](../frontend/index.html#L60), líneas 46 a 103. Los estilos de arriba (líneas 7-43) puedes saltártelos.

**Cómo funciona:**
1. **El HTML** (líneas 46-58): los elementos tienen `id` (`numero`, `frase`, `incierto`...). El JavaScript los encuentra por ese `id`.
2. **`$`** (línea 64): un atajo para no escribir `document.getElementById` cada vez.
3. **`actualizar`** (líneas 77-99):
   - `fetch("/estado")` (línea 79) pide el estado a la API. Como la página la sirve la misma API, basta con `/estado`, sin escribir la dirección completa.
   - `await` espera la respuesta sin congelar la página. `r.json()` convierte el texto en un objeto.
   - Cambia los textos y la clase CSS de la tarjeta (`hay` o `nadie`), que cambia los colores.
   - `$("incierto").hidden = e.confiable` (línea 91): si es confiable, esconde el aviso amarillo.
   - El `catch` (líneas 96-98) muestra el aviso rojo si la API no contesta.
4. **`setInterval(actualizar, CADA_MS)`** (línea 102) llama a `actualizar` cada 2 segundos. La línea 101 la llama una vez antes, para no esperar 2 segundos al abrir.

**Conceptos de programación:** DOM, `fetch`, `async`/`await` en JavaScript, `try`/`catch`, plantillas de texto (`` `Hay ${n} personas` ``), `setInterval`.

**Ejercicio:** con la API corriendo, abre http://localhost:8000, presiona F12 y ve a la pestaña *Red* (Network). Vas a ver una petición a `/estado` cada 2 segundos; haz clic en una para ver el JSON que devolvió.

**Preguntas que puedes hacerme:** ¿Qué es el DOM? ¿Por qué preguntar cada 2 segundos y no que la API avise cuando cambia algo?

---

## Etapa 12 — Las pruebas: cómo se prueba sin cámara ni API

**Abre:**
- [api/tests/conftest.py](../api/tests/conftest.py) completo (19 líneas).
- [api/tests/test_api.py](../api/tests/test_api.py) completo.
- [motor/tests/test_enviador.py](../motor/tests/test_enviador.py), líneas 1 a 95.

**Cómo funciona:**
1. **La API de prueba** (conftest.py): `cliente` es un **fixture**, algo que pytest prepara antes de cada prueba que lo pida por nombre.
   - `tmp_path` es una carpeta temporal nueva para cada prueba: cada una tiene su propia base vacía.
   - `monkeypatch.setenv` cambia variables de entorno solo durante esa prueba. Así funciona lo de `ruta_db` de la Etapa 7.
   - `TestClient` hace peticiones a la API sin abrir ningún puerto ni servidor.
2. **El motor sin API** (test_enviador.py): `ApiFalsa` (línea 26) imita a la API: anota lo que le llega y puede fingir fallas. Se le pasa al `EnviadorEventos` por los parámetros `post` y `put` que viste en la Etapa 6, y `dormir=lambda s: None` hace que los reintentos no esperen.
3. **La forma de cada prueba:** prepara una situación, hace una acción y comprueba el resultado con `assert`. Si el `assert` es falso, la prueba falla y pytest muestra los dos valores.

**Conceptos de programación:** pytest, `assert`, fixture, `monkeypatch`, objeto falso (*fake*), por qué un código se escribe pensando en que se pueda probar.

**Práctica:** corre todas las pruebas de cada parte.
```powershell
cd api;   .venv\Scripts\python -m pytest
cd ..\motor; .venv\Scripts\python -m pytest
```
Después rompe algo a propósito: cambia el `+=` de la línea 94 de `api/main.py` por `-=`. Mira qué pruebas fallan y qué mensaje dan. Deshaz el cambio.

**Preguntas que puedes hacerme:** ¿Qué es un fixture y cómo sabe pytest cuál usar? ¿Por qué `latido.py` recibe `ahora` como parámetro y no lee el reloj?

---

## Etapa 13 — `visor.py` y `cruce.py` (opcional)

**Abre:**
- [motor/visor.py](../motor/visor.py): `dibujar` (línea 82) pinta zonas, cajas y contadores sobre una copia de la imagen. `Visor.mostrar` (línea 164) abre la ventana, atiende las teclas y devuelve `False` para cortar el ciclo de la Etapa 2 (línea 163 de `motor.py`).
- [motor/cruce.py](../motor/cruce.py): el método viejo, con una línea. `Linea.distancia_con_signo` (línea 18) dice de qué lado de la línea está un punto según el signo (positivo o negativo). `DetectorDeCruces.actualizar` (línea 42) cuenta cuando ese signo cambia de un lado al otro, ignorando lo que cae a menos de `margen_px` de la línea.

**Ejercicio:** compara `DetectorDeCruces.actualizar` con `ContadorPorZonas.actualizar`. Las dos reciben una persona y una posición y devuelven `"entrada"`, `"salida"` o `None`. Por eso `motor.py` puede usar cualquiera de las dos con el mismo código.

---

## Glosario

| Término | Qué significa aquí |
|---|---|
| Cuadro | Cada una de las imágenes que forman el video (unas 15 a 30 por segundo). |
| Caja | El rectángulo `[x1, y1, x2, y2]` donde YOLO dice que hay una persona. |
| Número de seguimiento | El número que ByteTrack le pone a una persona para reconocerla entre cuadros. Es la llave de los diccionarios de `conteo.py`. |
| Diccionario (`dict`) | Una tabla de llave → valor, por ejemplo `{3: "rosa"}`: la persona 3 empezó en rosa. |
| Conjunto (`set`) | Una colección sin orden y sin repetidos, por ejemplo `{"rosa", "amarilla"}`. |
| Tupla | Varios valores juntos que no cambian, por ejemplo `("entrada", 12.4)`. |
| `None` | "No hay nada". Python lo usa para decir que una variable todavía no tiene valor. |
| Clase y `self` | Una clase es el molde de un objeto que guarda datos y funciones. `self` es "este objeto". |
| `dataclass` | Una clase que solo guarda datos. Python le escribe solo el código de inicio. |
| Generador | Algo que entrega valores de uno en uno cuando se los piden, en vez de tenerlos todos listos. |
| `lambda` | Una función corta sin nombre, escrita en una sola línea. |
| Excepción | Un error que corta la función. `try`/`except` lo atrapa; `finally` corre siempre. |
| Hilo | Una tarea que corre al mismo tiempo que el programa principal. |
| Fila (cola) | Una lista de pendientes: entran por un lado y salen por el otro, en el mismo orden. |
| Decorador | La línea con `@` encima de una función, que le agrega algo. En FastAPI la conecta a una dirección. |
| Endpoint | Una dirección de la API que hace una cosa, como `POST /eventos`. |
| `BaseModel` | Una clase de Pydantic que describe cómo tiene que ser un JSON y rechaza lo que no cumple. |
| Código HTTP | Un número que resume la respuesta: 200 bien, 201 creado, 404 no existe, 413 muy grande, 415 tipo no aceptado, 422 datos inválidos. |
| `async` / `await` | Una forma de esperar algo (la red, un reloj) sin bloquear lo demás. |
| JSON | El formato de texto con que se hablan el motor, la API y la página. |
| SQLite | La base de datos: un solo archivo (`api/casa.db`). |
| Transacción | Un grupo de cambios en la base que se guardan todos juntos o ninguno. |
| Upsert | Insertar una fila o, si ya existe, actualizarla (`ON CONFLICT ... DO UPDATE`). |
| Variable de entorno | Un valor que se le da al programa desde afuera, como `CASA_DB`, sin tocar el código. |
| Fixture | Algo que pytest prepara antes de una prueba, como una API con una base vacía. |
| DOM | Los elementos de la página web, tal como JavaScript los ve y los cambia. |
| Latido | La señal de vida que el motor manda cada 10 segundos. |
| Corte | Un rato en que el motor no dio señal y pudo perder entradas o salidas. |

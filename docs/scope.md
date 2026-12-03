# Scope: Contador de personas en casa con cámara + IA

## Resumen

Sistema casero que sabe si hay alguien en la casa y cuántas personas hay. La idea es usar una laptop vieja como servidor dentro de la red local y una cámara que mira la entrada. Una IA detecta a las personas que entran y salen, y una app le permite a la familia consultar el estado.

El objetivo del prototipo es controlar el flujo de entrada y salida de personas: si entran 4, saber cuándo salieron esas 4, y con eso saber si la casa está vacía o no.

Más adelante (fuera del prototipo): avisar a la familia cuando hay un carro parqueado al frente de la casa.

## Orden de trabajo acordado

1. Desarrollar el modelo de IA hasta que detecte bien cuándo alguien entró y cuándo no, medido con videos reales. Esto incluye definir primero qué significa "estar en la casa", porque de eso depende qué tiene que detectar el modelo.
2. Plan de contingencia: luz, internet, reinicios y fallas.
3. Servidor y app para la familia.
4. Despliegue en la laptop con todo lo del plan de contingencia configurado.

Nada de la app se construye hasta que el modelo cumpla las metas de precisión de la sección 1.

## Hardware y red (estado actual)

- Servidor: laptop HP con Windows que lleva un año sin usarse. El plan es instalarle Ubuntu Server LTS. Todavía falta revisar procesador, RAM y estado de la batería.
- Cámara: Nexxt Solutions NHC-P720 (interior, motorizada, con microSD, app Nexxt Home).
- Router: ARRIS TG1662G en 192.168.0.1.
- Cámara en la red local: 192.168.0.2.
- PC de desarrollo (Windows): 192.168.0.15.

### Lo que ya se averiguó de la cámara

- La app Nexxt Home está hecha sobre la plataforma Tuya.
- Pruebas de puertos desde la PC con Test-NetConnection:
  - 554 (RTSP): cerrado
  - 8554 (RTSP alterno): cerrado
  - 6668 (protocolo Tuya): abierto
- Conclusión: la cámara no da video RTSP en la red local. Solo manda video por la nube de Tuya.
- Las grabaciones de la microSD todavía no se han descargado a la PC. Hay que sacarlas de la tarjeta y copiarlas a `videos_locales/`.
- Puede que los archivos vengan en un formato propio de Tuya (por ejemplo .media). Hay que revisar el formato antes de usarlos, una vez descargados.

### Opciones para el video en vivo (decisión pendiente)

- **go2rtc con la API de Tuya Smart.** Hay que pasar la cámara de la app Nexxt Home a la app Tuya Smart (Smart Life no sirve), instalar go2rtc, iniciar sesión en Add > Tuya y ver si sale el video. Si funciona, go2rtc lo vuelve a publicar como RTSP local (rtsp://localhost:8554/<nombre>). Depende de internet y de los servidores de Tuya (ver plan de contingencia).
- **Comprar una cámara con RTSP local** (por ejemplo, una Tapo conectada a la corriente). Funciona sin internet, así que es la opción más estable.

---

## 1. Desarrollo del modelo de IA

Es el primer paso del proyecto. Lo primero es fijar qué tiene que detectar el modelo (1.1 a 1.3), porque eso define cómo se etiquetan los videos y cómo se mide si el modelo funciona.

### 1.1 Qué significa "estar en la casa" (decisión pendiente, confirmar con Marco)

| Opción | A favor | En contra |
|---|---|---|
| Cruzar la puerta principal | La cámara de interior puede mirarla. Es claro: si cruzó, está adentro. | No sabe de alguien que está en el patio o el corredor. |
| Cruzar el portón | Avisa antes, apenas alguien llega al terreno. | Necesita cámara de exterior. Cuenta a gente que llega y se va sin entrar (repartidores, visitas). Hay carros, lluvia y noche. |
| Ambos (dos zonas) | Distingue "en el terreno" y "dentro de la casa". | Doble trabajo: dos cámaras, dos contadores. Para una versión futura. |

**Recomendación para el prototipo: la puerta principal.** "Estar en la casa" significa haber cruzado esa puerta hacia adentro y no haber vuelto a cruzarla hacia afuera.

### 1.2 Inventario de entradas

Antes de grabar o entrenar, hay que listar todas las formas de entrar y salir de la casa (puerta principal, puerta de atrás, garaje, cocina, etc.).

- Si existe una entrada que la cámara no ve, el conteo se va a descuadrar. Hay que decidir: poner otra cámara, aceptar el error y corregirlo a mano, o usar otra señal (ver 1.10).
- Documentar el resultado en `docs/entradas.md`.

### 1.3 Qué cuenta como evento

- **Entrada:** una persona cruza la línea de la puerta de afuera hacia adentro y queda del lado de adentro.
- **Salida:** una persona cruza de adentro hacia afuera y queda del lado de afuera.
- **No es evento:**
  - Alguien que se asoma a la puerta y se devuelve sin cruzar.
  - Alguien parado en el umbral.
  - Mascotas.
  - Personas que pasan por la calle o por el fondo de la imagen.
  - Reflejos, sombras, personas en una tele o en fotos.

#### Versión actual del prototipo: conteo por zonas

Con la cámara real, a la puerta se le dibujaron tres zonas sobre el piso (rosa, amarilla y verde; ver `motor/config.yaml`). La posición de una persona es la de sus pies. La regla es:

- Al tocar la zona rosa (afuera) o la verde (adentro), la persona queda "en proceso".
- Tocó primero la rosa, luego la verde y deja de tocar la rosa: **entrada**, +1.
- Tocó primero la verde, luego la rosa y deja de tocar la verde: **salida**, -1.
- La zona amarilla (el medio) no cambia nada.
- Después de un evento, la persona queda "en proceso" desde la zona donde está. Si entra y se devuelve, se cuenta la entrada y después la salida.
- **Confirmación:** opcionalmente la persona tiene que quedarse en la zona nueva un tiempo (`confirmar_s`) antes de contar; si se devuelve antes, no cuenta nada. Está en 0 (cuenta enseguida) porque con medio segundo no se detectó a una persona que entró corriendo.
- **Espera:** después de contar un evento, esa misma persona no cuenta otro durante 3 segundos (`espera_s`). Esto evita que los saltos de la detección, que pasan los pies de una zona a otra aunque la persona esté quieta, den entradas y salidas de más.

Esto reemplaza al cruce de una línea (que sigue en el código, apagado), porque la cámara ve la puerta desde afuera y la persona desaparece al entrar.

### 1.4 Enfoque

No se entrena una IA desde cero. Se arma una cadena de tres piezas:

1. **Detección:** un modelo YOLO pequeño ya entrenado (Ultralytics) encuentra personas en cada cuadro. Tiene que correr en CPU.
2. **Seguimiento:** un tracker (por ejemplo, ByteTrack, incluido en Ultralytics) reconoce que la persona del cuadro 1 es la misma del cuadro 50.
3. **Cruce de línea:** una línea virtual en la puerta (configurable). Si el recorrido de una persona la cruza, se cuenta entrada o salida según la dirección.

Solo se hace ajuste fino (fine-tuning) del detector si la evaluación muestra fallas que no se arreglan con configuración, por ejemplo detecciones malas de noche con visión infrarroja.

### 1.5 Preparar los videos

- Revisar el formato de los archivos de la microSD y convertirlos a MP4 si hace falta (ffmpeg).
- Revisar hacia dónde apuntaba la cámara en esas grabaciones. Si no se ve la puerta, sirven para probar la detección de personas pero no el contador. En ese caso hay que reubicar la cámara y grabar de nuevo.
- Desactivar el seguimiento automático y los recorridos de la cámara motorizada. Si la cámara se mueve, la línea virtual queda en otro lado.
- Los videos nunca se suben al repositorio. Viven en una carpeta local que está en `.gitignore`.

### 1.6 Etiquetado (la "verdad" contra la que se mide)

Para cada video se anota a mano lo que realmente pasó, en `datos/etiquetas.csv`:

```csv
video,segundo,tipo,cantidad,notas
2026-11-20_0800.mp4,34,entrada,1,
2026-11-20_0800.mp4,112,salida,2,van juntos
2026-11-20_1930.mp4,15,ninguno,0,se asoma y se devuelve
```

Hay que cubrir estos casos, con varios ejemplos de cada uno:

- Una persona entrando sola y una saliendo sola
- Dos o más personas cruzando juntas
- Alguien que entra y sale enseguida
- Alguien que se asoma o se queda en el umbral
- Mascotas
- De día, de noche (infrarrojo), con lluvia, con contraluz
- Ratos sin nadie (para medir falsos positivos)

Separar los videos en dos grupos:

- **Desarrollo:** para ajustar la línea, los umbrales y la configuración.
- **Prueba:** se guardan aparte y solo se usan para la medición final. Nunca se ajusta nada mirando estos videos.

### 1.7 Cómo se mide

Un script `evaluar.py` corre el modelo sobre los videos y compara contra `etiquetas.csv`. Un evento detectado cuenta como correcto si coincide en tipo y cae a menos de unos pocos segundos (configurable) del evento real.

| Métrica | Qué significa | Meta del prototipo |
|---|---|---|
| Eventos encontrados | De las entradas y salidas reales, cuántas detectó | 95% o más |
| Eventos correctos | De lo que detectó, cuánto era real | 95% o más |
| Error de conteo al final del día | Diferencia entre el conteo del modelo y el real al terminar cada video largo o cada día | 0 en la mayoría de los días |
| Estado correcto | Porcentaje del tiempo en que "hay alguien / no hay nadie" coincide con la realidad | 98% o más |
| Velocidad | Cuadros por segundo en la laptop | Suficiente para no perder cruces (medir y definir) |

Las metas se pueden ajustar después de la primera medición, pero cualquier cambio queda anotado.

### 1.8 Ciclo de mejora

1. Correr la versión base (YOLO + tracker + línea) sobre los videos de desarrollo.
2. Revisar cada error. El script debe poder exportar un clip corto de cada error con los recuadros dibujados para verlo.
3. Ajustar: posición de la línea, confianza mínima de detección, largo mínimo de un recorrido para contar, zona de "umbral" donde no se cuenta hasta que la persona termine de cruzar.
4. Repetir hasta cumplir las metas en desarrollo.
5. Medir una sola vez en los videos de prueba y reportar.
6. Si falla en casos específicos (por ejemplo, noche), considerar ajuste fino con imágenes etiquetadas de esos casos.

### 1.9 Reglas para evitar errores comunes

- Una persona solo cuenta si su recorrido empieza claramente de un lado y termina claramente del otro, no por tocar la línea.
- Si alguien cruza y se devuelve en menos de unos segundos, se cancela el evento.
- Si el tracker pierde a una persona en la puerta y la vuelve a encontrar, no se cuenta doble.
- El conteo nunca baja de 0. Una salida con 0 personas se guarda como anomalía.

### 1.10 Corrección del conteo

Como la cámara solo ve la puerta, los errores se acumulan. Para el prototipo:

- Corrección manual del número desde la app.
- Estado "incierto" cuando el sistema sabe que pudo perder eventos (ver plan de contingencia).
- Idea futura: usar los celulares de la familia conectados al Wi-Fi como segunda señal.

### 1.11 Entregables de esta fase

- `motor/` con el código de detección, seguimiento y cruce de línea, configurable con un archivo (fuente de video, línea, umbrales).
- `evaluar.py` y el reporte de métricas en `docs/resultados_modelo.md`.
- Funciona igual con un archivo de video que con una fuente en vivo (RTSP).

---

## 2. Plan de contingencia

### 2.1 Se va la luz

Qué pasa:

- El router y la cámara se apagan, así que no hay video y no se pueden contar entradas ni salidas.
- La laptop sigue con batería por un rato (si la batería sirve). Si se agota, se apaga.

Qué hace el sistema:

- Detecta que perdió el video y guarda la hora de inicio del corte.
- Pasa el estado a "incierto": muestra el último conteo conocido con un aviso de que puede no estar al día.
- Cuando vuelve el video, guarda la hora de fin del corte y sigue contando desde el último número conocido, todavía en estado "incierto".
- Guarda el corte (de X a Y) en el historial para que se vea en la app.
- El estado vuelve a ser confiable cuando alguien corrige el número a mano, o cuando se cumple una regla automática a definir (por ejemplo, la casa vuelve a quedar en 0 con eventos confirmados).

Qué hay que configurar:

- Encendido automático de la laptop: revisar en la BIOS de la HP si existe una opción tipo "Power on when AC detected". Si existe, activarla. Si no existe, documentar que hay que encenderla a mano o buscar otra forma.
- Que todo arranque solo: el contador y el servidor corren como servicios de systemd con `Restart=always`, habilitados al inicio. Ubuntu Server no necesita que nadie inicie sesión.
- El contador reintenta la conexión con la cámara cada cierto tiempo, cada vez con más espera, hasta que vuelva.
- El conteo se guarda en SQLite cada vez que cambia, así que sobrevive a un reinicio.
- Recomendado: una UPS pequeña para el router y la cámara. Con eso los cortes cortos ni se notan.
- Batería de la laptop: revisar que no esté inflada. Si está inflada, quitarla, y entonces la laptop se apaga con cada corte (más motivo para la UPS).

### 2.2 Se va el internet (pero hay luz)

Qué pasa depende de la cámara:

- **Cámara con RTSP local:** el video sigue llegando y el conteo sigue funcionando normal.
- **Cámara Nexxt vía go2rtc / nube Tuya:** se pierde el video. Es igual que un corte de luz para el contador: estado "incierto".

Qué hace el sistema:

- La app web local sigue funcionando para quien esté en el Wi-Fi de la casa.
- El acceso desde fuera de la casa no funciona hasta que vuelva el internet.

### 2.3 La app o el contador se cae (error del programa)

- systemd los reinicia solos.
- Cada parte manda una señal de "sigo vivo" (heartbeat). Si el contador no da señales en N minutos, el servidor pasa a "incierto".
- Endpoint `GET /salud` que muestra el estado de cada parte: cámara, contador, servidor.
- Los registros (logs) rotan para no llenar el disco.

### 2.4 La laptop se reinicia o se cuelga

- Al arrancar, todo sube solo (ver 2.1).
- Desactivar la suspensión al cerrar la tapa (`HandleLidSwitch=ignore` en `logind.conf`).
- Configurar las actualizaciones automáticas de Ubuntu para que no reinicien a cualquier hora. Por ejemplo, reinicio solo de madrugada.
- Al volver de un reinicio inesperado, el estado queda "incierto" por el tiempo que estuvo caída.

### 2.5 La cámara se mueve, se tapa o se desconecta

- Si llega video pero la imagen no cambia por mucho tiempo, o está negra, pasar a "incierto" y mostrar en la app "revisá la cámara".
- Guardar una imagen de referencia de la puerta. Si la imagen actual es muy distinta (la cámara se movió), pasar a "incierto" y no contar hasta que alguien lo revise.
- La IP de la cámara y la de la laptop quedan reservadas en el router para que no cambien.

### 2.6 Se llena el disco

- No guardar video continuo. Solo eventos y, opcionalmente, clips cortos de eventos dudosos, con borrado automático después de N días.
- Mostrar en `GET /salud` el porcentaje de disco usado.

### 2.7 Resumen

| Situación | ¿Sigue contando? | ¿Se recupera solo? |
|---|---|---|
| Corte de luz corto con UPS | Sí | Sí |
| Corte de luz sin UPS | No | Sí, si la BIOS enciende la laptop sola. Queda "incierto" |
| Sin internet, cámara RTSP local | Sí | Sí |
| Sin internet, cámara vía Tuya | No | Sí, estado "incierto" |
| Se cae el programa | No por segundos | Sí (systemd) |
| Cámara movida o tapada | No | No, hay que revisarla |

---

## 3. Servidor y app (después del modelo)

### 3.1 Contrato del servidor

El servidor no necesita saber si los eventos vienen de la IA o de pruebas. Todos usan el mismo endpoint.

- `POST /eventos` registra una entrada o salida.
  ```json
  { "tipo": "entrada" | "salida", "cantidad": 1, "origen": "camara" | "manual" | "simulador", "hora": "ISO 8601" }
  ```
- `GET /estado` devuelve el estado actual.
  ```json
  { "personas": 3, "hay_alguien": true, "confiable": true, "ultimo_movimiento": "ISO 8601", "motivo_incierto": null }
  ```
- `POST /estado/corregir` fija el número a mano y vuelve el estado a confiable.
  ```json
  { "personas": 0 }
  ```
- `GET /eventos?limite=50` devuelve el historial, incluidos cortes y correcciones. Los cortes traen `tipo: "corte"`, la hora de inicio en `hora` y la de fin en `fin` (`null` si sigue el corte).
- `POST /eventos` devuelve también el `id` del evento creado.
- `PUT /eventos/{id}/captura` guarda la foto del momento de esa entrada o salida. La manda el motor: el cuerpo es la imagen JPEG tal cual (máximo 2 MB). Las capturas se borran solas a los 30 días (`CASA_CAPTURAS_DIAS`); el evento se queda.
- `GET /eventos/{id}/captura` devuelve esa foto. En el historial, cada evento dice `tiene_captura`.
- `GET /salud` devuelve el estado de cada componente: la API, la base de datos, el motor (si da señal de vida) y el disco usado.
- `POST /latido` es la señal de vida del motor. Se manda cada 10 segundos mientras el motor recibe video. Si pasan más de 60 segundos sin señal, la API abre un corte y marca el estado como incierto. Cuando la señal vuelve, cierra el corte y el estado sigue incierto hasta que alguien corrige el número.
  ```json
  { "componente": "motor" }
  ```

Stack sugerido: Python + FastAPI + SQLite.

### 3.2 Interfaz para la familia (decisión pendiente)

App web (tecnología por definir). Por ahora no habrá bot de Telegram ni avisos automáticos.

- Muestra si hay alguien, cuántas personas hay y si el dato es confiable.
- Muestra el historial de entradas y salidas.
- Permite corregir el número a mano.

---

## 4. Despliegue en la laptop

- Ubuntu Server LTS con SSH.
- IP reservada en el router.
- Servicios systemd para contador y servidor (y go2rtc si se usa).
- Todo lo de la sección 2 configurado y probado a propósito: desenchufar la laptop, desconectar el internet, apagar la cámara, matar el proceso del contador. Anotar qué pasó en cada prueba en `docs/pruebas_contingencia.md`.

---

## Pendientes

- **Velocidad del modelo en procesador.** Medido el 2026-12-02 en la PC de desarrollo (Ryzen 5 3400G, sin usar la tarjeta gráfica): de 0.3 a 0.6 s por imagen, o sea 1.5 a 3 imágenes por segundo, contra unas 15 que manda la cámara. Con tan pocas imágenes, alguien que pasa corriendo puede no contarse. La laptop no tiene tarjeta gráfica, así que hay que optimizar para procesador: convertir el modelo a ONNX (u OpenVINO) y analizar imágenes más pequeñas (`imgsz` 320 a 416). Medir otra vez en la laptop.
- **Resolución de la cámara.** Por go2rtc la Nexxt solo entrega 640×360, aunque se le pida HD (probado el 2026-12-02). Opciones: buscar en la app Tuya Smart una opción ONVIF o RTSP local, usar las grabaciones de la microSD para medir la precisión, o una cámara con RTSP local.

## Fuera del prototipo (ideas futuras)

- Contar también en el portón (dos zonas: terreno y casa).
- Detección de carros al frente de la casa (probablemente con una cámara de exterior).
- Celulares de la familia en el Wi-Fi como señal extra de presencia.

## Restricciones y reglas

- Nunca incluir a Claude como coautor en commits ni pushes. No agregar líneas `Co-Authored-By` ni nada parecido.
- No subir credenciales al repositorio: contraseña de Tuya, configuración de go2rtc. Usar un archivo `.env` (incluido en `.gitignore`) y un `.env.example` sin valores reales.
- No subir videos ni imágenes de la cámara al repositorio. Son grabaciones de la familia.
- Todo el procesamiento de video se hace localmente, sin mandar video a servicios externos.
- Explicaciones con lenguaje simple y poca jerga técnica.

## Para empezar

1. Confirmar con Marco la definición de "estar en la casa" (1.1) y la lista de entradas (1.2).
2. Descargar los videos de la microSD a `videos_locales/`, revisar su formato, convertirlos si hace falta y ver qué parte de la casa se ve en ellos.
3. Armar `etiquetas.csv` con una primera tanda de videos y separar desarrollo y prueba.
4. Construir la versión base del contador y `evaluar.py`.
